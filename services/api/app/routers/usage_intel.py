"""Usage Intelligence: first-party usage of the organization's own apps, plus public install-base context.

What is measured where:
  * DAU/WAU/MAU, sessions, time spent, retention, geography, metros: imported from the organization's own analytics
    (GameAnalytics, Firebase/GA4, Play Console exports). Private to the organization; provenance first_party.
  * Install base and market penetration: Google Play's public install counters (observed, worldwide, lifetime).
  * Competitors' usage is never estimated here: it needs a consented panel or licensed data.
Blank values mean unknown; missing days are never treated as zero.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import re
from collections import defaultdict
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app import retention_benchmarks as rb
from app.models import App, AuditLog, OwnedUsageDaily, PlayListing, TrackedApp, UsageTarget, User, utcnow
from app.security import current_user, require_role

router = APIRouter(prefix="/api/usage", tags=["usage"])

COUNTS = ("dau", "wau", "mau", "new_users", "sessions", "playtime_seconds")
RATES = ("ret_d1", "ret_d7", "ret_d14", "ret_d30")
# Header aliases (lower-case, non-alphanumerics removed) for GameAnalytics / Firebase / Play Console style exports.
ALIASES = {
    "day": ("date", "day", "reportdate"),
    "country": ("country", "countrycode", "region"),
    "city": ("city", "metro", "dma"),
    "dau": ("dau", "dailyactiveusers", "activeusers", "dailyusers", "users"),
    "wau": ("wau", "weeklyactiveusers", "7dayactiveusers"),
    "mau": ("mau", "monthlyactiveusers", "28dayactiveusers", "30dayactiveusers"),
    "new_users": ("newusers", "new_users", "newplayers", "firstopens", "installs", "newdevices"),
    "sessions": ("sessions", "sessioncount", "totalsessions"),
    "playtime_seconds": ("playtimeseconds", "totalplaytimeseconds", "totaltimeseconds", "totalengagementtimeseconds"),
    "avg_session_seconds": ("avgsessionlength", "avgsessionlengthseconds", "averagesessionlength", "avgsessionseconds", "averagesessionduration"),
    "ret_d1": ("retentiond1", "d1", "d1retention", "day1retention", "retd1", "retentionday1"),
    "ret_d7": ("retentiond7", "d7", "d7retention", "day7retention", "retd7", "retentionday7"),
    "ret_d14": ("retentiond14", "d14", "d14retention", "day14retention", "retd14", "retentionday14"),
    "ret_d30": ("retentiond30", "d30", "d30retention", "day30retention", "retd30", "retentionday30"),
}
TEMPLATE = "date,country,city,dau,wau,mau,new_users,sessions,playtime_seconds,ret_d1,ret_d7,ret_d14,ret_d30\n"
TARGET_KEYS = ("dau_mau", "session_minutes", "sessions_per_user", "minutes_per_user", "ret_d1", "ret_d7", "ret_d14", "ret_d30")


def _key(h: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (h or "").lower())


def _map_headers(fields: List[str]) -> Dict[str, str]:
    norm = {_key(f): f for f in fields}
    out = {}
    for target, names in ALIASES.items():
        for n in names:
            if _key(n) in norm:
                out[target] = norm[_key(n)]
                break
    return out


def _int(v: str) -> Optional[int]:
    v = (v or "").strip().replace(",", "")
    if v == "":
        return None
    if not re.fullmatch(r"\d+(\.0+)?", v):
        raise ValueError(v)
    n = int(float(v))
    if n > 10**13:
        raise ValueError(v)
    return n


def _seconds(v: str) -> Optional[float]:
    """Seconds as a number, or mm:ss / hh:mm:ss (GameAnalytics shows durations that way)."""
    v = (v or "").strip()
    if v == "":
        return None
    if re.fullmatch(r"\d+(:\d{1,2}){1,2}", v):
        parts = [int(p) for p in v.split(":")]
        return float(sum(p * 60 ** i for i, p in enumerate(reversed(parts))))
    if not re.fullmatch(r"\d+(\.\d+)?", v):
        raise ValueError(v)
    return float(v)


def _rate(v: str, fraction: bool = False) -> Optional[float]:
    """Retention as a percentage. '35%' → 35.0 always. Without %, the whole column is read on one scale:
    fraction=True (every value in the column ≤ 1, e.g. 0.35) → ×100, otherwise the number is already a percent."""
    v = (v or "").strip()
    if v == "":
        return None
    pct = v.endswith("%")
    v = v.rstrip("%").strip()
    if not re.fullmatch(r"\d+(\.\d+)?", v):
        raise ValueError(v)
    x = float(v)
    if not pct and fraction:
        x *= 100
    if x > 100:
        raise ValueError(v)
    return round(x, 4)


def _fraction_columns(raw: List[dict], cols: Dict[str, str]) -> Dict[str, bool]:
    """A retention column is a 0–1 fraction only when none of its plain (no %) values is above 1.
    Deciding per value would turn 0.8% into 80% in a column of percents."""
    out = {}
    for k in RATES:
        if k not in cols:
            continue
        nums = []
        for r in raw:
            v = (r.get(cols[k]) or "").strip()
            if v and not v.endswith("%") and re.fullmatch(r"\d+(\.\d+)?", v):
                nums.append(float(v))
        out[k] = bool(nums) and max(nums) <= 1
    return out


RATE_DAYS = {"ret_d1": 1, "ret_d7": 7, "ret_d14": 14, "ret_d30": 30}


def mature_rate(r, k: str) -> Optional[float]:
    """Day-N retention of an install cohort exists only once day N has passed when the data was exported.
    Analytics tools report 0% (or a partial value) for younger cohorts; that is not real retention, so it is dropped."""
    v = getattr(r, k)
    if v is None:
        return None
    exported = (r.imported_at or utcnow()).date()
    return v if r.day + dt.timedelta(days=RATE_DAYS[k]) < exported else None


def own_app(db: Session, user: User, app_id: int) -> App:
    t = db.get(TrackedApp, (user.org_id, app_id))
    if not t or t.kind != "own":
        raise HTTPException(404, "Add this app to My Applications (as your own app) first.")
    return t.app


class UsageImport(BaseModel):
    csv: str = Field(min_length=1, max_length=3_000_000)
    source: str = Field(default="GameAnalytics export", min_length=2, max_length=100)
    preview: bool = True


def parse_usage_csv(text: str) -> List[dict]:
    reader = csv.DictReader(io.StringIO(text.lstrip("﻿")))
    if not reader.fieldnames:
        raise HTTPException(422, "CSV has no header row.")
    cols = _map_headers(reader.fieldnames)
    if "day" not in cols:
        raise HTTPException(422, "CSV needs a date column (YYYY-MM-DD). Template: " + TEMPLATE.strip())
    if not any(k in cols for k in (*COUNTS, *RATES, "avg_session_seconds")):
        raise HTTPException(422, "No usage columns recognized. Use: " + TEMPLATE.strip())
    raw = []
    for i, r in enumerate(reader, 2):
        if i > 50001:
            raise HTTPException(422, "Maximum 50,000 rows per import.")
        raw.append(r)
    fraction = _fraction_columns(raw, cols)
    rows, seen = [], set()
    today = dt.date.today()
    for i, r in enumerate(raw, 2):
        try:
            day = dt.date.fromisoformat((r.get(cols["day"]) or "").strip()[:10])
            cc = ((r.get(cols["country"]) or "") if "country" in cols else "").strip().lower() or "ww"
            if cc in ("all", "total", "worldwide", "world", "global", "(not set)"):
                cc = "ww"
            if not re.fullmatch(r"[a-z]{2}", cc) or day >= today:
                raise ValueError("country/date")
            city = ((r.get(cols["city"]) or "") if "city" in cols else "").strip()[:120]
            if city.lower() in ("(not set)", "unknown", "all"):
                city = ""
            row = {"day": day, "country": cc, "city": city}
            for k in COUNTS:
                row[k] = _int(r.get(cols[k], "")) if k in cols else None
            for k in RATES:
                row[k] = _rate(r.get(cols[k], ""), fraction.get(k, False)) if k in cols else None
            if row["playtime_seconds"] is None and "avg_session_seconds" in cols and row["sessions"] is not None:
                avg = _seconds(r.get(cols["avg_session_seconds"], ""))
                row["playtime_seconds"] = round(avg * row["sessions"]) if avg is not None else None
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(422, f"Invalid value in row {i}. Dates must be completed past days (YYYY-MM-DD), country a "
                                     "two-letter code or blank for worldwide, counts whole numbers, retention 0–100% or 0–1.")
        key = (day, cc, city.lower())
        if key in seen:
            raise HTTPException(422, f"Duplicate row {i}: {day} {cc.upper()} {city}".strip())
        seen.add(key)
        if all(row[k] is None for k in (*COUNTS, *RATES)):
            continue
        rows.append(row)
    if not rows:
        raise HTTPException(422, "CSV has no usage values.")
    return rows


@router.get("/template")
def template(_: User = Depends(current_user)):
    return {"csv": TEMPLATE, "aliases": {k: list(v) for k, v in ALIASES.items()},
            "notes": ["Leave country blank (or 'ww') for worldwide totals; add rows per country for Geographic Usage.",
                      "Add a city column for Metro Usage.", "WAU/MAU only when your analytics reports them (unique users).",
                      "Retention: % of that day's new users who came back on day 1/7/14/30.",
                      "Average session length (seconds or mm:ss) is converted to total time using sessions."]}


@router.post("/{app_id:int}/import")
def import_usage(app_id: int, body: UsageImport, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own_app(db, user, app_id)
    rows = parse_usage_csv(body.csv)
    filled = {k: sum(1 for r in rows if r[k] is not None) for k in (*COUNTS, *RATES)}
    summary = {"rows": len(rows), "from": str(min(r["day"] for r in rows)), "to": str(max(r["day"] for r in rows)),
               "countries": sorted({r["country"] for r in rows}), "cities": len({r["city"] for r in rows if r["city"]}),
               "columns": {k: v for k, v in filled.items() if v}, "source": body.source}
    if body.preview:
        return {"preview": True, **summary, "sample": [{**r, "day": str(r["day"])} for r in rows[:5]]}
    existing = {(r.day, r.country, r.city.lower()): r for r in db.scalars(select(OwnedUsageDaily).where(
        OwnedUsageDaily.org_id == user.org_id, OwnedUsageDaily.app_id == app_id,
        OwnedUsageDaily.day.between(min(r["day"] for r in rows), max(r["day"] for r in rows))))}
    new, updated = 0, 0
    for r in rows:
        row = existing.get((r["day"], r["country"], r["city"].lower()))
        if row is None:
            row = OwnedUsageDaily(org_id=user.org_id, app_id=app_id, day=r["day"], country=r["country"], city=r["city"])
            db.add(row)
            new += 1
        else:
            updated += 1
        for k in (*COUNTS, *RATES):  # a re-import fills or replaces supplied columns; omitted columns keep earlier values
            if r[k] is not None:
                setattr(row, k, r[k])
        row.source, row.imported_at = body.source, utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="usage.import", target=str(app_id), meta={**summary, "new": new, "updated": updated}))
    db.commit()
    return {"preview": False, **summary, "new": new, "updated": updated}


@router.delete("/{app_id:int}/data")
def clear_usage(app_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    own_app(db, user, app_id)
    n = db.execute(delete(OwnedUsageDaily).where(OwnedUsageDaily.org_id == user.org_id, OwnedUsageDaily.app_id == app_id)).rowcount
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="usage.clear", target=str(app_id), meta={"rows": n}))
    db.commit()
    return {"deleted": n}


# ------------------------------------------------------------------ metrics
def _div(a, b, scale=1.0):
    return round(a / b * scale, 4) if a is not None and b else None


def _wavg(pairs):
    """Weighted average of (value, weight); unweighted when no weights are known."""
    pairs = [(v, w) for v, w in pairs if v is not None]
    if not pairs:
        return None
    tw = sum(w or 0 for _, w in pairs)
    if tw:
        return round(sum(v * (w or 0) for v, w in pairs) / tw, 2)
    return round(sum(v for v, _ in pairs) / len(pairs), 2)


def day_totals(rows: List[OwnedUsageDaily]) -> Dict[dt.date, dict]:
    """One total per day: the worldwide row when supplied, otherwise the sum of country rows (cities excluded).
    WAU/MAU are taken only from worldwide rows (unique users cannot be added across countries)."""
    by_day: Dict[dt.date, dict] = {}
    groups = defaultdict(list)
    for r in rows:
        if not r.city:
            groups[r.day].append(r)
    for day, rs in groups.items():
        ww = [r for r in rs if r.country == "ww"]
        if ww:
            w = ww[0]
            t = {k: getattr(w, k) for k in COUNTS}
            t.update({k: mature_rate(w, k) for k in RATES})
            t["basis"] = "worldwide"
        else:
            t = {}
            for k in ("dau", "new_users", "sessions", "playtime_seconds"):
                vals = [getattr(r, k) for r in rs if getattr(r, k) is not None]
                t[k] = sum(vals) if vals else None
            t["wau"] = t["mau"] = None
            for k in RATES:
                t[k] = _wavg([(mature_rate(r, k), r.new_users) for r in rs])
            t["basis"] = f"sum of {len(rs)} countries"
        by_day[day] = t
    return by_day


def derived(t: dict) -> dict:
    return {"dau_mau": _div(t.get("dau"), t.get("mau"), 100), "dau_wau": _div(t.get("dau"), t.get("wau"), 100),
            "session_minutes": _div(t.get("playtime_seconds"), t.get("sessions"), 1 / 60),
            "sessions_per_user": _div(t.get("sessions"), t.get("dau")),
            "minutes_per_user": _div(t.get("playtime_seconds"), t.get("dau"), 1 / 60),
            "churn_d30": round(100 - t["ret_d30"], 2) if t.get("ret_d30") is not None else None}


def summarize(days: Dict[dt.date, dict]) -> dict:
    vals = list(days.values())
    if not vals:
        return {}

    def avg(k):
        xs = [v[k] for v in vals if v.get(k) is not None]
        return round(sum(xs) / len(xs), 2) if xs else None

    def tot(k):
        xs = [v[k] for v in vals if v.get(k) is not None]
        return sum(xs) if xs else None
    last = max(days)
    latest = {k: next((days[d][k] for d in sorted(days, reverse=True) if days[d].get(k) is not None), None) for k in ("wau", "mau")}
    s = {"avg_dau": avg("dau"), "latest_wau": latest["wau"], "latest_mau": latest["mau"], "total_new_users": tot("new_users"),
         "total_sessions": tot("sessions"), "total_playtime_seconds": tot("playtime_seconds"), "avg_sessions_per_day": avg("sessions"),
         **{k: _wavg([(v.get(k), v.get("new_users")) for v in vals]) for k in RATES}}
    pairs = [(v["dau"], v["mau"]) for v in vals if v.get("dau") is not None and v.get("mau")]
    s["dau_mau"] = round(sum(a / b for a, b in pairs) / len(pairs) * 100, 2) if pairs else None
    s["session_minutes"] = _div(s["total_playtime_seconds"], s["total_sessions"], 1 / 60)
    dau_with_sessions = sum(v["dau"] for v in vals if v.get("dau") is not None and v.get("sessions") is not None)
    s["sessions_per_user"] = _div(sum(v["sessions"] for v in vals if v.get("dau") is not None and v.get("sessions") is not None), dau_with_sessions)
    dau_with_time = sum(v["dau"] for v in vals if v.get("dau") is not None and v.get("playtime_seconds") is not None)
    s["minutes_per_user"] = _div(sum(v["playtime_seconds"] for v in vals if v.get("dau") is not None and v.get("playtime_seconds") is not None), dau_with_time, 1 / 60)
    s["churn_d30"] = round(100 - s["ret_d30"], 2) if s.get("ret_d30") is not None else None
    s["days_with_data"] = len(vals)
    s["last_day"] = str(last)
    return s


def growth(days: Dict[dt.date, dict], window: int = 7) -> dict:
    """Average DAU of the last `window` days with data vs the `window` days before; MAU first vs last."""
    pts = sorted((d, v["dau"]) for d, v in days.items() if v.get("dau") is not None)
    out = {"dau_change_pct": None, "window": window, "reason": None}
    if len(pts) < window * 2:
        out["reason"] = f"Needs at least {window * 2} days of DAU (have {len(pts)})"
    else:
        cur = sum(v for _, v in pts[-window:]) / window
        prev = sum(v for _, v in pts[-2 * window:-window]) / window
        out.update(current_avg=round(cur, 1), previous_avg=round(prev, 1), dau_change_pct=_div(cur - prev, prev, 100))
    mau = sorted((d, v["mau"]) for d, v in days.items() if v.get("mau"))
    out["mau_change_pct"] = _div(mau[-1][1] - mau[0][1], mau[0][1], 100) if len(mau) >= 2 else None
    return out


@router.get("/apps")
def usage_apps(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracked = db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id, TrackedApp.kind == "own")).all()
    cov = {a: (n, lo, hi) for a, n, lo, hi in db.execute(
        select(OwnedUsageDaily.app_id, func.count(), func.min(OwnedUsageDaily.day), func.max(OwnedUsageDaily.day))
        .where(OwnedUsageDaily.org_id == user.org_id).group_by(OwnedUsageDaily.app_id))}
    return {"data": [{"id": t.app_id, "name": t.app.name, "store": t.app.store, "icon_url": t.app.icon_url,
                      "rows": cov.get(t.app_id, (0,))[0],
                      "from": str(cov[t.app_id][1]) if t.app_id in cov else None,
                      "to": str(cov[t.app_id][2]) if t.app_id in cov else None} for t in tracked]}


@router.get("/{app_id:int}/metrics")
def metrics(app_id: int, start: Optional[dt.date] = None, end: Optional[dt.date] = None, country: str = "",
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    app = own_app(db, user, app_id)
    q = select(OwnedUsageDaily).where(OwnedUsageDaily.org_id == user.org_id, OwnedUsageDaily.app_id == app_id)
    if start:
        q = q.where(OwnedUsageDaily.day >= start)
    if end:
        q = q.where(OwnedUsageDaily.day <= end)
    rows = db.scalars(q.order_by(OwnedUsageDaily.day)).all()
    cc = country.lower().strip()
    scoped = [r for r in rows if r.country == cc] if cc else rows
    days = day_totals(scoped)
    series = [{"date": str(d), **{k: v for k, v in t.items()}, **derived(t)} for d, t in sorted(days.items())]
    geo = defaultdict(lambda: {"dau": [], "new_users": 0, "sessions": 0, "playtime_seconds": 0, "ret": defaultdict(list)})
    metro = defaultdict(lambda: {"dau": [], "new_users": 0, "sessions": 0})
    for r in rows:
        bucket = metro[(r.city, r.country)] if r.city else (geo[r.country] if r.country != "ww" else None)
        if bucket is None:
            continue
        if r.dau is not None:
            bucket["dau"].append(r.dau)
        for k in ("new_users", "sessions") + (("playtime_seconds",) if not r.city else ()):
            bucket[k] += getattr(r, k) or 0
        if not r.city:
            for k in RATES:
                bucket["ret"][k].append((mature_rate(r, k), r.new_users))

    def avgl(xs):
        return round(sum(xs) / len(xs), 1) if xs else None
    geo_rows = sorted([{"country": c, "avg_dau": avgl(v["dau"]), "days": len(v["dau"]), "new_users": v["new_users"] or None,
                        "sessions": v["sessions"] or None, "minutes_per_user": None,
                        **{k: _wavg(v["ret"][k]) for k in RATES}} for c, v in geo.items()],
                      key=lambda x: -(x["avg_dau"] or 0))
    total_geo = sum(g["avg_dau"] or 0 for g in geo_rows)
    for g in geo_rows:
        g["share_pct"] = _div(g["avg_dau"], total_geo, 100)
    metro_rows = sorted([{"city": c, "country": k, "avg_dau": avgl(v["dau"]), "days": len(v["dau"]),
                          "new_users": v["new_users"] or None, "sessions": v["sessions"] or None}
                         for (c, k), v in metro.items()], key=lambda x: -(x["avg_dau"] or 0))
    total_metro = sum(m["avg_dau"] or 0 for m in metro_rows)
    for m in metro_rows:
        m["share_pct"] = _div(m["avg_dau"], total_metro, 100)
    return {"app": {"id": app.id, "name": app.name, "icon_url": app.icon_url}, "series": series, "summary": summarize(days),
            "growth": growth(days), "geography": geo_rows, "metros": metro_rows,
            "countries": sorted({r.country for r in rows if r.country != "ww"}),
            "sources": sorted({r.source for r in rows}),
            "meta": {"provenance": "first_party", "country": cc or "all",
                     "note": "Imported from your analytics. Missing days are unknown, not zero. WAU/MAU appear only where your tool reported them."}}


@router.get("/benchmark")
def benchmark(start: Optional[dt.date] = None, end: Optional[dt.date] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    apps = usage_apps(user, db)["data"]
    out = []
    for a in apps:
        q = select(OwnedUsageDaily).where(OwnedUsageDaily.org_id == user.org_id, OwnedUsageDaily.app_id == a["id"])
        if start:
            q = q.where(OwnedUsageDaily.day >= start)
        if end:
            q = q.where(OwnedUsageDaily.day <= end)
        out.append({**a, "summary": summarize(day_totals(db.scalars(q).all()))})
    t = db.get(UsageTarget, user.org_id)
    return {"apps": out, "targets": t.targets if t else {},
            "meta": {"note": "Compared with your own games and the targets you set. No industry averages are invented."}}


@router.get("/retention-benchmarks")
def retention_benchmarks(app_id: Optional[int] = None, genre: str = "", user: User = Depends(current_user),
                         db: Session = Depends(get_db)):
    """Published genre medians to compare your retention with. Genre: the one asked for, else your game's store genre."""
    store_genre = None
    if app_id is not None:
        store_genre = own_app(db, user, app_id).primary_genre
    chosen = rb.match_genre(genre) if genre else rb.match_genre(store_genre)
    if genre and not chosen:
        raise HTTPException(422, f"No published benchmark for genre '{genre}'.")
    return {"source": rb.SOURCE, "store_genre": store_genre, "matched": chosen is not None,
            "benchmark": rb.genre_benchmark(chosen) if chosen else None,
            "genres": sorted(rb.GENRE_MONTHLY), "global": rb.GLOBAL,
            "meta": {"provenance": "published",
                     "note": "Median game in the genre, from a published report. Not a competitor's data and not our estimate. "
                             "GameAnalytics measures day 28; it is compared with your D30 only as a close reference."}}


class TargetsIn(BaseModel):
    targets: Dict[str, Optional[float]]


@router.put("/targets")
def set_targets(body: TargetsIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    clean = {}
    for k, v in body.targets.items():
        if k not in TARGET_KEYS:
            raise HTTPException(422, f"Unknown target {k}")
        if v is not None:
            if v < 0 or (k.startswith("ret_") or k == "dau_mau") and v > 100:
                raise HTTPException(422, f"Target {k} is out of range")
            clean[k] = v
    t = db.get(UsageTarget, user.org_id) or UsageTarget(org_id=user.org_id)
    t.targets, t.updated_at = clean, utcnow()
    db.merge(t)
    db.commit()
    return {"targets": clean}


@router.get("/install-base")
def install_base(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Public Google Play install counters (worldwide, lifetime) for your apps and competitors, with genre share."""
    from app import tracking
    tracked = db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id)).all()
    ids = [t.app_id for t in tracked]
    inst = tracking.install_metrics_for(db, ids)
    listings = {p.app_id: p for p in db.scalars(select(PlayListing).where(PlayListing.app_id.in_(ids)))} if ids else {}
    genre_totals: Dict[str, tuple] = {}
    rows = []
    for t in tracked:
        a = t.app
        counter = (inst.get(a.id) or {}).get("counter") or (listings.get(a.id).max_installs if listings.get(a.id) else None)
        genre = a.primary_genre or ""
        if a.store == "google_play" and genre and genre not in genre_totals:
            total, n = db.execute(select(func.sum(PlayListing.max_installs), func.count()).join(App, App.id == PlayListing.app_id)
                                  .where(App.store == "google_play", App.primary_genre == genre, PlayListing.max_installs.isnot(None))).one()
            genre_totals[genre] = (total or 0, n or 0)
        gt, gn = genre_totals.get(genre, (0, 0))
        m = inst.get(a.id) or {}
        rows.append({"id": a.id, "name": a.name, "icon_url": a.icon_url, "store": a.store, "kind": t.kind, "genre": genre,
                     "install_counter": counter, "installs_30d": (m.get("last_30d") or {}).get("value"),
                     "installs_30d_reason": (m.get("last_30d") or {}).get("reason"),
                     "by_month": m.get("by_month", []), "as_of": m.get("as_of"),
                     "genre_apps": gn, "genre_installs": gt or None,
                     "genre_share_pct": _div(counter, gt, 100) if counter and gt else None})
    return {"data": sorted(rows, key=lambda r: -(r["install_counter"] or 0)),
            "meta": {"provenance": "observed", "source": "Google Play public install counter (worldwide, lifetime lower bound)",
                     "note": "Genre share compares lifetime Play installs with the other games of the same genre in this database, "
                             "not every app in the store. Apple does not publish install counts."}}
