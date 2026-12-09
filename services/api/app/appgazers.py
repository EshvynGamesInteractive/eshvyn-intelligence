"""AppGazers public report fetcher, parser, and 24h DB cache.

AppGazers publishes modeled 30-day worldwide gross in-app spend and download
ranges (80% P10-P90 bands) at:
  - iOS:         https://appgazers.com/reports/apps/ios-<external_id>
  - Google Play: https://appgazers.com/reports/apps/android-<external_id>
"""
from __future__ import annotations

import datetime as dt
import html
import logging
import math
import re
import threading
import time
from typing import Dict, Iterable, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import App, AppgazersEstimate, utcnow

log = logging.getLogger("eshvyn.appgazers")

BASE_URL = "https://appgazers.com/reports/apps"
_MULTIPLIERS = {"K": 1_000.0, "M": 1_000_000.0, "B": 1_000_000_000.0}
_NUM_RE = re.compile(r"\$?\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*([KMB])?", re.I)
_FIGURE_RE = re.compile(
    r'<div[^>]*class="[^"]*report-figure[^"]*"[^>]*>\s*<dt>(.*?)</dt>\s*<dd>(.*?)</dd>\s*</div>',
    re.S | re.I,
)
_ASOF_TIME_RE = re.compile(r'data-testid="report-asof".*?<time[^>]*datetime="(\d{4}-\d{2}-\d{2})"', re.S | re.I)
_PERIOD_ASOF_RE = re.compile(r"recorded period:\s*([^<]+)", re.I)

_rate_lock = threading.Lock()
_last_req_ts = 0.0


def report_url(store: str, external_id: str) -> Optional[str]:
    if not external_id:
        return None
    if store == "ios":
        return f"{BASE_URL}/ios-{external_id}"
    if store == "google_play":
        return f"{BASE_URL}/android-{external_id}"
    return None


def _strip_tags(raw: str) -> str:
    txt = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    txt = re.sub(r"<[^>]+>", " ", txt)
    return re.sub(r"\s+", " ", html.unescape(txt)).strip()


def _parse_amount(token: str) -> Optional[float]:
    m = _NUM_RE.search(token.strip())
    if not m:
        return None
    val = float(m.group(1).replace(",", ""))
    suffix = (m.group(2) or "").upper()
    return val * _MULTIPLIERS.get(suffix, 1.0)


def parse_band(raw_text: str) -> dict:
    """Parse an AppGazers band string such as '$16M – $99.9M', '< $5K', or 'Not estimated'."""
    text = _strip_tags(raw_text)
    if not text or "not estimated" in text.lower():
        return {"status": "not_estimated", "low": None, "high": None, "mid": None, "display": "Not estimated"}
    if text.startswith("<"):
        bound = _parse_amount(text[1:])
        high = bound if bound is not None else 5_000.0
        return {"status": "below_floor", "low": 0.0, "high": high, "mid": round(high / 2.0, 2), "display": text}

    parts = re.split(r"\s*[–—-]\s*", text, maxsplit=1)
    if len(parts) == 2:
        lo = _parse_amount(parts[0])
        hi = _parse_amount(parts[1])
        if lo is not None and hi is not None:
            if lo > hi:
                lo, hi = hi, lo
            mid = math.sqrt(lo * hi) if (lo > 0 and hi > 0) else (lo + hi) / 2.0
            return {"status": "estimated", "low": round(lo, 2), "high": round(hi, 2), "mid": round(mid, 2), "display": text}

    single = _parse_amount(text)
    if single is not None:
        return {"status": "estimated", "low": round(single, 2), "high": round(single, 2), "mid": round(single, 2), "display": text}

    return {"status": "not_estimated", "low": None, "high": None, "mid": None, "display": text}


def parse_report(html_text: str, source_url: str = "") -> dict:
    """Extract revenue, downloads, and period metadata from an AppGazers report page."""
    rev = {"status": "not_estimated", "low": None, "high": None, "mid": None, "display": "Not estimated"}
    dl = {"status": "not_estimated", "low": None, "high": None, "mid": None, "display": ""}
    period_label = ""
    updated_on = ""

    m_asof = _ASOF_TIME_RE.search(html_text)
    if m_asof:
        updated_on = m_asof.group(1)

    m_per = _PERIOD_ASOF_RE.search(html_text)
    if m_per:
        period_label = _strip_tags(m_per.group(1))

    for dt_raw, dd_raw in _FIGURE_RE.findall(html_text):
        dt_text = _strip_tags(dt_raw)
        # Strip trailing <small>...</small> from <dd> before parsing the main number
        dd_main = re.sub(r"<small>.*?</small>", "", dd_raw, flags=re.S | re.I)
        low_dt = dt_text.lower()
        if low_dt.startswith("est. revenue"):
            rev = parse_band(dd_main)
            if not period_label and "," in dt_text:
                period_label = dt_text.split(",", 1)[1].strip()
        elif low_dt.startswith("est. downloads"):
            dl = parse_band(dd_main)
            if not period_label and "," in dt_text:
                period_label = dt_text.split(",", 1)[1].strip()

    return {
        "status": rev["status"],
        "period_label": period_label,
        "revenue_low": rev["low"],
        "revenue_high": rev["high"],
        "revenue_mid": rev["mid"],
        "revenue_display": rev["display"],
        "downloads_low": dl["low"],
        "downloads_high": dl["high"],
        "downloads_mid": dl["mid"],
        "downloads_display": dl["display"],
        "currency": "USD",
        "updated_on": updated_on,
        "source_url": source_url,
    }


def _throttle(min_interval: float = 0.5) -> None:
    global _last_req_ts
    with _rate_lock:
        now = time.monotonic()
        wait = min_interval - (now - _last_req_ts)
        if wait > 0:
            time.sleep(wait)
        _last_req_ts = time.monotonic()


def _upsert(db: Session, app_id: int, data: dict) -> AppgazersEstimate:
    row = db.get(AppgazersEstimate, app_id)
    if not row:
        row = AppgazersEstimate(app_id=app_id)
        db.add(row)
    for k, v in data.items():
        setattr(row, k, v)
    row.fetched_at = utcnow()
    # Keep one observation per app per day so revenue/download growth can be measured over time.
    from app.models import AppgazersHistory
    hist = db.get(AppgazersHistory, (app_id, row.fetched_at.date())) or AppgazersHistory(app_id=app_id, day=row.fetched_at.date())
    hist.status, hist.period_label = row.status or "", row.period_label or ""
    hist.revenue_mid, hist.downloads_mid = row.revenue_mid, row.downloads_mid
    db.merge(hist)
    db.commit()
    db.refresh(row)
    return row


def get_or_fetch(
    db: Session,
    app: App,
    force: bool = False,
    allow_network: bool = True,
    timeout: float = 6.0,
) -> Optional[AppgazersEstimate]:
    """Return cached AppGazers estimate, fetching if stale/missing when allowed."""
    cached = db.get(AppgazersEstimate, app.id)
    settings = get_settings()
    ttl = dt.timedelta(hours=settings.appgazers_cache_hours)
    if cached and not force and cached.fetched_at and (utcnow() - cached.fetched_at) < ttl:
        return cached

    url = report_url(app.store, app.external_id)
    if not allow_network or not settings.appgazers_enabled or not url:
        return cached

    try:
        _throttle(0.4)
        resp = httpx.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; EshvynIntelligence/0.1)"},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 404:
            return _upsert(db, app.id, {
                "status": "not_found",
                "period_label": "",
                "revenue_low": None,
                "revenue_high": None,
                "revenue_mid": None,
                "revenue_display": "Not in AppGazers",
                "downloads_low": None,
                "downloads_high": None,
                "downloads_mid": None,
                "downloads_display": "",
                "currency": "USD",
                "updated_on": "",
                "source_url": url,
            })
        if resp.status_code != 200:
            log.warning("AppGazers returned %s for %s", resp.status_code, url)
            return cached
        parsed = parse_report(resp.text, source_url=url)
        return _upsert(db, app.id, parsed)
    except Exception as exc:
        log.debug("AppGazers fetch failed for %s: %s", url, exc)
        return cached


def load_map(db: Session, app_ids: Iterable[int]) -> Dict[int, AppgazersEstimate]:
    ids = list(set(app_ids))
    if not ids:
        return {}
    rows = db.scalars(select(AppgazersEstimate).where(AppgazersEstimate.app_id.in_(ids))).all()
    return {r.app_id: r for r in rows}


def to_dict(row: Optional[AppgazersEstimate]) -> Optional[dict]:
    if not row:
        return None
    return {
        "status": row.status,
        "available": row.status in ("estimated", "below_floor"),
        "period_label": row.period_label,
        "revenue_low": row.revenue_low,
        "revenue_high": row.revenue_high,
        "revenue_mid": row.revenue_mid,
        "revenue_display": row.revenue_display,
        "downloads_low": row.downloads_low,
        "downloads_high": row.downloads_high,
        "downloads_mid": row.downloads_mid,
        "downloads_display": row.downloads_display,
        "currency": row.currency or "USD",
        "updated_on": row.updated_on,
        "source_url": row.source_url,
        "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
        "provenance": "estimated" if row.status in ("estimated", "below_floor") else "unavailable",
        "source": "appgazers",
    }


def to_revenue_30d(row: Optional[AppgazersEstimate]) -> Optional[dict]:
    if not row:
        return None
    if row.status in ("estimated", "below_floor"):
        return {
            "value": row.revenue_mid,
            "low": row.revenue_low,
            "high": row.revenue_high,
            "display": row.revenue_display,
            "currency": row.currency or "USD",
            "period": row.period_label,
            "status": row.status,
            "provenance": "estimated",
            "source": "appgazers",
            "source_url": row.source_url,
            "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
        }
    return {
        "value": None,
        "display": row.revenue_display or "Not estimated",
        "provenance": "unavailable",
        "reason": "AppGazers: Not estimated" if row.status == "not_estimated" else "Not available on AppGazers",
        "source": "appgazers",
    }
