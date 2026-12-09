"""Executive dashboard + market analysis built only from observed data."""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app import estimates, tracking
from app.db import get_db
from app.models import App, AppSnapshot, Notification, PlayListing, RankSnapshot, TrackedApp, User
from app.routers.my_apps import download_summary
from app.security import current_user
from app.serializers import app_row

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard")
def executive(user: User = Depends(current_user), db: Session = Depends(get_db)):
    tracked = list(db.scalars(select(TrackedApp).where(TrackedApp.org_id == user.org_id)))
    ids = [t.app_id for t in tracked]
    kinds = {t.app_id: t.kind for t in tracked}
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_(ids)))}
    since = dt.date.today() - dt.timedelta(days=40)
    snaps = defaultdict(list)
    for s in db.scalars(select(AppSnapshot).where(AppSnapshot.app_id.in_(ids), AppSnapshot.captured_on >= since)):
        snaps[s.app_id].append(s)
    moves = tracking.rank_moves(db, ids)
    est = estimates.load(db, ids)
    actual = download_summary(db, user.org_id, ids)
    inst = tracking.install_metrics_for(db, ids)
    from app import appgazers, revenue_model as rm
    cal = rm.calibration(db, user.org_id)
    ag_map = appgazers.load_map(db, ids)
    rows, change_feed = [], []
    for app_id, a in apps.items():
        g = tracking.growth(snaps[app_id])
        gm = g.get(a.metadata_country or "us") or next(iter(g.values()), {})
        best = sorted(moves.get(app_id, []), key=lambda m: m["rank"])[:1]
        ag_row = ag_map.get(app_id)
        rows.append({**app_row(a, est=est.get(app_id), ag=ag_row), "tracked_kind": kinds[app_id],
                     "observed": {"ratings_delta_7d": gm.get("ratings_delta_7d"),
                                  "ratings_delta_30d": gm.get("ratings_delta_30d"),
                                  "history_days": gm.get("days_of_history", 0),
                                  "install_bracket": a.play_listing.installs if getattr(a, "play_listing", None) else None,
                                  "best_rank": best[0] if best else None},
                     "actual_downloads_30d": actual.get(app_id, []), "play_install_counter": inst.get(app_id),
                     "appgazers_estimate": appgazers.to_dict(ag_row),
                     "revenue_estimate": rm.estimate_for(db, user.org_id, a, cal, inst.get(app_id)) if kinds[app_id] == "competitor" else None})
        for c in tracking.changes(snaps[app_id])[:5]:
            change_feed.append({**c, "app_id": app_id, "app": a.name, "tracked_kind": kinds[app_id]})
    change_feed.sort(key=lambda c: c["date"], reverse=True)
    unread = db.scalar(select(func.count()).where(Notification.org_id == user.org_id, Notification.read_at.is_(None)))
    return {"apps": rows, "changes": change_feed[:30], "revenue_model": {"status": cal["status"], "currency": cal["currency"],
            "calibration_apps": len(cal["apps"]), "message": cal["message"]},
            "summary": {"own": sum(1 for k in kinds.values() if k == "own"),
                        "competitors": sum(1 for k in kinds.values() if k == "competitor"),
                        "charting": sum(1 for i in ids if moves.get(i)), "unread_alerts": unread or 0},
            "meta": {"note": "Observed public data and your imported actuals only. Growth needs at least 4 (7d) / 15 (30d) days of daily snapshots."}}


@router.get("/market/overview")
def market(store: str = Query("google_play", pattern="^(google_play|ios)$"), country: str = Query("pk", pattern="^[a-z]{2}$"),
           category_id: Optional[str] = None, chart: str = Query("free", pattern="^(free|paid|grossing)$"),
           _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Chart-share analysis: what genres/publishers occupy the observed top charts. Not downloads or revenue."""
    cat = category_id or ("GAME" if store == "google_play" else "6014")
    hour = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.category_id == cat,
        RankSnapshot.chart == chart))
    if not hour:
        return {"data": None, "meta": {"message": "No chart collected for this selection yet. Use Fetch data."}}
    rows = db.execute(select(RankSnapshot.rank, App).join(App, App.id == RankSnapshot.app_id)
                      .options(joinedload(App.publisher))
                      .where(RankSnapshot.store == store, RankSnapshot.country == country,
                             RankSnapshot.category_id == cat, RankSnapshot.chart == chart,
                             RankSnapshot.captured_hour == hour).order_by(RankSnapshot.rank)).all()
    n = len(rows)
    genres = Counter(a.primary_genre or "Unknown" for _, a in rows)
    pubs = Counter((a.publisher.name if a.publisher else "Unknown") for _, a in rows)
    top10_pubs = Counter((a.publisher.name if a.publisher else "Unknown") for r, a in rows if r <= 10)
    year = dt.date.today().year
    fresh = [a for _, a in rows if a.release_date and (dt.date.today() - a.release_date).days <= 365]
    installs = [a.play_listing.min_installs for _, a in rows if getattr(a, "play_listing", None) and a.play_listing.min_installs]
    installs.sort()
    median_bracket = installs[len(installs) // 2] if installs else None
    return {"data": {
        "chart_size": n, "captured_at": hour.isoformat(),
        "genre_share": [{"name": g, "apps": c, "share": round(c / n, 3)} for g, c in genres.most_common()],
        "publisher_share": [{"name": p, "apps": c, "share": round(c / n, 3)} for p, c in pubs.most_common(15)],
        "top10_publishers": top10_pubs.most_common(10),
        "concentration_top5_publishers": round(sum(c for _, c in pubs.most_common(5)) / n, 3),
        "released_last_12_months": len(fresh),
        "new_entrants": [app_row(a) for a in sorted(fresh, key=lambda x: x.release_date, reverse=True)[:10]],
        "median_install_bracket": median_bracket,
    }, "meta": {"provenance": "observed", "basis": f"Top {n} {chart} {store} chart, {country.upper()}",
                "note": "Shares are counts of chart positions, not download or revenue share."}}


@router.get("/market/breakouts")
def breakouts(store: str = Query("google_play", pattern="^(google_play|ios)$"), country: str = Query("pk", pattern="^[a-z]{2}$"),
              days: int = Query(7, ge=1, le=90), _: User = Depends(current_user), db: Session = Depends(get_db)):
    """Apps that entered or climbed the observed charts within the window, across all collected categories."""
    latest = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(RankSnapshot.store == store,
                                                                           RankSnapshot.country == country))
    if not latest:
        return {"data": [], "meta": {"message": "No charts collected yet."}}
    start_bound = latest - dt.timedelta(days=days)
    first = db.scalar(select(func.min(RankSnapshot.captured_hour)).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.captured_hour >= start_bound))
    # Daily collections run at slightly different hours (e.g. 10:00 then 05:00 next day): 12h separates two runs.
    if first is None or (latest - first) < dt.timedelta(hours=12):
        return {"data": [], "meta": {"message": "Needs at least two daily chart snapshots inside the window; history builds daily.",
                                     "latest": latest.isoformat()}}

    def ranks(h):
        out = {}
        for app_id, cat, chart, rank in db.execute(select(RankSnapshot.app_id, RankSnapshot.category_id, RankSnapshot.chart,
                                                          RankSnapshot.rank).where(RankSnapshot.store == store,
                                                          RankSnapshot.country == country, RankSnapshot.captured_hour == h)):
            key = (cat, chart)
            out.setdefault(app_id, {})[key] = rank
        return out
    old_h = db.scalar(select(func.max(RankSnapshot.captured_hour)).where(
        RankSnapshot.store == store, RankSnapshot.country == country, RankSnapshot.captured_hour <= latest - dt.timedelta(hours=12),
        RankSnapshot.captured_hour >= start_bound))
    new, old = ranks(latest), ranks(old_h)
    results = []
    for app_id, charts in new.items():
        for key, r in charts.items():
            prev = old.get(app_id, {}).get(key)
            if prev is None or prev - r >= 10:
                results.append((app_id, key, r, prev))
    best = {}
    for app_id, key, r, prev in results:
        gain = (prev - r) if prev else 1000 - r
        if app_id not in best or gain > best[app_id][0]:
            best[app_id] = (gain, key, r, prev)
    apps = {a.id: a for a in db.scalars(select(App).options(joinedload(App.publisher)).where(App.id.in_(list(best))))}
    data = [{**app_row(apps[i]), "category_id": k[0], "chart": k[1], "rank": r, "previous_rank": p,
             "entered": p is None} for i, (g, k, r, p) in sorted(best.items(), key=lambda x: -x[1][0])][:50]
    return {"data": data, "meta": {"from": old_h.isoformat() if old_h else None, "to": latest.isoformat(),
                                   "rule": "New chart entry, or climbed 10+ places", "provenance": "observed"}}
