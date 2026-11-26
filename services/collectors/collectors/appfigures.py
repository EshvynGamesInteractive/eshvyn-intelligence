"""Appfigures API v2 (licensed): download & revenue ESTIMATES for any app, plus product lookup.

Docs: https://docs.appfigures.com/reference/estimates/ , /reference/products/ , /guides/authentication/
Auth: Personal Access Token → header `Authorization: Bearer <PAT>` (env ESHVYN_APPFIGURES_TOKEN).
Limits: 1,000 requests/day on paid accounts (100 free/trial); over the limit Appfigures returns HTTP 420.
Estimates are Appfigures' models (not Google/Apple figures). Revenue is net (paid downloads + IAP + subscriptions).
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, Optional

import httpx

from collectors.base import AccessDenied, ProviderError, ProviderInfo, RateLimiter

BASE = "https://api.appfigures.com/v2"
STORE_MAP = {"google_play": "google_play", "ios": "apple"}


class QuotaExceeded(ProviderError):
    pass


class AppfiguresProvider:
    info = ProviderInfo(
        key="appfigures", name="Appfigures estimates API (licensed)", kind="licensed",
        terms_url="https://appfigures.com/terms",
        notes="Download/revenue estimates for any app via your Appfigures account (Personal Access Token). "
              "Estimates may need an additional Appfigures license. 1,000 requests/day.",
        requires_credentials=True, status="awaiting_provider")

    def __init__(self, token: str, client: Optional[httpx.Client] = None, user_agent: str = "EshvynIntelligence/0.1"):
        if not token:
            raise AccessDenied("Appfigures token missing")
        self.client = client or httpx.Client(timeout=30.0, headers={
            "Authorization": f"Bearer {token}", "User-Agent": user_agent})
        self.limiter = RateLimiter(2.0)
        self.requests_made = 0
        self.usage: Dict[str, Any] = {}

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Any:
        self.limiter.wait()
        self.requests_made += 1
        try:
            r = self.client.get(BASE + path, params=params)
        except httpx.HTTPError as exc:
            raise ProviderError(f"Appfigures network error: {exc}") from exc
        if "X-Request-Usage" in r.headers:
            self.usage = {"used": r.headers.get("X-Request-Usage"), "limit": r.headers.get("X-Request-Limit")}
        if r.status_code in (401, 403):
            msg = _message(r)
            raise AccessDenied(f"Appfigures {r.status_code}: {msg}")
        if r.status_code == 420:
            raise QuotaExceeded(f"Appfigures daily request limit reached: {_message(r)}")
        if r.status_code == 404:
            raise ProviderError("Appfigures: not found")
        if r.status_code == 202:
            raise ProviderError("Appfigures is looking this app up; try again in a minute")
        if r.status_code >= 400:
            raise ProviderError(f"Appfigures {r.status_code}: {_message(r)}")
        try:
            return r.json()
        except ValueError as exc:
            raise ProviderError("Appfigures returned invalid JSON") from exc

    def whoami(self) -> dict:
        return self._get("/")

    def product_id(self, store: str, id_in_store: str) -> int:
        af_store = STORE_MAP.get(store)
        if not af_store:
            raise ProviderError(f"Store {store} not supported by Appfigures integration")
        data = self._get(f"/products/{af_store}/{id_in_store}")
        if not isinstance(data, dict) or not data.get("id"):
            raise ProviderError("Appfigures product lookup returned no id")
        return int(data["id"])

    def daily(self, product_id: int, start: dt.date, end: dt.date) -> Dict[str, dict]:
        """{yyyy-mm-dd: {downloads, revenue}} worldwide."""
        data = self._get("/reports/estimates/", {"group_by": "date", "products": product_id,
                                                  "start_date": start.isoformat(), "end_date": end.isoformat()})
        return _flatten_date(data)

    def by_country(self, product_id: int, start: dt.date, end: dt.date) -> Dict[str, dict]:
        data = self._get("/reports/estimates/", {"group_by": "country", "products": product_id,
                                                  "start_date": start.isoformat(), "end_date": end.isoformat()})
        out = {}
        for iso, v in (data or {}).items():
            if isinstance(v, dict) and "downloads" in v:
                out[iso.lower()] = {"downloads": int(v.get("downloads") or 0), "revenue": _num(v.get("revenue")),
                                    "country": v.get("country", iso)}
        return out


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _flatten_date(data) -> Dict[str, dict]:
    out = {}
    for key, v in (data or {}).items():
        if isinstance(v, dict) and "downloads" in v:
            day = (v.get("date") or key)[:10]
            out[day] = {"downloads": int(v.get("downloads") or 0), "revenue": _num(v.get("revenue"))}
    return out


def _message(r: httpx.Response) -> str:
    try:
        j = r.json()
        return str(j.get("message") or j.get("additional") or j)[:200]
    except ValueError:
        return r.text[:200]
