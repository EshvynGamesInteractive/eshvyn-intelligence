from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db import get_db
from app.models import (App, AuditLog, CollectionJob, DataSource, Publisher, RankSnapshot, Review, SavedSearch, User,
                        Watchlist, WatchlistItem)
from app.security import current_user, require_role
from app import estimates as est_mod
from app.serializers import app_row

router = APIRouter(prefix="/api", tags=["workspace"])


class WatchlistIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


def _own_watchlist(db: Session, wl_id: int, user: User) -> Watchlist:
    wl = db.get(Watchlist, wl_id)
    if not wl or wl.org_id != user.org_id:
        raise HTTPException(404, "Watchlist not found")
    return wl


@router.get("/watchlists")
def list_watchlists(user: User = Depends(current_user), db: Session = Depends(get_db)):
    wls = db.scalars(select(Watchlist).where(Watchlist.org_id == user.org_id).order_by(Watchlist.id))
    return [{"id": w.id, "name": w.name, "count": len(w.items)} for w in wls]


@router.post("/watchlists")
def create_watchlist(body: WatchlistIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    wl = Watchlist(org_id=user.org_id, owner_id=user.id, name=body.name)
    db.add(wl)
    db.commit()
    return {"id": wl.id, "name": wl.name, "count": 0}


@router.get("/watchlists/{wl_id}")
def get_watchlist(wl_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    wl = _own_watchlist(db, wl_id, user)
    apps = [i.app for i in wl.items]
    est = est_mod.load(db, [a.id for a in apps], "us")
    return {"id": wl.id, "name": wl.name, "apps": [app_row(a, est=est.get(a.id)) for a in apps]}


@router.delete("/watchlists/{wl_id}")
def delete_watchlist(wl_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    db.delete(_own_watchlist(db, wl_id, user))
    db.commit()
    return {"ok": True}


@router.post("/watchlists/{wl_id}/apps/{app_id}")
def add_app(wl_id: int, app_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    _own_watchlist(db, wl_id, user)
    if not db.get(App, app_id):
        raise HTTPException(404, "App not found")
    if not db.get(WatchlistItem, (wl_id, app_id)):
        db.add(WatchlistItem(watchlist_id=wl_id, app_id=app_id))
        db.commit()
    return {"ok": True}


@router.delete("/watchlists/{wl_id}/apps/{app_id}")
def remove_app(wl_id: int, app_id: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    _own_watchlist(db, wl_id, user)
    item = db.get(WatchlistItem, (wl_id, app_id))
    if item:
        db.delete(item)
        db.commit()
    return {"ok": True}


class SavedSearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    route: str = Field(min_length=1, max_length=200)
    query: Dict[str, Any] = {}


@router.get("/saved-searches")
def list_saved(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(SavedSearch).where(SavedSearch.org_id == user.org_id).order_by(SavedSearch.id.desc()))
    return [{"id": s.id, "name": s.name, "route": s.route, "query": s.query, "created_at": s.created_at} for s in rows]


@router.post("/saved-searches")
def create_saved(body: SavedSearchIn, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = SavedSearch(org_id=user.org_id, owner_id=user.id, **body.model_dump())
    db.add(s)
    db.commit()
    return {"id": s.id}


@router.delete("/saved-searches/{sid}")
def delete_saved(sid: int, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    s = db.get(SavedSearch, sid)
    if not s or s.org_id != user.org_id:
        raise HTTPException(404, "Not found")
    db.delete(s)
    db.commit()
    return {"ok": True}


@router.get("/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    count = lambda m: db.scalar(select(func.count()).select_from(m)) or 0  # noqa: E731
    last_hour = db.scalar(select(func.max(RankSnapshot.captured_hour)))
    jobs = db.scalars(select(CollectionJob).order_by(CollectionJob.id.desc()).limit(8))
    sources = db.scalars(select(DataSource).order_by(DataSource.status, DataSource.key))
    activity = db.scalars(select(AuditLog).where(AuditLog.org_id == user.org_id).order_by(AuditLog.id.desc()).limit(10))
    top_games = db.execute(select(App).options(joinedload(App.publisher)).join(RankSnapshot, RankSnapshot.app_id == App.id)
                           .where(RankSnapshot.country == "pk", RankSnapshot.category_id == "6014",
                                  RankSnapshot.chart == "free", RankSnapshot.captured_hour == db.scalar(
                                      select(func.max(RankSnapshot.captured_hour)).where(
                                          RankSnapshot.country == "pk", RankSnapshot.category_id == "6014",
                                          RankSnapshot.chart == "free")))
                           .order_by(RankSnapshot.rank).limit(5)).scalars().all()
    pk_est = est_mod.load(db, [a.id for a in top_games], "pk")
    return {
        "counts": {"apps": count(App), "games": db.scalar(select(func.count()).where(App.is_game.is_(True))) or 0,
                   "publishers": count(Publisher), "rank_snapshots": count(RankSnapshot), "reviews": count(Review),
                   "watchlists": db.scalar(select(func.count()).where(Watchlist.org_id == user.org_id)) or 0},
        "data_as_of": last_hour.isoformat() if last_hour else None,
        "recent_jobs": [{"id": j.id, "source": j.source_key, "type": j.job_type, "status": j.status,
                         "records": j.records_written, "finished_at": j.finished_at} for j in jobs],
        "sources": [{"key": s.key, "name": s.name, "status": s.status, "kind": s.kind,
                     "last_success_at": s.last_success_at} for s in sources],
        "activity": [{"action": a.action, "target": a.target, "at": a.at} for a in activity],
        "pk_top_free_games": [app_row(a, est=pk_est.get(a.id)) for a in top_games],
    }
