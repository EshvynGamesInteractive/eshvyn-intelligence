"""Provider framework: every data source implements `Provider`.

Responsibilities handled here so individual providers stay small:
- rate limiting (token interval per provider)
- retry with exponential backoff on 429/5xx/network errors (never on 401/403: access controls are respected)
- request accounting + source attribution
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

import httpx


class ProviderError(Exception):
    pass


class AccessDenied(ProviderError):
    """Raised on 401/403. We never retry or work around access controls."""


@dataclass
class ProviderInfo:
    key: str
    name: str
    kind: str  # observed | licensed | first_party
    terms_url: str
    notes: str = ""
    requires_credentials: bool = False
    status: str = "active"  # active | awaiting_provider


@dataclass
class RateLimiter:
    per_second: float
    _last: float = field(default=0.0)

    def wait(self) -> None:
        if self.per_second <= 0:
            return
        gap = 1.0 / self.per_second
        now = time.monotonic()
        sleep_for = self._last + gap - now
        if sleep_for > 0:
            time.sleep(sleep_for)
        self._last = time.monotonic()


class Provider:
    info: ProviderInfo

    def __init__(self, client: Optional[httpx.Client] = None, per_second: float = 1.0,
                 user_agent: str = "EshvynIntelligence/0.1", max_retries: int = 3) -> None:
        self.client = client or httpx.Client(timeout=20.0, headers={"User-Agent": user_agent}, follow_redirects=True)
        self.limiter = RateLimiter(per_second)
        self.max_retries = max_retries
        self.requests_made = 0

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None) -> Any:
        delay = 1.0
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            self.limiter.wait()
            try:
                self.requests_made += 1
                resp = self.client.get(url, params=params)
            except httpx.HTTPError as exc:  # network error -> retry
                last_exc = exc
            else:
                if resp.status_code in (401, 403):
                    raise AccessDenied(f"{resp.status_code} from {url}")
                if resp.status_code == 404:
                    return None
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = ProviderError(f"{resp.status_code} from {url}")
                    retry_after = resp.headers.get("retry-after")
                    if retry_after and retry_after.isdigit():
                        delay = max(delay, float(retry_after))
                else:
                    resp.raise_for_status()
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise ProviderError(f"invalid JSON from {url}") from exc
            if attempt < self.max_retries:
                time.sleep(delay)
                delay *= 2
        raise ProviderError(str(last_exc))

    def health(self) -> Dict[str, Any]:
        return {"key": self.info.key, "status": self.info.status}
