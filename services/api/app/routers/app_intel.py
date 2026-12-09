"""App Intelligence: revenue per download, market share and ad-SDK adoption for the apps in an observed chart.

- Revenue/download & market share use AppGazers' public 30-day revenue and download bands (Estimated), cached in
  appgazers_estimates; coverage (how many chart apps have an estimate) is always reported.
- SDK intelligence uses each developer's app-ads.txt (IAB spec, Observed): ad networks with a DIRECT account.
"""
from __future__ import annotations

import concurrent.futures as cf
import datetime as dt
import statistics
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import SessionLocal, get_db
from app.models import App, AppAdsScan, AppgazersEstimate, Publisher, RankSnapshot, User, utcnow
from app.security import current_user, require_role
from app.serializers import publisher_brief

router = APIRouter(prefix="/api/app-intel", tags=["app-intelligence"])
STORE = Query("google_play", pattern="^(ios|google_play)$")
CC = Query("pk", pattern="^[a-z]{2}$")
CHART = Query("free", pattern="^(free|paid|grossing)$")


def _default_cat(store: str) -> str:
    return "GAME" if store == "google_play" else "6014"


def chart_apps(db: Session, store: str, country: str, category_id: Optional[str], chart: str, limit: int = 100):
    cat = category_id or _default_cat(store)
    latest = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat, RankSnapshot.chart == chart))
    if not latest:
        return None, []
    rows = db.execute(select(RankSnapshot.rank, App).join(App, App.id == RankSnapshot.app_id)
                      .options(joinedload(App.publisher))
                      .where(RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
                             RankSnapshot.chart == chart, RankSnapshot.captured_hour == latest)
                      .order_by(RankSnapshot.rank).limit(limit)).unique().all()
    return latest, rows


def _app(a: App, rank: int) -> dict:
    return {"id": a.id, "name": a.name, "icon_url": a.icon_url, "store": a.store, "rank": rank,
            "publisher": publisher_brief(a.publisher), "primary_genre": a.primary_genre}


def _meta(store, country, cat, chart, latest, total, covered, extra=None):
    return {"store": store, "country": country, "category_id": cat or _default_cat(store), "chart": chart,
            "captured_at": latest.isoformat() if latest else None, "chart_size": total, "covered": covered,
            "coverage": round(covered / total, 3) if total else 0, **(extra or {})}


# ------------------------------------------------------------------ estimates refresh (AppGazers)
@router.post("/estimates/refresh")
def refresh_estimates(store: str = STORE, country: str = CC, category_id: Optional[str] = None, chart: str = CHART,
                      limit: int = Query(50, ge=1, le=100), _: User = Depends(require_role("member")),
                      db: Session = Depends(get_db)):
    """Fetch (or reuse <24h cache) AppGazers bands for the top `limit` apps of a chart."""
    from app import appgazers
    latest, rows = chart_apps(db, store, country, category_id, chart, limit)
    counts = {}
    for _, a in rows:
        r = appgazers.get_or_fetch(db, a)
        db.commit()
        key = r.status if r else "failed"
        counts[key] = counts.get(key, 0) + 1
    return {"fetched": len(rows), "statuses": counts}


def _estimates(db, rows):
    ids = [a.id for _, a in rows]
    return {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(ids)))}


# ------------------------------------------------------------------ revenue per download
@router.get("/revenue-per-download")
def revenue_per_download(store: str = STORE, country: str = CC, category_id: Optional[str] = None, chart: str = CHART,
                         user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app import revenue_model as rm
    latest, rows = chart_apps(db, store, country, category_id, chart)
    est = _estimates(db, rows)
    data, genre = [], {}
    for rank, a in rows:
        e = est.get(a.id)
        row = {**_app(a, rank), "status": e.status if e else "not_fetched"}
        bounded = bool(e and e.revenue_low and e.revenue_high and e.downloads_low and e.downloads_high)
        if e and e.status == "estimated" and bounded:
            rpd = e.revenue_mid / e.downloads_mid
            low = (e.revenue_low / e.downloads_high) if e.revenue_low and e.downloads_high else None
            high = (e.revenue_high / e.downloads_low) if e.revenue_high and e.downloads_low else None
            row.update({"revenue": {"low": e.revenue_low, "high": e.revenue_high, "mid": e.revenue_mid, "display": e.revenue_display},
                        "downloads": {"low": e.downloads_low, "high": e.downloads_high, "mid": e.downloads_mid, "display": e.downloads_display},
                        "rpd": rpd, "rpd_low": low, "rpd_high": high, "period": e.period_label, "currency": e.currency or "USD"})
            genre.setdefault(a.primary_genre or "Other", []).append(rpd)
        elif e and e.status == "estimated":  # one band is open-ended ("< 5K"): a ratio would be meaningless
            row.update({"status": "open_band", "revenue": {"display": e.revenue_display}, "downloads": {"display": e.downloads_display},
                        "period": e.period_label})
        elif e and e.status == "below_floor":
            row.update({"revenue": {"display": e.revenue_display}, "downloads": {"display": e.downloads_display, "mid": e.downloads_mid},
                        "period": e.period_label})
        data.append(row)
    rpds = [r["rpd"] for r in data if r.get("rpd") is not None]
    cal = rm.calibration(db, user.org_id)
    own = [{"name": x["name"], "rpi": x["rpi"], "currency": x["currency"], "downloads": x["downloads"], "revenue": x["revenue"]}
           for x in cal["apps"]] if cal["status"] == "ready" else []
    by_genre = sorted([{"genre": g, "apps": len(v), "median_rpd": statistics.median(v)} for g, v in genre.items()],
                      key=lambda x: -x["median_rpd"])
    return {"data": data, "by_genre": by_genre,
            "summary": {"median_rpd": statistics.median(rpds) if rpds else None, "apps_with_rpd": len(rpds),
                        "own_apps": own, "own_status": cal["status"]},
            "meta": _meta(store, country, category_id, chart, latest, len(rows), len(rpds),
                          {"source": "AppGazers public 30-day bands (worldwide gross in-app spend ÷ downloads)",
                           "provenance": "estimated", "not_fetched": sum(1 for r in data if r["status"] == "not_fetched")})}


# ------------------------------------------------------------------ market share
@router.get("/market-share")
def market_share(store: str = STORE, country: str = CC, category_id: Optional[str] = None, chart: str = CHART,
                 _: User = Depends(current_user), db: Session = Depends(get_db)):
    latest, rows = chart_apps(db, store, country, category_id, chart)
    est = _estimates(db, rows)
    apps, pubs = [], {}
    for rank, a in rows:
        e = est.get(a.id)
        if not e or e.status not in ("estimated", "below_floor"):
            continue
        dl = e.downloads_mid or 0
        rev = e.revenue_mid or 0  # below_floor (< $5K) counts as ~0 revenue
        apps.append({**_app(a, rank), "downloads": dl, "revenue": rev, "downloads_display": e.downloads_display,
                     "revenue_display": e.revenue_display, "status": e.status})
        key = a.publisher.id if a.publisher else -a.id
        p = pubs.setdefault(key, {"publisher": publisher_brief(a.publisher) or {"name": "Unknown"}, "apps": 0, "downloads": 0, "revenue": 0})
        p["apps"] += 1
        p["downloads"] += dl
        p["revenue"] += rev
    tot_dl = sum(x["downloads"] for x in apps) or 0
    tot_rev = sum(x["revenue"] for x in apps) or 0
    for x in list(apps) + list(pubs.values()):
        x["downloads_share"] = x["downloads"] / tot_dl if tot_dl else None
        x["revenue_share"] = x["revenue"] / tot_rev if tot_rev else None
    top_rev = sorted(pubs.values(), key=lambda p: -p["revenue"])
    hhi = round(sum((p["revenue_share"] or 0) ** 2 for p in pubs.values()) * 10000) if tot_rev else None
    return {"apps": sorted(apps, key=lambda x: -x["revenue"]), "publishers": top_rev,
            "summary": {"total_downloads": tot_dl, "total_revenue": tot_rev,
                        "top3_revenue_share": sum((p["revenue_share"] or 0) for p in top_rev[:3]) if tot_rev else None,
                        "hhi_revenue": hhi, "period": next((e.period_label for e in est.values() if e.period_label), "")},
            "meta": _meta(store, country, category_id, chart, latest, len(rows), len(apps),
                          {"source": "AppGazers public 30-day bands (midpoints); share among chart apps with an estimate",
                           "provenance": "estimated"})}


# ------------------------------------------------------------------ SDK intelligence (app-ads.txt)
def _website_for(db: Session, a: App) -> str:
    pub = a.publisher
    if pub and pub.website:
        return pub.website
    from app import store_details as sd
    try:
        if a.store == "google_play":
            b = sd.play_briefs([a.external_id], a.metadata_country or "us").get(a.external_id) or {}
            site = b.get("developer_website") or ""
        else:
            site = (sd.appstore_details(a.external_id, a.metadata_country or "us").get("developer") or {}).get("website") or ""
    except Exception:
        site = ""
    if site and pub:
        pub.website = site[:500]
    return site


def _scan_one(publisher_id: int, website: str) -> None:
    from app import store_details as sd
    try:
        summary = sd.app_ads(website)
    except Exception as exc:
        summary = {"state": "error", "error": str(exc)[:200]}
    db = SessionLocal()
    try:
        row = db.get(AppAdsScan, publisher_id) or AppAdsScan(publisher_id=publisher_id)
        row.website, row.state, row.summary, row.fetched_at = website[:500], summary.get("state", ""), summary, utcnow()
        db.merge(row)
        db.commit()
    finally:
        db.close()


@router.post("/sdk/scan")
def sdk_scan(store: str = STORE, country: str = CC, category_id: Optional[str] = None, chart: str = CHART,
             _: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Read app-ads.txt for every developer in the chart (cached 7 days per developer)."""
    latest, rows = chart_apps(db, store, country, category_id, chart)
    fresh = utcnow() - dt.timedelta(days=7)
    todo = {}
    for _, a in rows:
        if not a.publisher_id or a.publisher_id in todo:
            continue
        scan = db.get(AppAdsScan, a.publisher_id)
        if scan and scan.fetched_at >= fresh:
            continue
        site = _website_for(db, a)
        todo[a.publisher_id] = site
    db.commit()
    with cf.ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda kv: _scan_one(*kv), todo.items()))
    return {"scanned": len(todo), "chart_size": len(rows)}


@router.get("/sdk")
def sdk(store: str = STORE, country: str = CC, category_id: Optional[str] = None, chart: str = CHART,
        _: User = Depends(current_user), db: Session = Depends(get_db)):
    latest, rows = chart_apps(db, store, country, category_id, chart)
    pub_ids = {a.publisher_id for _, a in rows if a.publisher_id}
    scans = {s.publisher_id: s for s in db.scalars(select(AppAdsScan).where(AppAdsScan.publisher_id.in_(pub_ids)))}
    networks, apps, states = {}, [], {}
    for rank, a in rows:
        s = scans.get(a.publisher_id)
        state = s.state if s else "not_scanned"
        states[state] = states.get(state, 0) + 1
        nets = [n for n in (s.summary.get("networks", []) if s and s.summary else []) if n.get("kind") == "sdk"]
        apps.append({**_app(a, rank), "state": state, "website": s.website if s else "",
                     "file_url": (s.summary or {}).get("file_url", "") if s else "",
                     "networks": [{"key": n["key"], "name": n["name"], "direct_count": n["direct_count"]} for n in nets],
                     "platforms": (s.summary or {}).get("platforms") if s else None})
        for n in nets:
            g = networks.setdefault(n["key"], {"key": n["key"], "name": n["name"], "apps": 0, "publishers": set(), "examples": []})
            g["apps"] += 1
            g["publishers"].add(a.publisher_id)
            if len(g["examples"]) < 5:
                g["examples"].append({"id": a.id, "name": a.name, "icon_url": a.icon_url})
    read = sum(1 for x in apps if x["state"] == "ok")
    out = sorted(({**g, "publishers": len(g["publishers"]), "adoption": g["apps"] / read if read else None}
                  for g in networks.values()), key=lambda g: -g["apps"])
    return {"networks": out, "apps": apps, "states": states,
            "meta": _meta(store, country, category_id, chart, latest, len(rows), read,
                          {"source": "Developers' app-ads.txt (IAB): ad networks holding a DIRECT seller account",
                           "provenance": "observed",
                           "last_scan": max((s.fetched_at for s in scans.values()), default=None) and
                           max(s.fetched_at for s in scans.values()).isoformat()})}


def refresh_top_charts(db: Session, countries=("pk", "us"), limit: int = 50) -> dict:
    """Daily pipeline step: AppGazers bands + app-ads.txt for the top game charts of both stores."""
    from app import appgazers
    out = {"estimates": 0, "sdk_scanned": 0}
    for store in ("google_play", "ios"):
        for cc in countries:
            for chart in ("free", "grossing"):
                _, rows = chart_apps(db, store, cc, None, chart, limit)
                for _, a in rows:
                    appgazers.get_or_fetch(db, a)
                    db.commit()
                    out["estimates"] += 1
                out["sdk_scanned"] += sdk_scan(store=store, country=cc, category_id=None, chart=chart, _=None, db=db)["scanned"]
    return out
