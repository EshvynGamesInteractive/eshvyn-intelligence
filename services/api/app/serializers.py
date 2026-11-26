from __future__ import annotations

from typing import Any, Dict, Optional

from app.models import App, Publisher

# Provenance labels shown in the UI for every metric
OBSERVED = "observed"
ESTIMATED = "estimated"
FIRST_PARTY = "first_party"
LICENSED = "licensed"
SYNTHETIC = "synthetic_demo"
UNAVAILABLE = "unavailable"

INSUFFICIENT = {"value": None, "provenance": UNAVAILABLE, "reason": "Insufficient data"}


def metric(value: Any, provenance: str = OBSERVED, source: str = "") -> Dict[str, Any]:
    if value is None:
        return {"value": None, "provenance": UNAVAILABLE, "reason": "Not provided by source"}
    return {"value": value, "provenance": provenance, "source": source}


def publisher_brief(p: Optional[Publisher]) -> Optional[Dict[str, Any]]:
    if not p:
        return None
    return {"id": p.id, "name": p.name, "external_id": p.external_id, "country": p.country,
            "country_source": p.country_source}


def app_row(a: App, best_rank: Optional[Dict[str, Any]] = None, est: Optional[Dict[str, dict]] = None) -> Dict[str, Any]:
    from app.estimates import metric_or_reason
    est = est or {}
    return {
        "id": a.id, "store": a.store, "external_id": a.external_id, "name": a.name, "icon_url": a.icon_url,
        "publisher": publisher_brief(a.publisher), "primary_genre": a.primary_genre,
        "primary_genre_id": a.primary_genre_id, "is_game": a.is_game, "price": a.price, "currency": a.currency,
        "rating": a.rating, "rating_count": a.rating_count,
        "release_date": a.release_date.isoformat() if a.release_date else None,
        "current_version_date": a.current_version_date.isoformat() if a.current_version_date else None,
        "enriched": a.enriched_at is not None, "best_rank": best_rank,
        "downloads_lifetime": metric_or_reason(est, "downloads_lifetime"),
        "downloads_30d": metric_or_reason(est, "downloads_30d"),
        "revenue_30d": {"value": None, "provenance": "unavailable",
                        "reason": "Revenue model needs grossing-rank calibration data (Milestone 3)"},
    }


def app_detail(a: App, est: Optional[Dict[str, dict]] = None) -> Dict[str, Any]:
    src = "apple_itunes_lookup"
    d = app_row(a, est=est)
    d.update({
        "bundle_id": a.bundle_id, "store_url": a.store_url, "genres": a.genres, "content_rating": a.content_rating,
        "current_version": a.current_version, "file_size_bytes": a.file_size_bytes, "min_os": a.min_os,
        "languages": a.languages, "description": a.description, "release_notes": a.release_notes,
        "screenshots": a.screenshots, "metadata_country": a.metadata_country,
        "enriched_at": a.enriched_at.isoformat() if a.enriched_at else None,
        "first_seen": a.first_seen.isoformat(), "last_seen": a.last_seen.isoformat(),
        "metrics": {
            "rating": metric(a.rating, OBSERVED, src), "rating_count": metric(a.rating_count, OBSERVED, src),
            "price": metric(a.price, OBSERVED, src),
            "downloads_lifetime": d["downloads_lifetime"], "downloads_30d": d["downloads_30d"],
            "revenue_30d": d["revenue_30d"], "rpd": INSUFFICIENT, "dau": INSUFFICIENT,
            "has_iap": metric(a.has_iap, OBSERVED, src),
        },
    })
    return d
