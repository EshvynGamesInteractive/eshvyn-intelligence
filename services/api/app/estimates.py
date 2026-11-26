"""Read side for model estimates (latest value per app / metric / storefront)."""
from __future__ import annotations

from typing import Dict, Iterable

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import Estimate, ModelVersion

METRICS = ("downloads_lifetime", "downloads_30d")

REASONS = {
    "downloads_lifetime": "No rating data from this storefront yet",
    "downloads_30d": "Needs 7+ days of daily rating history (collected automatically every day)",
}


def latest_period(db: Session, metric: str, country: str):
    return db.scalar(select(func.max(Estimate.period_start)).where(Estimate.metric == metric, Estimate.country == country))


def latest_value_subquery(metric: str, country: str):
    """(app_id, value) of the latest estimate run; for explorer sort/filter."""
    latest = (select(func.max(Estimate.period_start))
              .where(Estimate.metric == metric, Estimate.country == country).scalar_subquery())
    return (select(Estimate.app_id.label("app_id"), Estimate.value.label("value"))
            .where(Estimate.metric == metric, Estimate.country == country, Estimate.period_start == latest)
            .subquery())


def load(db: Session, app_ids: Iterable[int], country: str = "us") -> Dict[int, Dict[str, dict]]:
    ids = list(set(app_ids))
    out: Dict[int, Dict[str, dict]] = {}
    if not ids:
        return out
    for metric in METRICS:
        period = latest_period(db, metric, country)
        if not period:
            continue
        rows = db.execute(select(Estimate, ModelVersion).join(ModelVersion, ModelVersion.id == Estimate.model_version_id)
                          .where(and_(Estimate.metric == metric, Estimate.country == country,
                                      Estimate.period_start == period, Estimate.app_id.in_(ids)))).all()
        for e, mv in rows:
            out.setdefault(e.app_id, {})[metric] = {
                "value": e.value, "lower": e.lower, "upper": e.upper, "confidence": e.confidence,
                "provenance": "estimated", "country": e.country, "model_version": f"{mv.model}:{mv.version}",
                "input_sources": e.input_sources, "computed_at": e.computed_at.isoformat(),
                "validation_status": e.validation_status, "period": e.granularity,
            }
    return out


def metric_or_reason(est: Dict[str, dict], metric: str) -> dict:
    return est.get(metric) or {"value": None, "provenance": "unavailable", "reason": REASONS[metric]}
