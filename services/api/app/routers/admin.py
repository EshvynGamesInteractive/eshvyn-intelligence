from __future__ import annotations

import json
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import scheduler
from app.config import ROOT
from app.db import SessionLocal, get_db
from app.ingest import enrich_apps
from app.models import (App, AppSnapshot, AuditLog, Category, CollectionJob, Country, DataSource, FeatureFlag,
                        Publisher, RankSnapshot, Review, User)
from app.security import current_user, require_role

router = APIRouter(prefix="/api", tags=["admin"])


@router.get("/meta/countries")
def countries(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"code": c.code, "name": c.name, "region": c.region} for c in db.scalars(select(Country).order_by(Country.name))]


@router.get("/meta/categories")
def categories(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": c.external_id, "name": c.name, "parent": c.parent_external_id, "is_game": c.is_game, "store": c.store}
            for c in db.scalars(select(Category).order_by(Category.store, Category.external_id))]


@router.get("/features")
def features(_: User = Depends(current_user)):
    path = ROOT / "FEATURE_MATRIX.json"
    if not path.exists():
        return {"features": []}
    return json.loads(path.read_text())


# ------------------------------------------------------------ admin
@router.get("/admin/sources")
def sources(_: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    return [{"key": s.key, "name": s.name, "kind": s.kind, "status": s.status, "terms_url": s.terms_url,
             "notes": s.notes, "last_success_at": s.last_success_at, "last_error": s.last_error}
            for s in db.scalars(select(DataSource).order_by(DataSource.key))]


@router.get("/admin/jobs")
def jobs(status: Optional[str] = None, limit: int = 50, _: User = Depends(require_role("admin")),
         db: Session = Depends(get_db)):
    q = select(CollectionJob).order_by(CollectionJob.id.desc()).limit(min(limit, 500))
    if status:
        q = q.where(CollectionJob.status == status)
    return [{"id": j.id, "source": j.source_key, "type": j.job_type, "params": j.params, "status": j.status,
             "started_at": j.started_at, "finished_at": j.finished_at, "requests": j.requests_made,
             "records": j.records_written, "error": j.error} for j in db.scalars(q)]


class JobIn(BaseModel):
    job_type: str = Field(pattern="^(charts|enrich)$")
    countries: List[str] = []
    genres: List[str] = []


def _run_job(body: JobIn) -> None:
    if body.job_type == "charts":
        scheduler.run_once(trigger="admin", countries=body.countries or None)
        return
    db = SessionLocal()
    try:
        enrich_apps(db, only_missing=False)
    finally:
        db.close()


@router.post("/admin/jobs")
def run_job(body: JobIn, tasks: BackgroundTasks, user: User = Depends(require_role("admin")),
            db: Session = Depends(get_db)):
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="job.trigger", target=body.job_type,
                    meta=body.model_dump()))
    db.commit()
    tasks.add_task(_run_job, body)  # Celery worker in docker deployments; in-process for native dev
    return {"queued": True}


@router.get("/admin/stats")
def stats(_: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    def c(m):
        return db.scalar(select(func.count()).select_from(m)) or 0
    enriched = db.scalar(select(func.count()).where(App.enriched_at.isnot(None))) or 0
    total_apps = c(App)
    return {
        "tables": {"apps": total_apps, "publishers": c(Publisher), "rank_snapshots": c(RankSnapshot),
                   "app_snapshots": c(AppSnapshot), "reviews": c(Review), "users": c(User), "jobs": c(CollectionJob)},
        "freshness": {"latest_rank_snapshot": db.scalar(select(func.max(RankSnapshot.captured_hour))),
                      "latest_enrichment": db.scalar(select(func.max(App.enriched_at))),
                      "latest_review": db.scalar(select(func.max(Review.posted_at)))},
        "completeness": {"apps_enriched_pct": round(100 * enriched / total_apps, 1) if total_apps else 0,
                         "publishers_with_country_pct": round(100 * (db.scalar(select(func.count()).where(
                             Publisher.country.isnot(None))) or 0) / max(1, c(Publisher)), 1)},
        "failed_jobs": db.scalar(select(func.count()).where(CollectionJob.status == "failed")) or 0,
        "scheduler": scheduler.status(),
    }


@router.get("/admin/users")
def users(admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    q = select(User).order_by(User.id) if admin.role == "owner" else select(User).where(User.org_id == admin.org_id).order_by(User.id)
    return [{"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": u.is_active,
             "last_login_at": u.last_login_at} for u in db.scalars(q)]


class UserApprove(BaseModel):
    email: EmailStr
    name: str = Field("", max_length=200)
    role: str = Field("viewer", pattern="^(viewer|member|analyst|admin)$")


@router.post("/admin/users", status_code=201)
def approve_user(body: UserApprove, admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    """Approve an email for Firebase sign-in. The person signs in with Google or Firebase email+password using this address."""
    email = body.email.lower()
    if db.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(409, "That email already has access")
    u = User(org_id=admin.org_id, email=email, name=body.name.strip() or email.split("@")[0], password_hash="!firebase", role=body.role)
    db.add(u)
    db.flush()
    db.add(AuditLog(org_id=admin.org_id, user_id=admin.id, action="user.approve", target=email, meta={"role": body.role}))
    db.commit()
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role, "active": True, "last_login_at": None}


class UserPatch(BaseModel):
    role: Optional[str] = Field(None, pattern="^(viewer|member|analyst|admin)$")
    is_active: Optional[bool] = None


@router.patch("/admin/users/{user_id}")
def patch_user(user_id: int, body: UserPatch, admin: User = Depends(require_role("admin")),
               db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u or (admin.role != "owner" and u.org_id != admin.org_id):
        raise HTTPException(404, "Not found")
    if u.role == "owner":
        raise HTTPException(400, "Owner cannot be modified here")
    if body.role:
        u.role = body.role
    if body.is_active is not None:
        u.is_active = body.is_active
    db.add(AuditLog(org_id=admin.org_id, user_id=admin.id, action="user.update", target=u.email, meta=body.model_dump()))
    db.commit()
    return {"ok": True}


@router.get("/admin/flags")
def flags(_: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    return [{"key": f.key, "enabled": f.enabled, "description": f.description} for f in db.scalars(select(FeatureFlag))]


@router.put("/admin/flags/{key}")
def set_flag(key: str, enabled: bool, admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    f = db.get(FeatureFlag, key)
    if not f:
        raise HTTPException(404, "Unknown flag")
    f.enabled = enabled
    db.add(AuditLog(org_id=admin.org_id, user_id=admin.id, action="flag.set", target=key, meta={"enabled": enabled}))
    db.commit()
    return {"ok": True}


@router.get("/admin/audit")
def audit(admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuditLog).where(AuditLog.org_id == admin.org_id).order_by(AuditLog.id.desc()).limit(200))
    return [{"id": a.id, "user_id": a.user_id, "action": a.action, "target": a.target, "meta": a.meta, "at": a.at}
            for a in rows]


@router.post("/admin/scheduler/run-now")
def scheduler_run_now(tasks: BackgroundTasks, user: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if scheduler.state["running"]:
        raise HTTPException(409, "A scheduled collection is already running")
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="scheduler.run_now"))
    db.commit()
    tasks.add_task(scheduler.run_once)
    return {"queued": True}
