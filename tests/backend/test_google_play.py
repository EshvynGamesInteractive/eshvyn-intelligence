import datetime as dt
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select, func

from app.models import App, AppSnapshot, Estimate, PlayListing, RankSnapshot, Review
from app.play_ingest import collect_play, refresh_play, search_play, upsert
from collectors.base import AccessDenied, ProviderError
from collectors.google_play import GooglePlayProvider

ROW = {"appId": "com.example.racer", "title": "Indie Racer", "developer": "Indie Studio",
       "developerId": "123", "genreId": "GAME_RACING", "genre": "Racing", "score": 4.3,
       "ratings": 1234, "installs": "100,000+", "minInstalls": 100000, "price": 0,
       "currency": "USD", "version": "1.2", "offersIAP": True, "description": "A racing game",
       "released": "Jan 02, 2024", "updated": 1735689600000}


class FakePlay:
    requests_made = 0

    def chart(self, *args):
        self.requests_made += 1
        return [ROW]

    def app(self, *args):
        self.requests_made += 1
        return ROW

    def search(self, *args):
        self.requests_made += 1
        return [ROW]

    def reviews(self, *args):
        self.requests_made += 1
        return [{"id": "review-1", "score": 5, "text": "Great", "date": "2026-11-26T00:00:00.000Z"}]


def collect(db, provider=None):
    return collect_play(db, countries=["pk"], categories=["GAME"], charts=["free"], provider=provider or FakePlay())


def test_play_charts_details_installs_and_idempotency(client, owner, db):
    assert collect(db).status == "succeeded"
    assert collect(db).status == "succeeded"
    assert db.scalar(select(func.count()).select_from(App)) == 1
    assert db.scalar(select(func.count()).select_from(RankSnapshot)) == 1
    assert db.scalar(select(func.count()).select_from(AppSnapshot)) == 1
    r = client.get("/api/charts?store=google_play&country=pk&category_id=GAME").json()
    assert r["meta"]["source"] == "google_play_public"
    a = r["data"][0]
    assert a["store"] == "google_play"
    assert a["play_installs"]["value"] == 100000
    assert a["play_installs"]["scope"] == "worldwide"
    assert a["downloads_lifetime"]["value"] is None
    assert client.get("/api/charts?store=ios&country=pk&category_id=GAME").json()["data"] == []
    assert client.get("/api/apps?store=ios").json()["meta"]["total"] == 0
    assert client.get("/api/apps?store=google_play").json()["meta"]["total"] == 1
    detail = client.get(f'/api/apps/{a["id"]}').json()
    assert detail["metrics"]["rating"]["source"] == "google_play_public"
    assert detail["metrics"]["has_iap"]["value"] is True
    assert client.get(f'/api/apps/{a["id"]}/estimates').json()["store"] == "google_play"
    assert client.get("/api/pakistan/games?store=google_play").json()["data"][0]["id"] == a["id"]
    csv = client.get("/api/apps/export?store=google_play").text
    assert "play_installs_global_lower_bound" in csv and "100000" in csv


def test_play_ratings_never_feed_apple_estimates(db):
    from app.ingest import compute_download_estimates
    upsert(db, ROW, "us", full=True)
    db.commit()
    compute_download_estimates(db)
    assert db.scalar(select(func.count()).select_from(Estimate)) == 0


def test_failed_collection_preserves_chart_and_stops_on_denial(db):
    collect(db)

    class Denied(FakePlay):
        def chart(self, *args):
            self.requests_made += 1
            raise AccessDenied("403")

    provider = Denied()
    j = collect_play(db, countries=["pk", "us"], provider=provider)
    assert j.status == "failed" and "403" in j.error
    assert provider.requests_made == 1
    assert db.scalar(select(func.count()).select_from(RankSnapshot)) == 1


def test_play_refresh_reviews_and_search(client, owner, db, monkeypatch):
    import app.play_ingest as pi
    monkeypatch.setattr(pi, "GooglePlayProvider", FakePlay)
    rows = client.get("/api/apps/live-search?q=racer&store=google_play").json()["data"]
    app_id = rows[0]["id"]
    for _ in range(2):
        response = client.post(f"/api/apps/{app_id}/refresh")
        assert response.status_code == 200
        assert response.json()["jobs"][0]["status"] == "succeeded"
    assert db.scalar(select(func.count()).select_from(Review)) == 1
    assert client.get(f"/api/apps/{app_id}/reviews").json()["meta"]["total"] == 1
    assert client.get("/api/apps?store=unknown").status_code == 422


def test_bridge_denial_and_empty_chart_fail_closed(monkeypatch):
    import collectors.google_play as gp
    monkeypatch.setattr(gp._limiter, "wait", lambda: None)
    monkeypatch.setattr(gp.subprocess, "run", lambda *a, **kw: SimpleNamespace(
        returncode=1, stdout=json.dumps({"error": "Denied", "status": 403, "requests": 1})))
    with pytest.raises(AccessDenied):
        GooglePlayProvider().app("com.example.racer")
    p = GooglePlayProvider()
    monkeypatch.setattr(p, "call", lambda *a, **kw: [])
    with pytest.raises(ProviderError, match="preserved"):
        p.chart("pk")


def test_play_install_filter_and_source_registry(client, owner, db):
    collect(db)
    assert client.get("/api/apps?store=google_play&min_installs=100000&sort=play_installs").json()["meta"]["total"] == 1
    assert client.get("/api/apps?store=google_play&min_installs=100001").json()["meta"]["total"] == 0
    sources = client.get("/api/admin/sources").json()
    assert next(s for s in sources if s["key"] == "google_play_public")["status"] == "active"
