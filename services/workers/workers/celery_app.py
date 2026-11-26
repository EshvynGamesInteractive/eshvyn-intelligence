"""Celery worker + beat schedule (docker deployment).

Runs the same pipeline as the native in-process scheduler (app.scheduler / app.ingest.full_refresh):
Google Play + Apple charts → details → estimates → tracked apps → tracked keywords → Steam → Game IQ → alerts.
Docker sets ESHVYN_SCHEDULER_ENABLED=false so the API container doesn't also run it.
"""
from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

s = get_settings()
app = Celery("eshvyn", broker=s.redis_url, backend=s.redis_url)
app.conf.timezone = "UTC"
app.conf.beat_schedule = {
    "daily-full-refresh": {"task": "workers.celery_app.full_refresh_task",
                           "schedule": crontab(minute=s.schedule_minute, hour=s.schedule_hour)},
}


@app.task
def full_refresh_task(countries=None):
    from app.db import SessionLocal
    from app.ingest import full_refresh
    db = SessionLocal()
    try:
        full_refresh(db, countries=countries or s.schedule_countries, trigger="celery")
    finally:
        db.close()
