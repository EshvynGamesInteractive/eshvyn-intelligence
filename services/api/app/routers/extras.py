"""Publisher comparison/competitors/launches, localization gaps, PK emerging studios, Steam lists, model monitoring.
All observed public data (or model metadata); nothing is estimated here."""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import (App, Estimate, ModelVersion, Publisher, RankSnapshot, SteamGame, TrackedApp, User)
from app.security import current_user, require_role
from app.serializers import app_row

router = APIRouter(prefix="/api", tags=["insights"])


def _pub_summary(db: Session, p: Publisher) -> dict:
    apps = list(db.scalars(select(App).where(App.publisher_id == p.id)))
    ids = [a.id for a in apps]
    charting = set(db.scalars(select(RankSnapshot.app_id).where(RankSnapshot.app_id.in_(ids)).distinct())) if ids else set()
    rated = [a.rating for a in apps if a.rating]
    launches = Counter(a.release_date.year for a in apps if a.release_date)
    installs = [a.play_listing.min_installs for a in apps if getattr(a, "play_listing", None) and a.play_listing.min_installs]
    return {"id": p.id, "name": p.name, "store": p.store, "apps": len(apps), "games": sum(1 for a in apps if a.is_game),
            "total_ratings": sum(a.rating_count or 0 for a in apps),
            "avg_rating": round(sum(rated) / len(rated), 2) if rated else None,
            "charting_apps": len(charting),
            "sum_install_lower_bounds": sum(installs) if installs else None,
            "categories": Counter(a.primary_genre or "Unknown" for a in apps).most_common(6),
            "launches_by_year": sorted(launches.items()),
            "latest_release": max((a.release_date for a in apps if a.release_date), default=None)}


@router.get("/publishers-compare")
def compare_publishers(ids: List[int] = Query(...), _: User = Depends(current_user), db: Session = Depends(get_db)):
    if not 2 <= len(ids) <= 6:
        raise HTTPException(422, "Compare 2 to 6 publishers.")
    pubs = [db.get(Publisher, i) for i in ids]
    if any(p is None for p in pubs):
        raise HTTPException(404, "Publisher not found")
    return {"data": [_pub_summary(db, p) for p in pubs],
            "meta": {"note": "Counts cover apps collected by Eshvyn (charts, searches, portfolio refreshes). "
                             "Lifetime installs are the exact public Google Play counters (App Store publishes none)."}}


@router.get("/publishers/{pub_id}/competitors")
def publisher_competitors(pub_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Publisher, pub_id)
    if not p:
        raise HTTPException(404, "Publisher not found")
    mine = Counter(a.primary_genre_id for a in db.scalars(select(App).where(App.publisher_id == p.id)) if a.primary_genre_id)
    if not mine:
        return {"data": [], "meta": {"message": "Publisher has no categorized apps yet. Refresh the portfolio first."}}
    rows = db.execute(select(App.publisher_id, App.primary_genre_id, func.count()).where(
        App.store == p.store, App.primary_genre_id.in_(list(mine)), App.publisher_id.isnot(None), App.publisher_id != p.id)
        .group_by(App.publisher_id, App.primary_genre_id)).all()
    overlap = defaultdict(lambda: {"score": 0, "shared": {}})
    for pid, gid, n in rows:
        overlap[pid]["score"] += min(n, mine[gid])
        overlap[pid]["shared"][gid] = n
    top = sorted(overlap.items(), key=lambda x: -x[1]["score"])[:12]
    names = {x.id: x.name for x in db.scalars(select(Publisher).where(Publisher.id.in_([t[0] for t in top])))}
    return {"data": [{"id": pid, "name": names.get(pid), "overlap_score": v["score"], "shared_categories": v["shared"]} for pid, v in top],
            "meta": {"basis": "Publishers with the most apps in the same store categories (collected apps only)"}}


@router.get("/publishers/{pub_id}/launches")
def publisher_launches(pub_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Publisher, pub_id)
    if not p:
        raise HTTPException(404, "Publisher not found")
    apps = [a for a in db.scalars(select(App).where(App.publisher_id == p.id)) if a.release_date]
    by_month = Counter(a.release_date.strftime("%Y-%m") for a in apps)
    dates = sorted(a.release_date for a in apps)
    gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
    return {"by_month": sorted(by_month.items()), "launches": len(apps),
            "median_days_between_launches": sorted(gaps)[len(gaps) // 2] if gaps else None,
            "last_launch": dates[-1].isoformat() if dates else None,
            "genres_launched": Counter(a.primary_genre for a in apps).most_common()}


@router.get("/competitor-launches")
def competitor_launches(days: int = Query(365, ge=30, le=3650), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Launch pattern of the studios behind my tracked competitors."""
    pub_ids = {a.publisher_id for a in db.scalars(select(App).join(TrackedApp, TrackedApp.app_id == App.id).where(
        TrackedApp.org_id == user.org_id, TrackedApp.kind == "competitor")) if a.publisher_id}
    since = dt.date.today() - dt.timedelta(days=days)
    apps = list(db.scalars(select(App).options(joinedload(App.publisher)).where(
        App.publisher_id.in_(list(pub_ids)), App.release_date >= since).order_by(App.release_date.desc())))
    return {"data": [app_row(a) for a in apps],
            "per_studio": Counter(a.publisher.name for a in apps if a.publisher).most_common(),
            "meta": {"studios": len(pub_ids), "window_days": days,
                     "note": "Releases observed among collected apps of tracked competitors' studios. Use publisher 'Fetch full portfolio' for completeness."}}


@router.get("/pakistan/emerging-studios")
def emerging_studios(months: int = Query(24, ge=6, le=60), _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Studios with a game charting in Pakistan whose first collected release is recent and whose portfolio is small."""
    since = dt.date.today() - dt.timedelta(days=months * 30)
    charting = set(db.scalars(select(RankSnapshot.app_id).where(RankSnapshot.country == "pk").distinct()))
    games = [a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_(list(charting)), App.is_game.is_(True)))
             if a.publisher_id]
    by_pub = defaultdict(list)
    for a in games:
        by_pub[a.publisher_id].append(a)
    out = []
    for pid, charting_games in by_pub.items():
        portfolio = list(db.scalars(select(App).where(App.publisher_id == pid)))
        first = min((x.release_date for x in portfolio if x.release_date), default=None)
        if not first or first < since or len(portfolio) > 15:
            continue
        best = db.scalar(select(func.min(RankSnapshot.rank)).where(RankSnapshot.app_id.in_([g.id for g in charting_games]),
                                                                   RankSnapshot.country == "pk"))
        out.append({"publisher_id": pid, "name": charting_games[0].publisher.name, "first_release": first.isoformat(),
                    "portfolio_size": len(portfolio), "best_pk_rank": best,
                    "charting_games": [{"id": g.id, "name": g.name, "genre": g.primary_genre} for g in charting_games[:5]]})
    out.sort(key=lambda r: (r["best_pk_rank"] or 999))
    return {"data": out[:50], "meta": {"rule": f"Charting in PK, first collected release within {months} months, ≤15 apps",
                                       "caveat": "Studios visible in Pakistan's charts, not necessarily based in Pakistan (developer country is not public)."}}


@router.get("/localization/{app_id}")
def localization(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    if a.store != "ios":
        return {"data": None, "meta": {"message": "Google Play public listings don't expose supported languages; App Store apps only."}}
    comps = list(db.scalars(select(App).join(TrackedApp, TrackedApp.app_id == App.id).where(
        TrackedApp.org_id == user.org_id, TrackedApp.kind == "competitor", App.store == "ios")))
    if not comps:  # fall back to same-category leaders
        comps = list(db.scalars(select(App).where(App.store == "ios", App.primary_genre_id == a.primary_genre_id, App.id != a.id)
                                .order_by(App.rating_count.is_(None), App.rating_count.desc()).limit(20)))
    mine = set(a.languages or [])
    counts = Counter(l for c in comps for l in set(c.languages or []))
    missing = [{"language": l, "competitors_supporting": n, "share": round(n / len(comps), 2)}
               for l, n in counts.most_common() if l not in mine]
    return {"data": {"app_languages": sorted(mine), "missing_languages": missing[:25], "compared_apps": len(comps)},
            "meta": {"basis": "tracked competitors" if user and comps and db.get(TrackedApp, (user.org_id, comps[0].id)) else "top same-category apps",
                     "provenance": "observed", "source": "Apple Lookup languageCodesISO2A"}}


@router.get("/steam/lists")
def steam_lists(user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    """Steam front-page lists (observed): coming soon, new releases, top sellers."""
    from collectors.base import ProviderError
    from collectors.steam import SteamProvider
    p = SteamProvider(per_second=1.0)
    try:
        data = p.get_json("https://store.steampowered.com/api/featuredcategories", {"cc": "us", "l": "english"}) or {}
    except ProviderError as exc:
        raise HTTPException(502, "Steam request failed: " + str(exc))
    out = {}
    for key in ("coming_soon", "new_releases", "top_sellers", "specials"):
        items = (data.get(key) or {}).get("items") or []
        rows = []
        for it in items[:20]:
            appid = it.get("id")
            if not appid:
                continue
            g = db.scalar(select(SteamGame).where(SteamGame.appid == appid))
            if not g:
                g = SteamGame(appid=appid, name=it.get("name", str(appid)), header_image=it.get("header_image", ""))
                db.add(g)
                db.flush()
            # Unreleased games report final_price 0 before pricing is announced: that is not "free".
            if it.get("final_price") is not None and not (key == "coming_soon" and not it.get("final_price")):
                g.price_final = it["final_price"] / 100.0
            elif key == "coming_soon":
                g.price_final = None
            g.discount_pct = it.get("discount_percent", g.discount_pct)
            g.currency = it.get("currency") or g.currency
            rows.append({"id": g.id, "appid": appid, "name": g.name, "header_image": g.header_image or it.get("header_image", ""),
                         "price": g.price_final, "currency": g.currency, "discount_pct": g.discount_pct})
        out[key] = rows
    db.commit()
    return {"data": out, "meta": {"source": "steam_public featuredcategories", "fetched_at": dt.datetime.utcnow().isoformat(),
                                  "note": "Steam's own front-page lists for the US store. Ordering is Steam's."}}


@router.get("/admin/models")
def model_monitoring(_: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    rows = []
    for mv in db.scalars(select(ModelVersion).order_by(ModelVersion.id)):
        stats = db.execute(select(func.count(), func.max(Estimate.computed_at), func.avg(Estimate.confidence))
                           .where(Estimate.model_version_id == mv.id)).one()
        statuses = dict(db.execute(select(Estimate.validation_status, func.count()).where(Estimate.model_version_id == mv.id)
                                   .group_by(Estimate.validation_status)).all())
        by_country = dict(db.execute(select(Estimate.country, func.count()).where(Estimate.model_version_id == mv.id)
                                     .group_by(Estimate.country)).all())
        rows.append({"model": mv.model, "version": mv.version, "status": mv.status, "trained_at": mv.trained_at,
                     "estimates": stats[0], "last_computed": stats[1], "avg_confidence": round(stats[2] or 0, 3),
                     "validation": statuses, "by_country": by_country, "metrics": mv.metrics})
    return {"data": rows, "meta": {"note": "No backtest metrics until ground truth (App Store Connect or imported actuals for iOS apps) exists."}}


# ------------------------------------------------------------------ revenue model (org-private calibration)
@router.get("/revenue-model")
def revenue_model(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app import revenue_model as rm
    cal = rm.calibration(db, user.org_id)
    for a in cal["apps"]:
        a["rpi"] = round(a["rpi"], 4)
    return {**cal, "method": rm.__doc__}


@router.get("/apps/{app_id}/revenue-estimate")
def app_revenue_estimate(app_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app import appgazers, revenue_model as rm
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    res = rm.estimate_for(db, user.org_id, a)
    ag_row = appgazers.get_or_fetch(db, a) if a.store in ("ios", "google_play") else None
    res["appgazers"] = appgazers.to_dict(ag_row)
    return res


# ------------------------------------------------------------------ licensed estimates (Appfigures)
@router.get("/apps/{app_id}/licensed-estimates")
def licensed_estimates(app_id: int, refresh: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from app import licensed
    a = db.get(App, app_id)
    if not a:
        raise HTTPException(404, "App not found")
    if not licensed.configured():
        return {"available": False, "configured": False,
                "reason": "Appfigures isn't connected. Add ESHVYN_APPFIGURES_TOKEN=<your Personal Access Token> to the .env file and restart the API."}
    if a.store not in ("google_play", "ios"):
        return {"available": False, "configured": True, "reason": "Store not supported by Appfigures"}
    if refresh and user.role == "viewer":
        raise HTTPException(403, "Viewers can't trigger paid API requests")
    status = licensed.refresh(db, a, force=refresh) if (refresh or licensed.last_fetch(db, a.id) is None) else {"fetched": False, "error": None}
    s = licensed.summary(db, a.id)
    return {**s, "configured": True, "error": status.get("error"), "usage": status.get("usage")}
