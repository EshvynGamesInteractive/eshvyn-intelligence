"""Publisher Intelligence: revenue, growth, market share, HQ countries and advertising activity.

- Revenue/downloads: AppGazers public 30-day bands summed over a publisher's apps (Estimated, coverage reported).
- Growth: daily public counters (Play install counter, App Store rating counts), chart positions over time,
  release cadence (Observed).
- Market share: share of chart positions (Observed) and of estimated revenue/downloads among a chart's apps.
- Countries: developer HQ country from the Google Play legal (DSA) address, or matched by developer name.
- Advertising: Google Ads Transparency Center (public): verified advertiser, ad counts worldwide and per region.
"""
from __future__ import annotations

import datetime as dt
import re
import time
import unicodedata
from typing import Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import (App, AppgazersEstimate, AppSnapshot, PlayListing, Publisher, PublisherAdActivity, RankSnapshot,
                        User, utcnow)
from app.security import current_user, require_role

router = APIRouter(prefix="/api/publisher-intel", tags=["publisher-intelligence"])
STORE = Query("google_play", pattern="^(ios|google_play)$")
CC = Query("pk", pattern="^[a-z]{2}$")
CHART = Query("free", pattern="^(free|paid|grossing|all)$")


def _pub(p: Optional[Publisher]) -> dict:
    return {"id": p.id, "name": p.name, "store": p.store, "country": p.country, "country_source": p.country_source} if p else {"name": "Unknown"}


def _latest_hour(db, store, country):
    return db.scalar(select(func.max(RankSnapshot.captured_hour)).where(RankSnapshot.store == store, RankSnapshot.country == country))


def _chart_rows(db: Session, store: str, country: str, chart: str = "all", category_id: Optional[str] = None, hour=None):
    """(rank, chart, category, app) for the latest collection run of a store/country (optionally one chart/category)."""
    hour = hour or _latest_hour(db, store, country)
    if not hour:
        return None, []
    day0 = hour.replace(minute=0, second=0, microsecond=0) - dt.timedelta(hours=3)
    q = (select(RankSnapshot.rank, RankSnapshot.chart, RankSnapshot.category_id, App).join(App, App.id == RankSnapshot.app_id)
         .options(joinedload(App.publisher))
         .where(RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.captured_hour > day0,
                RankSnapshot.captured_hour <= hour))
    if chart != "all":
        q = q.where(RankSnapshot.chart == chart)
    if category_id:
        q = q.where(RankSnapshot.category_id == category_id)
    rows = db.execute(q).unique().all()
    # keep each (app, chart, category) once: the latest run inside the window
    seen, out = set(), []
    for r in rows:
        k = (r[3].id, r[1], r[2])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return hour, out


# ------------------------------------------------------------------ per-publisher metrics (profile)
@router.get("/{pub_id}/metrics")
def publisher_metrics(pub_id: int, fetch: bool = False, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Publisher, pub_id)
    if not p:
        raise HTTPException(404, "Publisher not found")
    apps = list(db.scalars(select(App).where(App.publisher_id == p.id).order_by(App.rating_count.desc().nullslast())))
    ids = [a.id for a in apps]
    if fetch:  # fill missing AppGazers bands for the biggest apps (≈0.6 s each)
        from app import appgazers
        for a in apps[:30]:
            appgazers.get_or_fetch(db, a)
        db.commit()
    est = {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(ids)))}
    have = [e for e in est.values() if e.status in ("estimated", "below_floor")]
    rev = sum(e.revenue_mid or 0 for e in have)
    dls = sum(e.downloads_mid or 0 for e in have)
    by_app = sorted(({"id": a.id, "name": a.name, "icon_url": a.icon_url, "revenue_mid": est[a.id].revenue_mid,
                      "revenue_display": est[a.id].revenue_display, "downloads_display": est[a.id].downloads_display}
                     for a in apps if a.id in est and est[a.id].status in ("estimated", "below_floor")),
                    key=lambda x: -(x["revenue_mid"] or 0))
    counters = dict(db.execute(select(PlayListing.app_id, PlayListing.max_installs).where(PlayListing.app_id.in_(ids))).all())
    growth = _publisher_growth(db, p.store, ids)
    today = dt.date.today()
    launches = {"last_90d": sum(1 for a in apps if a.release_date and (today - a.release_date).days <= 90),
                "last_365d": sum(1 for a in apps if a.release_date and (today - a.release_date).days <= 365)}
    return {"revenue": {"value": rev if have else None, "downloads": dls if have else None, "apps_estimated": len(have),
                        "apps": len(apps), "not_fetched": sum(1 for a in apps[:30] if a.id not in est),
                        "period": next((e.period_label for e in have if e.period_label), ""), "by_app": by_app[:10],
                        "provenance": "estimated", "source": "AppGazers public 30-day bands, summed over the publisher's apps"},
            "installs_counter": sum(v for v in counters.values() if v) or None,
            "installs_counter_apps": sum(1 for v in counters.values() if v),
            "growth": growth, "launches": launches}


def _publisher_growth(db: Session, store: str, app_ids: List[int], days: int = 30) -> dict:
    if not app_ids:
        return {}
    since = dt.date.today() - dt.timedelta(days=days)
    col = AppSnapshot.max_installs if store == "google_play" else AppSnapshot.rating_count
    rows = db.execute(select(AppSnapshot.app_id, AppSnapshot.captured_on, func.max(col))
                      .where(AppSnapshot.app_id.in_(app_ids), AppSnapshot.captured_on >= since, col.isnot(None))
                      .group_by(AppSnapshot.app_id, AppSnapshot.captured_on)).all()
    series: Dict[int, list] = {}
    for a, d, v in rows:
        series.setdefault(a, []).append((d, v))
    gained, span, apps, first, last = 0, 0, 0, None, None
    for pts in series.values():
        pts.sort()
        if len(pts) < 2 or pts[-1][1] < pts[0][1]:
            continue
        gained += pts[-1][1] - pts[0][1]
        span = max(span, (pts[-1][0] - pts[0][0]).days)
        apps += 1
        first = min(first or pts[0][0], pts[0][0])
        last = max(last or pts[-1][0], pts[-1][0])
    # chart positions now vs the previous collection run (>=12h earlier)
    hours = list(db.scalars(select(RankSnapshot.captured_hour).where(RankSnapshot.app_id.in_(app_ids))
                            .distinct().order_by(RankSnapshot.captured_hour.desc()).limit(80)))
    pos_now = pos_prev = None
    if hours:
        latest = hours[0]
        prev = next((h for h in hours if latest - h >= dt.timedelta(hours=12)), None)
        cnt = lambda lo, hi: db.scalar(select(func.count()).where(RankSnapshot.app_id.in_(app_ids), RankSnapshot.captured_hour > lo,
                                                                  RankSnapshot.captured_hour <= hi))
        pos_now = cnt(latest - dt.timedelta(hours=3), latest)
        pos_prev = cnt(prev - dt.timedelta(hours=3), prev) if prev else None
    return {"metric": "installs" if store == "google_play" else "ratings", "gained": gained if apps else None,
            "per_day": gained / (span or 1) if apps else None, "apps": apps, "days": span,
            "from": first.isoformat() if first else None, "to": last.isoformat() if last else None,
            "chart_positions": pos_now, "chart_positions_prev": pos_prev}


# ------------------------------------------------------------------ rankings over a store/country
def _scope_apps(db, store, country, games_only=False):
    hour, rows = _chart_rows(db, store, country)
    if games_only:
        rows = [r for r in rows if r[3].is_game]
    apps = {}
    for rank, chart, cat, a in rows:
        apps.setdefault(a.id, a)
    return hour, rows, apps


@router.get("/revenue")
def publisher_revenue(store: str = STORE, country: str = CC, games_only: bool = False,
                      _: User = Depends(current_user), db: Session = Depends(get_db)):
    hour, rows, apps = _scope_apps(db, store, country, games_only)
    est = {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(list(apps))))}
    pubs: Dict[int, dict] = {}
    for a in apps.values():
        key = a.publisher_id or -a.id
        p = pubs.setdefault(key, {"publisher": _pub(a.publisher), "apps": 0, "apps_estimated": 0, "revenue": 0.0, "downloads": 0.0, "top": []})
        p["apps"] += 1
        e = est.get(a.id)
        if e and e.status in ("estimated", "below_floor"):
            p["apps_estimated"] += 1
            p["revenue"] += e.revenue_mid or 0
            p["downloads"] += e.downloads_mid or 0
            p["top"].append({"id": a.id, "name": a.name, "icon_url": a.icon_url, "revenue_display": e.revenue_display, "r": e.revenue_mid or 0})
    out = []
    for p in pubs.values():
        p["top"] = [{k: v for k, v in t.items() if k != "r"} for t in sorted(p["top"], key=lambda t: -t["r"])[:3]]
        p["rpd"] = p["revenue"] / p["downloads"] if p["downloads"] else None
        out.append(p)
    tot = sum(p["revenue"] for p in out)
    for p in out:
        p["share"] = p["revenue"] / tot if tot else None
    covered = sum(1 for a in apps if a in est and est[a].status in ("estimated", "below_floor"))
    return {"publishers": sorted(out, key=lambda p: -p["revenue"])[:100],
            "summary": {"publishers": len(out), "apps": len(apps), "apps_estimated": covered, "total_revenue": tot,
                        "coverage": covered / len(apps) if apps else 0},
            "meta": {"store": store, "country": country, "captured_at": hour.isoformat() if hour else None,
                     "scope": "Apps in today's collected charts (all charts and categories)",
                     "source": "AppGazers public 30-day bands (worldwide), summed per publisher", "provenance": "estimated"}}


@router.get("/growth")
def publisher_growth(store: str = STORE, country: str = CC, games_only: bool = False,
                     _: User = Depends(current_user), db: Session = Depends(get_db)):
    hour, rows, apps = _scope_apps(db, store, country, games_only)
    if not hour:
        return {"publishers": [], "meta": {"message": "No charts collected yet."}}
    hours = list(db.scalars(select(RankSnapshot.captured_hour).where(RankSnapshot.store == store, RankSnapshot.country == country)
                            .distinct().order_by(RankSnapshot.captured_hour.desc()).limit(80)))
    prev = next((h for h in hours if hour - h >= dt.timedelta(hours=12)), None)
    _, prev_rows = _chart_rows(db, store, country, hour=prev) if prev else (None, [])
    if games_only:
        prev_rows = [r for r in prev_rows if r[3].is_game]
    pos_now, pos_prev = {}, {}
    for rank, chart, cat, a in rows:
        pos_now[a.publisher_id or -a.id] = pos_now.get(a.publisher_id or -a.id, 0) + 1
    for rank, chart, cat, a in prev_rows:
        pos_prev[a.publisher_id or -a.id] = pos_prev.get(a.publisher_id or -a.id, 0) + 1
    by_pub: Dict[int, list] = {}
    pubs = {}
    for a in apps.values():
        k = a.publisher_id or -a.id
        by_pub.setdefault(k, []).append(a.id)
        pubs[k] = a.publisher
    since = dt.date.today() - dt.timedelta(days=30)
    col = AppSnapshot.max_installs if store == "google_play" else AppSnapshot.rating_count
    filt = [AppSnapshot.country == country] if store == "ios" else []
    snap = db.execute(select(AppSnapshot.app_id, AppSnapshot.captured_on, func.max(col))
                      .where(AppSnapshot.app_id.in_(list(apps)), AppSnapshot.captured_on >= since, col.isnot(None), *filt)
                      .group_by(AppSnapshot.app_id, AppSnapshot.captured_on)).all()
    series: Dict[int, list] = {}
    for a, d, v in snap:
        series.setdefault(a, []).append((d, v))
    gain: Dict[int, tuple] = {}
    for a, pts in series.items():
        pts.sort()
        if len(pts) >= 2 and pts[-1][1] >= pts[0][1]:
            gain[a] = (pts[-1][1] - pts[0][1], (pts[-1][0] - pts[0][0]).days or 1)
    today = dt.date.today()
    out = []
    for k, ids in by_pub.items():
        g = [gain[i] for i in ids if i in gain]
        per_day = sum(x / d for x, d in g) if g else None
        rel = list(db.scalars(select(App.release_date).where(App.publisher_id == k))) if k > 0 else []
        out.append({"publisher": _pub(pubs[k]), "apps_charting": len(ids), "per_day": per_day, "apps_measured": len(g),
                    "positions": pos_now.get(k, 0), "positions_prev": pos_prev.get(k) if prev else None,
                    "positions_change": (pos_now.get(k, 0) - pos_prev.get(k, 0)) if prev else None,
                    "launches_90d": sum(1 for r in rel if r and (today - r).days <= 90)})
    first = min((p[0][0] for p in series.values() if p), default=None)
    return {"publishers": sorted(out, key=lambda x: (-(x["per_day"] or 0), -x["positions"]))[:100],
            "summary": {"publishers": len(out), "measured": sum(1 for x in out if x["per_day"]),
                        "gaining_positions": sum(1 for x in out if (x["positions_change"] or 0) > 0),
                        "losing_positions": sum(1 for x in out if (x["positions_change"] or 0) < 0)},
            "meta": {"store": store, "country": country, "latest": hour.isoformat(), "previous": prev.isoformat() if prev else None,
                     "metric": "installs/day (public install counter, worldwide)" if store == "google_play" else f"ratings/day in {country.upper()}",
                     "since": first.isoformat() if first else None, "provenance": "observed",
                     "source": "Daily public counters + collected chart positions"}}


@router.get("/market-share")
def publisher_market_share(store: str = STORE, country: str = CC, chart: str = CHART, category_id: Optional[str] = None,
                           _: User = Depends(current_user), db: Session = Depends(get_db)):
    hour, rows = _chart_rows(db, store, country, chart, category_id)
    if not hour:
        return {"publishers": [], "summary": None, "meta": {"message": "No charts collected yet."}}
    est = {e.app_id: e for e in db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_({r[3].id for r in rows})))}
    pubs: Dict[int, dict] = {}
    seen_app = set()
    for rank, ch, cat, a in rows:
        k = a.publisher_id or -a.id
        p = pubs.setdefault(k, {"publisher": _pub(a.publisher), "positions": 0, "weighted": 0.0, "top10": 0, "apps": set(),
                                "revenue": 0.0, "downloads": 0.0, "best_rank": rank})
        p["positions"] += 1
        p["weighted"] += 1 / rank          # rank #1 counts 100× more than #100
        p["top10"] += 1 if rank <= 10 else 0
        p["best_rank"] = min(p["best_rank"], rank)
        p["apps"].add(a.id)
        if a.id not in seen_app:
            seen_app.add(a.id)
            e = est.get(a.id)
            if e and e.status in ("estimated", "below_floor"):
                p["revenue"] += e.revenue_mid or 0
                p["downloads"] += e.downloads_mid or 0
    tot = {k: sum(p[k] for p in pubs.values()) for k in ("positions", "weighted", "revenue", "downloads")}
    out = []
    for p in pubs.values():
        p["apps"] = len(p["apps"])
        for k in ("positions", "weighted", "revenue", "downloads"):
            p[f"{k}_share"] = p[k] / tot[k] if tot[k] else None
        out.append(p)
    out.sort(key=lambda p: -p["weighted"])
    shares = [p["weighted_share"] or 0 for p in out]
    return {"publishers": out[:100],
            "summary": {"publishers": len(out), "positions": tot["positions"], "top5_share": sum(shares[:5]),
                        "hhi": round(sum(s * s for s in shares) * 10000),
                        "estimated_apps": sum(1 for a in seen_app if a in est and est[a].status in ("estimated", "below_floor")),
                        "apps": len(seen_app)},
            "meta": {"store": store, "country": country, "chart": chart, "category_id": category_id, "captured_at": hour.isoformat(),
                     "provenance": "observed+estimated",
                     "source": "Collected chart positions (rank-weighted 1/rank) and AppGazers 30-day bands"}}


@router.get("/countries")
def publisher_countries(store: Optional[str] = Query(None, pattern="^(ios|google_play)$"), country: str = CC,
                        _: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Publisher.country, Publisher.country_source, func.count()).group_by(Publisher.country, Publisher.country_source)
    if store:
        q = q.where(Publisher.store == store)
    counts: Dict[str, dict] = {}
    unknown = 0
    for cc, src, n in db.execute(q):
        if not cc:
            unknown += n
            continue
        c = counts.setdefault(cc, {"country": cc, "publishers": 0, "sources": {}})
        c["publishers"] += n
        c["sources"][src] = c["sources"].get(src, 0) + n
    # Who owns the chart positions in the chosen chart country, by developer HQ country
    chart_share: Dict[str, dict] = {}
    stores = [store] if store else ["google_play", "ios"]
    total_pos = 0
    for st in stores:
        hour, rows = _chart_rows(db, st, country)
        for rank, ch, cat, a in rows:
            cc = (a.publisher.country if a.publisher else None) or "??"
            s = chart_share.setdefault(cc, {"country": cc, "positions": 0, "weighted": 0.0, "publishers": set(), "top_publishers": {}})
            s["positions"] += 1
            s["weighted"] += 1 / rank
            if a.publisher:
                s["publishers"].add(a.publisher.id)
                s["top_publishers"][a.publisher.name] = s["top_publishers"].get(a.publisher.name, 0) + 1
            total_pos += 1
    tot_w = sum(s["weighted"] for s in chart_share.values()) or 1
    shares = []
    for s in chart_share.values():
        shares.append({"country": s["country"], "positions": s["positions"], "share": s["positions"] / total_pos if total_pos else None,
                       "weighted_share": s["weighted"] / tot_w, "publishers": len(s["publishers"]),
                       "top_publishers": [n for n, _ in sorted(s["top_publishers"].items(), key=lambda x: -x[1])[:4]]})
    known_pos = sum(s["positions"] for s in shares if s["country"] != "??")
    total = sum(c["publishers"] for c in counts.values()) + unknown
    return {"countries": sorted(counts.values(), key=lambda c: -c["publishers"]),
            "chart_share": sorted(shares, key=lambda s: -s["weighted_share"]),
            "summary": {"publishers": total, "with_country": total - unknown, "unknown": unknown, "countries": len(counts),
                        "chart_positions": total_pos, "chart_positions_known": known_pos},
            "meta": {"store": store, "chart_country": country, "provenance": "observed",
                     "source": "Google Play developer legal address (EU DSA disclosure), Google Ads verified-advertiser country, or a same-name Google Play developer"}}


# ------------------------------------------------------------------ advertising activity (Google Ads Transparency)
ATC = "https://adstransparency.google.com/anji/_/rpc/SearchService/"
GEO = {"us": 2840, "pk": 2586, "gb": 2826, "in": 2356, "de": 2276, "br": 2076, "sa": 2682, "ae": 2784}
FORMATS = {1: "text", 2: "image", 3: "video"}
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_last_call = [0.0]


class RateLimited(RuntimeError):
    """Google answered with its 'unusual traffic' page: stop and retry later (never try to get around it)."""


_paused_until = [0.0]


def _atc(method: str, req: str) -> dict:
    if time.time() < _paused_until[0]:
        raise RateLimited("Google Ads Transparency paused requests from this network; retry later")
    wait = 1.5 - (time.time() - _last_call[0])
    if wait > 0:
        time.sleep(wait)
    _last_call[0] = time.time()
    r = httpx.post(ATC + method + "?authuser=", data={"f.req": req}, headers={"User-Agent": UA}, timeout=20)
    if r.status_code in (302, 429) or "/sorry/" in r.headers.get("location", ""):
        _paused_until[0] = time.time() + 30 * 60   # back off for 30 minutes
        raise RateLimited("Google Ads Transparency paused requests from this network; retry later")
    r.raise_for_status()
    return r.json()


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(inc|llc|ltd|limited|pte|plc|gmbh|oy|ab|co|corp|corporation|company|sa|srl|s\.?a\.?|games?|studios?|entertainment|technologies|technology|private|pvt|global|international)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def match_advertiser(names: List[str], country: Optional[str] = None, search=None) -> tuple:
    """Search ATC by every name and pick a verified advertiser only when the match is unambiguous.

    Rules: the advertiser's normalized name must equal (or prefix-match) one of the names; if the publisher's
    country is known, an advertiser from that country wins; several same-name advertisers from different
    countries with none matching the publisher's country is ambiguous → no match (better empty than wrong)."""
    import json as _json
    search = search or (lambda q: _atc("SearchSuggestions", _json.dumps({"1": q[:80], "2": 10, "3": 10})))
    cands, seen = [], set()
    for q in [n for n in dict.fromkeys(names) if n]:
        d = search(q)
        for item in d.get("1", []):
            a = item.get("1")
            if not a or a.get("2") in seen:
                continue
            seen.add(a.get("2"))
            lo = int(((a.get("4") or {}).get("2") or {}).get("1") or 0)
            hi = int(((a.get("4") or {}).get("2") or {}).get("2") or lo)
            cands.append({"name": a.get("1", ""), "id": a.get("2", ""), "country": a.get("3", ""), "ads_low": lo, "ads_high": hi, "query": q})
    targets = {_norm(n) for n in names if n and _norm(n)}
    exact = [c for c in cands if _norm(c["name"]) in targets]
    prefix = [c for c in cands if c not in exact and any(_norm(c["name"]).startswith(t + " ") or t.startswith(_norm(c["name"]) + " ")
                                                         for t in targets if _norm(c["name"]))]
    for pool in (exact, prefix):
        if not pool:
            continue
        if country:
            same = [c for c in pool if c["country"] == country]
            if same:
                return max(same, key=lambda c: c["ads_high"]), cands[:6]
        if len({c["country"] for c in pool}) == 1:
            return max(pool, key=lambda c: c["ads_high"]), cands[:6]
        return None, cands[:6]          # same name in several countries, none matching: ambiguous
    return None, cands[:6]


def scan_publisher_ads(db: Session, p: Publisher, regions=("us", "pk")) -> PublisherAdActivity:
    import json as _json
    row = db.get(PublisherAdActivity, p.id) or PublisherAdActivity(publisher_id=p.id)
    names = [p.seller_name, p.name] if p.seller_name and p.seller_name.lower() != p.name.lower() else [p.name]
    try:
        best, cands = match_advertiser(names, p.country)
        row.candidates = [{k: c[k] for k in ("name", "id", "country", "ads_low", "ads_high")} for c in cands]
        row.query = " / ".join(n for n in names if n)[:300]
        if not best:
            row.status = "ambiguous" if any(_norm(c["name"]) in {_norm(n) for n in names if n} for c in cands) else "no_match"
            row.advertiser_name, row.advertiser_id, row.ads_low, row.ads_high = "", "", None, None
            row.regions, row.formats, row.sample, row.last_shown = {}, {}, [], None
        else:
            row.status, row.advertiser_name, row.advertiser_id = "matched", best["name"][:300], best["id"]
            row.advertiser_country, row.ads_low, row.ads_high = best["country"][:2], best["ads_low"], best["ads_high"]
            by_region, formats, sample, last = {}, {}, [], None
            for cc in regions_list(regions):
                d = _atc("SearchCreatives", _json.dumps({"2": 40, "3": {"8": [GEO[cc]], "12": {"1": "", "2": True}, "13": {"1": [best["id"]]}},
                                                         "7": {"1": 1, "2": 30, "3": GEO[cc]}}))
                by_region[cc] = [int(d.get("4") or 0), int(d.get("5") or d.get("4") or 0)]
                for c in d.get("1", []):
                    f = FORMATS.get(c.get("4"), "other")
                    formats[f] = formats.get(f, 0) + 1
                    ls = dt.datetime.utcfromtimestamp(int((c.get("7") or {}).get("1") or 0)).date() if c.get("7") else None
                    fs = dt.datetime.utcfromtimestamp(int((c.get("6") or {}).get("1") or 0)).date() if c.get("6") else None
                    if ls and (not last or ls > last):
                        last = ls
                    if len(sample) < 12:
                        sample.append({"id": c.get("2"), "region": cc, "format": f, "first": fs.isoformat() if fs else None,
                                       "last": ls.isoformat() if ls else None,
                                       "url": f"https://adstransparency.google.com/advertiser/{best['id']}/creative/{c.get('2')}",
                                       # Google's own preview script (video/image/app/CTA) and how many days the ad has been shown
                                       "preview": (((c.get("3") or {}).get("1") or {}).get("4") or "")[:2000],
                                       "image": _direct_image(c),
                                       "days": int(c.get("13") or 0) or None})
            row.regions, row.formats, row.sample, row.last_shown = by_region, formats, sample, last
            # Google verifies advertisers' identity and country: a usable HQ country when the stores don't publish one.
            if best["country"] and not p.country and re.fullmatch(r"[A-Z]{2}", best["country"]):
                p.country, p.country_source = best["country"], "google_ads_verified_advertiser"
    except RateLimited as exc:
        if row.status not in ("matched", "no_match", "ambiguous"):  # keep an earlier result; only mark never-scanned ones
            row.status, row.candidates = "rate_limited", [{"error": str(exc)}]
            row.fetched_at = utcnow()
            db.merge(row)
            db.commit()
        raise
    except Exception as exc:
        row.status = "error"
        row.candidates = [{"error": str(exc)[:200]}]
    row.fetched_at = utcnow()
    db.merge(row)
    db.commit()
    return db.get(PublisherAdActivity, p.id)


def _direct_image(c: dict) -> str:
    """Some creatives (archived text/image ads) carry a ready screenshot: <img src="https://tpc.googlesyndication.com/...">."""
    html = ((c.get("3") or {}).get("3") or {}).get("2") or ""
    m = re.search(r'src="(https://tpc\.googlesyndication\.com/[^"]+)"', html)
    return m.group(1)[:2000] if m else ""


def regions_list(regions):
    return [r for r in regions if r in GEO]


def _ad_dict(r: Optional[PublisherAdActivity]) -> Optional[dict]:
    if not r:
        return None
    return {"status": r.status, "query": r.query, "advertiser_name": r.advertiser_name, "advertiser_id": r.advertiser_id,
            "advertiser_country": r.advertiser_country, "ads_low": r.ads_low, "ads_high": r.ads_high, "regions": r.regions,
            "formats": r.formats, "last_shown": r.last_shown.isoformat() if r.last_shown else None, "sample": r.sample,
            "candidates": r.candidates, "fetched_at": r.fetched_at.isoformat(),
            "url": f"https://adstransparency.google.com/advertiser/{r.advertiser_id}" if r.advertiser_id else ""}


@router.get("/{pub_id}/ads")
def publisher_ads(pub_id: int, refresh: bool = False, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Publisher, pub_id)
    if not p:
        raise HTTPException(404, "Publisher not found")
    row = db.get(PublisherAdActivity, p.id)
    stale = not row or row.fetched_at < utcnow() - dt.timedelta(days=7) or row.status in ("error", "rate_limited")
    if refresh or stale:
        try:
            row = scan_publisher_ads(db, p)
        except RateLimited:
            row = db.get(PublisherAdActivity, p.id)
    return {**_ad_dict(row), "publisher": _pub(p), "source": "Google Ads Transparency Center (public)", "provenance": "observed"}


@router.post("/ads/scan")
def ads_scan(store: str = STORE, country: str = CC, limit: int = Query(40, ge=1, le=100),
             _: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Scan the top publishers of a store/country's charts (by chart positions), skipping scans newer than 7 days."""
    hour, rows = _chart_rows(db, store, country)
    pos: Dict[int, int] = {}
    for rank, ch, cat, a in rows:
        if a.publisher_id:
            pos[a.publisher_id] = pos.get(a.publisher_id, 0) + 1
    fresh = utcnow() - dt.timedelta(days=7)
    done = 0
    for pid, _n in sorted(pos.items(), key=lambda x: -x[1])[:limit]:
        r = db.get(PublisherAdActivity, pid)
        if r and r.fetched_at >= fresh and r.status in ("matched", "no_match", "ambiguous"):
            continue
        try:
            scan_publisher_ads(db, db.get(Publisher, pid))
        except RateLimited:
            return {"scanned": done, "publishers": min(limit, len(pos)), "stopped": "rate_limited",
                    "message": "Google paused requests from this network. Scanned publishers are saved; the rest are retried later."}
        done += 1
    return {"scanned": done, "publishers": min(limit, len(pos))}


@router.get("/ads")
def ads_overview(store: str = STORE, country: str = CC, _: User = Depends(current_user), db: Session = Depends(get_db)):
    hour, rows = _chart_rows(db, store, country)
    pos: Dict[int, int] = {}
    pubs = {}
    for rank, ch, cat, a in rows:
        if a.publisher_id:
            pos[a.publisher_id] = pos.get(a.publisher_id, 0) + 1
            pubs[a.publisher_id] = a.publisher
    scans = {r.publisher_id: r for r in db.scalars(select(PublisherAdActivity).where(PublisherAdActivity.publisher_id.in_(list(pos))))}
    out = [{"publisher": _pub(pubs[pid]), "positions": n, "ads": _ad_dict(scans.get(pid))}
           for pid, n in sorted(pos.items(), key=lambda x: -x[1])]
    matched = [x for x in out if x["ads"] and x["ads"]["status"] == "matched"]
    region = country if country in GEO else "us"
    active = [x for x in matched if (x["ads"]["regions"].get(region) or [0])[0] > 0]
    fm: Dict[str, int] = {}
    for x in matched:
        for f, n in (x["ads"]["formats"] or {}).items():
            fm[f] = fm.get(f, 0) + n
    return {"publishers": out[:100],
            "summary": {"publishers": len(out), "scanned": sum(1 for x in out if x["ads"]), "matched": len(matched),
                        "advertising_in_region": len(active), "region": region, "formats": fm},
            "meta": {"store": store, "country": country, "captured_at": hour.isoformat() if hour else None,
                     "source": "Google Ads Transparency Center (public): Google Search, YouTube, Display, Play ads",
                     "provenance": "observed"}}
