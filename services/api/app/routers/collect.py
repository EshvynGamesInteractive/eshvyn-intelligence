"""'Fetch data' button: run the full refresh (charts -> details -> estimates) and report progress."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import scheduler
from app.db import get_db
from app.models import AuditLog, CollectionJob, User
from app.security import current_user, require_role

router = APIRouter(prefix="/api/collect", tags=["collect"])


@router.post("/refresh")
def refresh(tasks: BackgroundTasks, user: User = Depends(require_role("member")), db: Session = Depends(get_db)):
    if scheduler.state["running"]:
        raise HTTPException(409, "A data fetch is already running")
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="data.fetch"))
    db.commit()
    scheduler.state.update(running=True, step="Queued")  # visible immediately to pollers
    tasks.add_task(_run)
    return {"queued": True}


def _run():
    scheduler.state["running"] = False  # run_once takes the lock and sets running itself
    scheduler.run_once(trigger="button")


@router.get("/status")
def status(_: User = Depends(current_user), db: Session = Depends(get_db)):
    job = db.scalar(select(CollectionJob).where(CollectionJob.status == "running").order_by(CollectionJob.id.desc()))
    return {**scheduler.status(),
            "current_job": {"id": job.id, "type": job.job_type, "source": job.source_key} if job else None}
