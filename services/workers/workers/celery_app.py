"""Celery worker + beat schedule (docker deployment). Native dev uses scripts/collect.sh or Admin > Jobs."""
from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

app = Celery("eshvyn", broker=get_settings().redis_url, backend=get_settings().redis_url)
app.conf.beat_schedule = {
    "charts-every-6h": {"task": "workers.celery_app.collect_charts_task", "schedule": crontab(minute=5, hour="*/6")},
    "enrich-daily": {"task": "workers.celery_app.enrich_task", "schedule": crontab(minute=30, hour=3)},
}


@app.task
def collect_charts_task(countries=None):
    from app.db import SessionLocal
    from app.ingest import collect_charts, enrich_apps
    db = SessionLocal()
    try:
        collect_charts(db, countries=countries)
        enrich_apps(db)
    finally:
        db.close()


@app.task
def enrich_task():
    from app.db import SessionLocal
    from app.ingest import enrich_apps
    db = SessionLocal()
    try:
        enrich_apps(db, only_missing=False)
    finally:
        db.close()
