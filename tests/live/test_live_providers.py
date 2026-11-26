"""Live checks against real public stores. Run: ESHVYN_LIVE=1 .venv/bin/pytest -q tests/live
Skipped by default so the fixture suite stays deterministic and offline."""
import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("ESHVYN_LIVE") != "1", reason="set ESHVYN_LIVE=1 to hit real stores")


def test_apple_lookup_and_search():
    from collectors.apple import AppleLookupProvider
    p = AppleLookupProvider(per_second=1)
    assert p.lookup(["284882215"], "us")[0]["name"]          # Facebook
    assert len(p.search("ludo", "pk", limit=5)) > 0


def test_apple_chart():
    from collectors.apple import AppleChartsProvider
    rows = AppleChartsProvider(per_second=1).fetch_chart("pk", "free", "6014")
    assert len(rows) >= 50 and rows[0]["external_id"]


def test_google_play_app_search_chart():
    from collectors.google_play import GooglePlayProvider
    p = GooglePlayProvider()
    app = p.app("com.fingersoft.hillclimb", "pk")
    assert app["title"] and app.get("minInstalls")
    assert p.search("cricket", "pk", limit=5)
    assert len(p.chart("pk", "GAME", "free", 20)) >= 10


def test_steam_public():
    from collectors.steam import SteamProvider
    p = SteamProvider(per_second=1)
    assert any(r["appid"] == 413150 for r in p.search("stardew valley"))
    d = p.details(413150)
    assert d["name"] == "Stardew Valley" and d["recommendations"]
    assert p.current_players(413150) is not None
