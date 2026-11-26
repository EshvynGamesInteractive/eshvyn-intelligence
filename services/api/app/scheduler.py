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
state = {"enabled": False, "running": False, "last_run_started": None, "last_run_finished": None, "last_error": ""}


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


def run_once() -> None:
    from app.ingest import collect_charts, enrich_apps

    if not _lock.acquire(blocking=False):
        return
    state["running"] = True
    state["last_run_started"] = dt.datetime.now().isoformat(timespec="seconds")
    db = SessionLocal()
    try:
        s = get_settings()
        log.info("scheduled collection starting: %s", s.schedule_countries)
        collect_charts(db, countries=s.schedule_countries, trigger="scheduler")
        enrich_apps(db, only_missing=False)  # daily metadata snapshots for every known app
        state["last_error"] = ""
        log.info("scheduled collection finished")
    except Exception as exc:  # keep the scheduler alive; error is visible in Admin
        state["last_error"] = str(exc)[:500]
        log.exception("scheduled collection failed")
    finally:
        db.close()
        state["running"] = False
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
