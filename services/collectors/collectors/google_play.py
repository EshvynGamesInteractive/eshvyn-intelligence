"""Bounded, rate-limited adapter for public Google Play data via the npm parser."""
from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path

from collectors.base import AccessDenied, ProviderError, ProviderInfo, RateLimiter

_lock = threading.Lock()
_limiter = RateLimiter(1.0)


class GooglePlayProvider:
    info = ProviderInfo(
        "google_play_public", "Google Play public listings & charts", "observed",
        "https://play.google.com/about/play-terms/",
        "Free public storefront observations. Install brackets are worldwide lifetime lower bounds; "
        "country downloads, revenue and usage are unavailable. Parser may break when Google changes pages.")

    def __init__(self):
        self.requests_made = 0

    def call(self, action, **params):
        # Serialize public requests within this process; no retries on denied/rate-limited requests.
        with _lock:
            _limiter.wait()
            try:
                result = subprocess.run(
                    ["node", str(Path(__file__).with_name("google_play_bridge.mjs"))],
                    input=json.dumps({"action": action, **params}), text=True,
                    capture_output=True, timeout=90, check=False)
            except FileNotFoundError as exc:
                raise ProviderError("Google Play collector requires Node.js and npm install in the project root") from exc
            except subprocess.TimeoutExpired as exc:
                raise ProviderError("Google Play request timed out") from exc
        try:
            payload = json.loads(result.stdout)
        except ValueError as exc:
            raise ProviderError("Google Play parser could not start; run npm install in the project root") from exc
        self.requests_made += payload.get("requests", 0)
        if payload.get("error") or result.returncode:
            error = payload.get("error", "Google Play parser failed")
            if payload.get("status") in (401, 403):
                raise AccessDenied(error)
            raise ProviderError(error)
        return payload["data"]

    def chart(self, country, category="GAME", chart="free", limit=50):
        rows = self.call("list", country=country, category=category, chart=chart, num=min(limit, 100))
        if not isinstance(rows, list) or not rows:
            raise ProviderError("Google Play returned no chart rows; previous snapshot preserved")
        if any(not r.get("appId") or not r.get("title") for r in rows):
            raise ProviderError("Google Play chart format changed; previous snapshot preserved")
        return rows

    def app(self, app_id, country="us"):
        row = self.call("app", appId=app_id, country=country)
        if not row.get("appId") or not row.get("title"):
            raise ProviderError("Google Play listing format changed")
        return row

    def search(self, term, country="us", limit=20):
        return self.call("search", term=term, country=country, num=min(limit, 30))

    def developer(self, developer_id, country="us"):
        return self.call("developer", devId=developer_id, country=country, num=50)

    def reviews(self, app_id, country="us"):
        return self.call("reviews", appId=app_id, country=country, num=50)

    def suggest(self, term, country="us"):
        return self.call("suggest", term=term, country=country)

    def similar(self, app_id, country="us"):
        return self.call("similar", appId=app_id, country=country, num=20)
