"""Tests for AppGazers public report parser, cache, and API integration."""
from __future__ import annotations

import httpx

from app import appgazers
from app.models import App


SAMPLE_HTML = """
<html><body>
<p class="report-asof" data-testid="report-asof">
  <span>Estimates: <strong>recorded period: Oct 27 – Nov 26, 2026</strong></span>
  <span>Updated <strong><time datetime="2026-11-26">Nov 26, 2026</time></strong></span>
</p>
<dl class="report-figures" aria-label="Estimates and store data">
  <div class="report-figure"><dt>Est. revenue, <!-- -->Oct 27 – Nov 26, 2026</dt><dd>$16M – $99.9M<small>Gross in-app spend, 80% band</small></dd></div>
  <div class="report-figure"><dt>Est. downloads, <!-- -->Oct 27 – Nov 26, 2026</dt><dd>7.8M – 31.5M<small>Worldwide, 80% band</small></dd></div>
</dl>
</body></html>
"""


def test_parse_band_variants():
    r1 = appgazers.parse_band("$16M – $99.9M")
    assert r1["status"] == "estimated"
    assert r1["low"] == 16_000_000.0
    assert r1["high"] == 99_900_000.0
    assert r1["display"] == "$16M – $99.9M"

    r2 = appgazers.parse_band("$41.3K – $197.7K")
    assert r2["status"] == "estimated"
    assert r2["low"] == 41_300.0
    assert r2["high"] == 197_700.0

    r3 = appgazers.parse_band("&lt; $5K")
    assert r3["status"] == "below_floor"
    assert r3["low"] == 0.0
    assert r3["high"] == 5_000.0

    r4 = appgazers.parse_band("Not estimated")
    assert r4["status"] == "not_estimated"
    assert r4["low"] is None


def test_parse_report_extracts_figures():
    parsed = appgazers.parse_report(SAMPLE_HTML, source_url="https://appgazers.com/reports/apps/android-com.spotify.music")
    assert parsed["status"] == "estimated"
    assert parsed["period_label"] == "Oct 27 – Nov 26, 2026"
    assert parsed["updated_on"] == "2026-11-26"
    assert parsed["revenue_low"] == 16_000_000.0
    assert parsed["revenue_high"] == 99_900_000.0
    assert parsed["downloads_low"] == 7_800_000.0
    assert parsed["downloads_high"] == 31_500_000.0


def test_get_or_fetch_caches_and_populates_endpoints(client, owner, db, monkeypatch):
    app = App(store="google_play", external_id="com.spotify.music", name="Spotify", primary_genre="Music & Audio")
    db.add(app)
    db.commit()
    db.refresh(app)

    calls = {"n": 0}

    def fake_get(url, **kwargs):
        calls["n"] += 1
        return httpx.Response(200, text=SAMPLE_HTML, request=httpx.Request("GET", url))

    monkeypatch.setattr(appgazers.httpx, "get", fake_get)

    d = client.get(f"/api/apps/{app.id}").json()
    assert calls["n"] == 1
    assert d["appgazers_estimate"]["available"] is True
    assert d["appgazers_estimate"]["revenue_display"] == "$16M – $99.9M"
    assert d["revenue_30d"]["provenance"] == "estimated"
    assert d["revenue_30d"]["display"] == "$16M – $99.9M"

    # Second call uses 24h DB cache without hitting network again
    d2 = client.get(f"/api/apps/{app.id}").json()
    assert calls["n"] == 1
    assert d2["appgazers_estimate"]["revenue_display"] == "$16M – $99.9M"

    # Explorer list and CSV export also reflect the cached revenue_30d
    lst = client.get("/api/apps", params={"q": "Spotify"}).json()
    assert lst["data"][0]["revenue_30d"]["display"] == "$16M – $99.9M"
    csv_text = client.get("/api/apps/export", params={"q": "Spotify"}).text
    assert "$16M – $99.9M" in csv_text
