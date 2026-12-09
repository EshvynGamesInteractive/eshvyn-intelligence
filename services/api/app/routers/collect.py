"""'Fetch data' button: run the full refresh (charts -> details -> estimates) and report progress."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import scheduler
from app.db import get_db
from app.models import AuditLog, CollectionJob, User
from app.security import current_user, require_role

router = APIRouter(prefix="/api/collect", tags=["collect"])


@router.post("/refresh")
def refresh(tasks: BackgroundTasks, store: str = Query("all", pattern="^(all|google_play)$"),
            country: str = Query("pk", pattern="^[a-z]{2}$"), category: str = Query("GAME", pattern="^[A-Z_]+$"),
            chart: str = Query("free", pattern="^(free|paid|grossing)$"), user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if scheduler.state["running"]:
        raise HTTPException(409, "A data fetch is already running")
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="data.fetch"))
    db.commit()
    scheduler.state.update(running=True, step="Queued")  # visible immediately to pollers
    tasks.add_task(_run, store, country, category, chart)
    return {"queued": True}


def _run(store="all", country="pk", category="GAME", chart="free"):
    scheduler.state["running"] = False  # run_once takes the lock and sets running itself
    if store == "google_play":
        scheduler.run_once(trigger="button", countries=[country], store=store, category=category, chart=chart)
    else:
        scheduler.run_once(trigger="button")


@router.get("/status")
def status(_: User = Depends(current_user), db: Session = Depends(get_db)):
    job = db.scalar(select(CollectionJob).where(CollectionJob.status == "running").order_by(CollectionJob.id.desc()))
    return {**scheduler.status(),
            "current_job": {"id": job.id, "type": job.job_type, "source": job.source_key} if job else None}


@router.post("/appgazers")
def sync_appgazers(limit: int = Query(50, ge=1, le=500), user: User = Depends(require_role("member")),
                   db: Session = Depends(get_db)):
    """Populate cached AppGazers 30-day revenue/download estimates for tracked & top apps."""
    from app import appgazers
    from app.models import App, TrackedApp
    tracked_ids = list(db.scalars(select(TrackedApp.app_id).where(TrackedApp.org_id == user.org_id)))
    apps = list(db.scalars(select(App).where(App.id.in_(tracked_ids)))) if tracked_ids else []
    if len(apps) < limit:
        more = list(db.scalars(select(App).where(App.id.notin_([a.id for a in apps]))
                               .order_by(App.rating_count.is_(None), App.rating_count.desc())
                               .limit(limit - len(apps))))
        apps.extend(more)
    synced, estimated = 0, 0
    for a in apps[:limit]:
        row = appgazers.get_or_fetch(db, a)
        if row:
            synced += 1
            if row.status in ("estimated", "below_floor"):
                estimated += 1
    return {"checked": len(apps[:limit]), "synced": synced, "estimated": estimated}
