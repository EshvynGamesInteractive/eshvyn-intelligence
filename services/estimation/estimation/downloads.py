"""Download estimation v0: ratings-ratio model.

Input (real, observed): Apple `userRatingCount` per storefront, from the iTunes Lookup API, snapshotted daily.
Assumption: only a small share of iOS downloaders leave a star rating. Public industry analyses put this
roughly between 1% and 5%; we use 2% as the central rate.

  lifetime downloads ~= rating_count / 0.02     range: rating_count / 0.05  ..  rating_count / 0.01
  30-day downloads   ~= (rating growth over >= 7 days, scaled to 30 days) / 0.02  (same range logic)

This model is UNCALIBRATED (validation_status = "unvalidated") until it is checked against ground truth
(App Store Connect data for Eshvyn's own games). Confidence scores are deliberately low.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

MODEL = "downloads-ratings-ratio"
VERSION = "v0"
CENTRAL_RATE = 0.02
LOW_RATE = 0.01    # fewer raters -> more downloads (upper bound)
HIGH_RATE = 0.05   # more raters  -> fewer downloads (lower bound)
MIN_HISTORY_DAYS = 7

ASSUMPTIONS = {
    "rating_rate_central": CENTRAL_RATE,
    "rating_rate_range": [LOW_RATE, HIGH_RATE],
    "basis": "Apple userRatingCount per storefront (iTunes Lookup API)",
    "calibrated": False,
}


@dataclass
class Est:
    value: float
    lower: float
    upper: float
    confidence: float


def _confidence(rating_count: int) -> float:
    if rating_count >= 10_000:
        return 0.35
    if rating_count >= 1_000:
        return 0.3
    if rating_count >= 100:
        return 0.2
    return 0.1


def lifetime(rating_count: Optional[int]) -> Optional[Est]:
    if not rating_count or rating_count <= 0:
        return None
    rc = float(rating_count)
    return Est(value=round(rc / CENTRAL_RATE), lower=round(rc / HIGH_RATE), upper=round(rc / LOW_RATE),
               confidence=_confidence(rating_count))


def last_30_days(history: Sequence[Tuple[dt.date, int]]) -> Optional[Est]:
    """history: (date, rating_count) points for one app+storefront, any order."""
    pts: List[Tuple[dt.date, int]] = sorted((d, c) for d, c in history if c is not None)
    if len(pts) < 2:
        return None
    # use the oldest point within the last 30 days (or the oldest available)
    end_d, end_c = pts[-1]
    window = [p for p in pts if (end_d - p[0]).days <= 30]
    start_d, start_c = window[0]
    span = (end_d - start_d).days
    if span < MIN_HISTORY_DAYS:
        return None
    delta = end_c - start_c
    if delta < 0:  # rating counts can be reset by developers; no estimate
        return None
    ratings_30d = delta / span * 30
    return Est(value=round(ratings_30d / CENTRAL_RATE), lower=round(ratings_30d / HIGH_RATE),
               upper=round(ratings_30d / LOW_RATE), confidence=0.25 if delta >= 50 else 0.15)
