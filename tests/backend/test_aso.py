"""Tests for ASO Intelligence: research difficulty, visibility, visual audit, and bug fixes."""
from __future__ import annotations

from app.models import App, KeywordRank, TrackedApp, TrackedKeyword


def test_aso_visibility_visual_audit_and_difficulty(client, owner, db, monkeypatch):
    mine = App(store="ios", external_id="1001", name="My Puzzle Game", primary_genre="Puzzle",
               primary_genre_id="6014", rating_count=500, icon_url="https://example.com/icon.png",
               screenshots=["s1.png", "s2.png"])
    comp = App(store="ios", external_id="1002", name="Top Puzzle Leader", primary_genre="Puzzle",
               primary_genre_id="6014", rating_count=200000, icon_url="https://example.com/icon2.png",
               screenshots=["a.png", "b.png", "c.png", "d.png", "e.png", "f.png"])
    db.add_all([mine, comp])
    db.commit()
    db.refresh(mine)
    db.refresh(comp)

    db.add_all([
        TrackedApp(org_id=owner["org_id"], app_id=mine.id, kind="own", added_by=owner["id"]),
        TrackedApp(org_id=owner["org_id"], app_id=comp.id, kind="competitor", added_by=owner["id"]),
        TrackedKeyword(org_id=owner["org_id"], term="puzzle", store="ios", country="us", created_by=owner["id"]),
    ])
    import datetime as dt
    hr = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    db.add_all([
        KeywordRank(term="puzzle", store="ios", country="us", captured_hour=hr, app_id=comp.id, position=1),
        KeywordRank(term="puzzle", store="ios", country="us", captured_hour=hr, app_id=mine.id, position=5),
    ])
    db.commit()

    # Organic Visibility
    vis = client.get("/api/aso/visibility").json()
    assert len(vis["data"]) == 2
    assert vis["data"][0]["app_id"] == comp.id
    assert vis["data"][0]["visibility_score"] == 100.0
    assert vis["data"][1]["app_id"] == mine.id
    assert vis["data"][1]["visibility_score"] == 80.0

    # Visual Audit
    va = client.get(f"/api/aso/visual-audit/{mine.id}").json()
    assert va["icon_present"] is True
    assert va["screenshot_count"] == 2
    assert va["category_median_screenshots"] == 6
    assert any("2 screenshots" in r for r in va["recommendations"])

    # Competition Difficulty on /aso/research
    from app.routers import aso as aso_router
    monkeypatch.setattr(aso_router, "run_keyword", lambda db, term, store, country: ([comp, mine], {"warnings": []}))
    res = client.post("/api/aso/research", json={"term": "puzzle", "store": "ios", "country": "us"}).json()
    assert res["difficulty"]["score"] is not None
    assert res["difficulty"]["title_match_pct"] == 100.0
    assert len(res["suggestions"]) > 0

    # Regression test: similar endpoint with partial brief dict missing 'has_iap'
    play_app = App(store="google_play", external_id="com.test.play", name="Play Test", has_iap=True)
    db.add(play_app)
    db.commit()
    db.refresh(play_app)
    from collectors.google_play import GooglePlayProvider
    from app import store_details
    monkeypatch.setattr(GooglePlayProvider, "similar", lambda self, aid, cc: [{"appId": "com.other.play", "title": "Other"}])
    monkeypatch.setattr(store_details, "play_briefs", lambda ids, cc: {"com.other.play": {"contains_ads": True}})
    sim = client.post(f"/api/aso/similar/{play_app.id}").json()
    assert sim["data"][0]["contains_ads"] is True
