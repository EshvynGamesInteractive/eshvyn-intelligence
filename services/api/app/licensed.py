"""Licensed estimates (Appfigures): fetch, cache (24h) and summarize per app.

Request budget per app refresh: product lookup (once, cached) + daily estimates (90 days) + country split (30 days)
= 2–3 requests. Appfigures allows 1,000/day on paid plans.
"""
from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.ingest import _finish_job, _start_job
from app.models import App, DataSource, LicensedEstimate, ProviderProductId, utcnow
from collectors.appfigures import AppfiguresProvider
from collectors.base import AccessDenied, ProviderError

PROVIDER = "appfigures"
CACHE_HOURS = 24
HISTORY_DAYS = 90


def configured() -> bool:
    return bool(get_settings().appfigures_token)


def _provider() -> AppfiguresProvider:
    return AppfiguresProvider(get_settings().appfigures_token, user_agent=get_settings().user_agent)


def _ensure_source(db: Session) -> None:
    if not db.get(DataSource, PROVIDER):
        i = AppfiguresProvider.info
        db.add(DataSource(key=i.key, name=i.name, kind=i.kind, status="active" if configured() else "awaiting_provider",
                          terms_url=i.terms_url, notes=i.notes))
        db.commit()


def last_fetch(db: Session, app_id: int) -> Optional[dt.datetime]:
    return db.scalar(select(LicensedEstimate.fetched_at).where(LicensedEstimate.app_id == app_id,
                                                               LicensedEstimate.provider == PROVIDER)
                     .order_by(LicensedEstimate.fetched_at.desc()).limit(1))


def refresh(db: Session, app: App, provider=None, force: bool = False) -> dict:
    """Fetch estimates unless cached within CACHE_HOURS. Returns {"fetched": bool, "error": str|None}."""
    _ensure_source(db)
    lf = last_fetch(db, app.id)
    if lf and not force and utcnow() - lf < dt.timedelta(hours=CACHE_HOURS):
        return {"fetched": False, "error": None}
    p = provider or _provider()
    job = _start_job(db, PROVIDER, "licensed_estimates", {"app": app.external_id, "store": app.store})
    try:
        mapping = db.get(ProviderProductId, (app.id, PROVIDER))
        if not mapping:
            pid = p.product_id(app.store, app.external_id)
            mapping = ProviderProductId(app_id=app.id, provider=PROVIDER, external_id=str(pid))
            db.add(mapping)
            db.flush()
        pid = int(mapping.external_id)
        end = dt.date.today() - dt.timedelta(days=1)
        start = end - dt.timedelta(days=HISTORY_DAYS - 1)
        daily = p.daily(pid, start, end)
        countries = p.by_country(pid, end - dt.timedelta(days=29), end)
        now = utcnow()
        db.query(LicensedEstimate).filter(LicensedEstimate.app_id == app.id, LicensedEstimate.provider == PROVIDER).delete()
        for day, v in daily.items():
            db.add(LicensedEstimate(app_id=app.id, provider=PROVIDER, day=dt.date.fromisoformat(day), period="day",
                                    country="ww", downloads=v["downloads"], revenue=v["revenue"], fetched_at=now))
        for iso, v in countries.items():
            db.add(LicensedEstimate(app_id=app.id, provider=PROVIDER, day=None, period="last_30d", country=iso[:3],
                                    downloads=v["downloads"], revenue=v["revenue"], fetched_at=now))
        db.commit()
        _finish_job(db, job, p.requests_made, len(daily) + len(countries), [])
        ds = db.get(DataSource, PROVIDER)
        if ds:
            ds.status = "active"
            db.commit()
        return {"fetched": True, "error": None, "usage": getattr(p, "usage", {})}
    except (AccessDenied, ProviderError) as exc:
        db.rollback()
        _finish_job(db, job, p.requests_made, 0, [str(exc)])
        return {"fetched": False, "error": str(exc)}


def summary(db: Session, app_id: int) -> dict:
    rows = list(db.scalars(select(LicensedEstimate).where(LicensedEstimate.app_id == app_id,
                                                          LicensedEstimate.provider == PROVIDER)))
    daily = sorted([r for r in rows if r.period == "day"], key=lambda r: r.day)
    if not daily:
        return {"available": False}
    end = daily[-1].day

    def window(n: int) -> dict:
        sel = [r for r in daily if (end - r.day).days < n]
        return {"downloads": sum(r.downloads or 0 for r in sel), "revenue": round(sum(r.revenue or 0 for r in sel), 2),
                "days": len(sel), "complete": len(sel) >= n}
    months = defaultdict(lambda: {"downloads": 0, "revenue": 0.0, "days": 0})
    for r in daily:
        m = months[r.day.strftime("%Y-%m")]
        m["downloads"] += r.downloads or 0
        m["revenue"] += r.revenue or 0
        m["days"] += 1
    countries = sorted([r for r in rows if r.period == "last_30d"], key=lambda r: -(r.revenue or 0))
    return {"available": True, "provider": PROVIDER, "provenance": "licensed",
            "label": "Licensed estimate (Appfigures model)", "as_of": end.isoformat(),
            "fetched_at": daily[-1].fetched_at.isoformat(),
            "currency": "USD", "currency_note": "Appfigures reports revenue in your account currency (USD by default).",
            "revenue_note": "Net revenue estimate: paid downloads + in-app purchases + subscriptions (Appfigures definition).",
            "last_day": {"downloads": daily[-1].downloads, "revenue": round(daily[-1].revenue or 0, 2), "date": end.isoformat()},
            "last_7d": window(7), "last_30d": window(30),
            "daily": [{"date": r.day.isoformat(), "downloads": r.downloads, "revenue": round(r.revenue or 0, 2)} for r in daily],
            "by_month": [{"month": k, "downloads": v["downloads"], "revenue": round(v["revenue"], 2), "days": v["days"]}
                         for k, v in sorted(months.items())],
            "by_country_30d": [{"country": r.country, "downloads": r.downloads, "revenue": round(r.revenue or 0, 2)} for r in countries[:20]]}
