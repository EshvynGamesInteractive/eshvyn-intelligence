"""In-process daily collection scheduler.

Why in-process: macOS privacy protection (TCC) blocks launchd/cron shells from reading ~/Desktop,
so a LaunchAgent cannot run the project in place. The API server already has access, so it runs
the schedule itself while it is up, and catches up on start if today's run was missed.
Docker deployments use Celery beat instead (set ESHVYN_SCHEDULER_ENABLED=false there).
"""
from __future__ import annotations

import datetime as dt
import logging
import threading
from typing import Optional

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import CollectionJob

log = logging.getLogger("eshvyn.scheduler")
_lock = threading.Lock()
_thread: Optional[threading.Thread] = None
_stop = threading.Event()
state = {"enabled": False, "running": False, "step": "", "trigger": "", "last_run_started": None, "last_run_finished": None, "last_error": ""}


def next_run(now: Optional[dt.datetime] = None) -> dt.datetime:
    s = get_settings()
    now = now or dt.datetime.now()
    target = now.replace(hour=s.schedule_hour, minute=s.schedule_minute, second=0, microsecond=0)
    return target if now < target else target + dt.timedelta(days=1)


def ran_today(db, today: dt.date) -> bool:
    start = dt.datetime.utcnow() - dt.timedelta(days=2)
    jobs = db.scalars(select(CollectionJob).where(CollectionJob.job_type == "charts",
                                                  CollectionJob.created_at >= start)).all()
    # only completed runs count; interrupted/failed ones are retried
    return any((j.params or {}).get("trigger") == "scheduler" and j.status in ("succeeded", "partial", "running")
               and j.started_at and (j.started_at + _utc_offset()).date() == today for j in jobs)


def mark_orphaned_jobs(db) -> int:
    """Jobs still 'running' when the process starts were interrupted by a restart."""
    from app.models import utcnow
    jobs = db.scalars(select(CollectionJob).where(CollectionJob.status == "running")).all()
    for j in jobs:
        j.status, j.finished_at = "failed", utcnow()
        j.error = (j.error + "\n" if j.error else "") + "Interrupted: server restarted before the job finished."
    db.commit()
    return len(jobs)


def _utc_offset() -> dt.timedelta:
    return dt.datetime.now() - dt.datetime.utcnow()


def is_due(db, now: Optional[dt.datetime] = None) -> bool:
    s = get_settings()
    now = now or dt.datetime.now()
    scheduled = now.replace(hour=s.schedule_hour, minute=s.schedule_minute, second=0, microsecond=0)
    return now >= scheduled and not ran_today(db, now.date())


def run_once(trigger: str = "scheduler", countries=None, store=None, category="GAME", chart="free") -> None:
    from app.ingest import full_refresh

    if not _lock.acquire(blocking=False):
        return
    state.update(running=True, step="Starting", trigger=trigger,
                 last_run_started=dt.datetime.now().isoformat(timespec="seconds"))
    db = SessionLocal()
    try:
        s = get_settings()
        cc = countries or s.schedule_countries
        log.info("collection starting (%s): %s", trigger, cc)
        if store == "google_play":
            from app.play_ingest import collect_play
            from collectors.base import ProviderError
            state.update(step="Collecting Google Play charts & listings")
            job = collect_play(db, countries=cc, categories=[category], charts=[chart])
            if job.error:
                raise ProviderError(job.error)
        else:
            full_refresh(db, countries=cc, trigger=trigger, progress=lambda name: state.update(step=name))
        state["last_error"] = ""
        log.info("collection finished (%s)", trigger)
    except Exception as exc:  # keep the scheduler alive; error is visible in the UI
        state["last_error"] = str(exc)[:500]
        log.exception("collection failed")
    finally:
        db.close()
        state.update(running=False, step="")
        state["last_run_finished"] = dt.datetime.now().isoformat(timespec="seconds")
        _lock.release()


def _loop() -> None:
    while not _stop.wait(60):
        db = SessionLocal()
        try:
            due = is_due(db)
        finally:
            db.close()
        if due:
            run_once()


def start() -> None:
    global _thread
    s = get_settings()
    state["enabled"] = s.scheduler_enabled
    if not s.scheduler_enabled or (_thread and _thread.is_alive()):
        return
    db = SessionLocal()
    try:
        n = mark_orphaned_jobs(db)
        if n:
            log.warning("marked %d interrupted job(s) as failed", n)
    finally:
        db.close()
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="eshvyn-scheduler", daemon=True)
    _thread.start()
    log.info("scheduler started; next run %s", next_run().isoformat(timespec="minutes"))


def stop() -> None:
    _stop.set()


def status() -> dict:
    return {**state, "time": f"{get_settings().schedule_hour:02d}:{get_settings().schedule_minute:02d}",
            "countries": get_settings().schedule_countries, "next_run": next_run().isoformat(timespec="minutes")}
