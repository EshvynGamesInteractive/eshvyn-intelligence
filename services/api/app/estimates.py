"""Read side for model estimates (latest value per app / metric / storefront)."""
from __future__ import annotations

from typing import Dict, Iterable

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import App, Estimate, ModelVersion

METRICS = ("downloads_lifetime", "downloads_30d")

REASONS = {
    "downloads_lifetime": "No rating data from this storefront yet",
    "downloads_30d": "Needs 7+ days of daily rating history (collected automatically every day)",
}


def latest_period(db: Session, metric: str, country: str):
    return db.scalar(select(func.max(Estimate.period_start)).where(Estimate.metric == metric, Estimate.country == country))


def _latest_ids(metric: str, country: str):
    ranked = select(Estimate.id.label("id"), func.row_number().over(
        partition_by=Estimate.app_id,
        order_by=(Estimate.period_start.desc(), Estimate.computed_at.desc(), Estimate.id.desc())).label("rn"))\
        .where(Estimate.metric == metric, Estimate.country == country).subquery()
    return select(ranked.c.id).where(ranked.c.rn == 1)


def latest_value_subquery(metric: str, country: str):
    """Latest estimate per app, not just apps present in the most recent global batch."""
    return select(Estimate.app_id.label("app_id"), Estimate.value.label("value"))\
        .join(App, App.id == Estimate.app_id)\
        .where(App.store == "ios", Estimate.id.in_(_latest_ids(metric, country))).subquery()


def load(db: Session, app_ids: Iterable[int], country: str = "us") -> Dict[int, Dict[str, dict]]:
    ids = list(set(app_ids))
    out: Dict[int, Dict[str, dict]] = {}
    if not ids:
        return out
    for metric in METRICS:
        # The ratings-ratio model is an App Store model: never surface it for other stores (defence in depth).
        rows = db.execute(select(Estimate, ModelVersion).join(ModelVersion, ModelVersion.id == Estimate.model_version_id)
                          .join(App, App.id == Estimate.app_id)
                          .where(and_(App.store == "ios", Estimate.metric == metric, Estimate.country == country,
                                      Estimate.id.in_(_latest_ids(metric, country)), Estimate.app_id.in_(ids)))).all()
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
