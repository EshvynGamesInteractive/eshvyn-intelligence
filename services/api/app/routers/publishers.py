from __future__ import annotations

from collections import Counter
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.ingest import collect_publisher_portfolio
from app.models import App, Publisher, RankSnapshot, User
from app.security import current_user, require_role
from app import estimates as est_mod
from app.serializers import app_row

router = APIRouter(prefix="/api/publishers", tags=["publishers"])


@router.get("")
def list_publishers(q: Optional[str] = None, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200),
                    sort: str = Query("apps", pattern="^(apps|ratings|name)$"),
                    _: User = Depends(current_user), db: Session = Depends(get_db)):
    n_apps = func.count(App.id).label("apps")
    ratings = func.coalesce(func.sum(App.rating_count), 0).label("ratings")
    stmt = select(Publisher, n_apps, ratings).join(App, App.publisher_id == Publisher.id, isouter=True).group_by(Publisher.id)
    if q:
        stmt = stmt.where(func.lower(Publisher.name).like(f"%{q.lower()}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = {"apps": n_apps.desc(), "ratings": ratings.desc(), "name": Publisher.name.asc()}[sort]
    rows = db.execute(stmt.order_by(order, Publisher.id).offset((page - 1) * page_size).limit(page_size)).all()
    return {"data": [{"id": p.id, "name": p.name, "external_id": p.external_id, "store": p.store, "country": p.country, "country_source": p.country_source,
                      "apps": a, "total_ratings": int(r or 0)} for p, a, r in rows],
            "meta": {"total": total, "page": page, "page_size": page_size}}


@router.get("/{pub_id}")
def publisher_profile(pub_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.get(Publisher, pub_id)
    if not p:
        raise HTTPException(404, "Publisher not found")
    apps = list(db.scalars(select(App).where(App.publisher_id == p.id)
                           .order_by(App.rating_count.is_(None), App.rating_count.desc(), App.id)))
    charting = dict(db.execute(select(RankSnapshot.app_id, func.min(RankSnapshot.rank))
                               .where(RankSnapshot.app_id.in_([a.id for a in apps])).group_by(RankSnapshot.app_id)).all()) if apps else {}
    genres = Counter(a.primary_genre or "Unknown" for a in apps)
    launches = sorted([{"id": a.id, "name": a.name, "release_date": a.release_date.isoformat()}
                       for a in apps if a.release_date], key=lambda x: x["release_date"])
    rows = []
    est = est_mod.load(db, [a.id for a in apps], "us")
    total_dl = sum(e["downloads_lifetime"]["value"] for e in est.values() if "downloads_lifetime" in e)
    for a in apps:
        r = app_row(a, est=est.get(a.id))
        r["best_rank_ever"] = charting.get(a.id)
        rows.append(r)
    return {
        "id": p.id, "name": p.name, "external_id": p.external_id, "store": p.store, "store_url": p.store_url,
        "seller_name": p.seller_name, "website": p.website, "country": p.country, "country_source": p.country_source,
        "summary": {"apps": len(apps), "games": sum(1 for a in apps if a.is_game),
                    "total_ratings": sum(a.rating_count or 0 for a in apps),
                    "avg_rating": round(sum(a.rating for a in apps if a.rating) / max(1, sum(1 for a in apps if a.rating)), 2)
                    if any(a.rating for a in apps) else None,
                    "charting_apps": len(charting),
                    "play_installs": {"value": sum(a.play_listing.min_installs or 0 for a in apps if a.play_listing) if any(a.play_listing for a in apps) else None,
                                      "provenance": "observed" if any(a.play_listing for a in apps) else "unavailable",
                                      "scope": "worldwide", "kind": "lower_bound",
                                      "covered_apps": sum(1 for a in apps if a.play_listing and a.play_listing.min_installs is not None)},
                    "downloads_lifetime": ({"value": total_dl, "provenance": "estimated", "country": "us",
                                            "note": "Sum of per-app US estimates (uncalibrated v0)"}
                                           if total_dl else {"value": None, "provenance": "unavailable",
                                                             "reason": "No rating data yet"})},
        "genres": genres.most_common(), "launch_history": launches, "apps": rows,
    }


@router.post("/{pub_id}/refresh")
def refresh_portfolio(pub_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    p = db.get(Publisher, pub_id)
    if not p:
        raise HTTPException(404, "Publisher not found")
    from app.play_ingest import publisher_play
    j = publisher_play(db, p) if p.store == "google_play" else collect_publisher_portfolio(db, p)
    return {"job": {"id": j.id, "status": j.status, "records": j.records_written, "error": j.error}}
