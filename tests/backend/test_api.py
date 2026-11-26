import httpx
import pytest
import respx

from collectors.apple import AppleChartsProvider, normalize_lookup_result, normalize_review, normalize_rss_entry
from collectors.base import AccessDenied
from conftest import LOOKUP_FIXTURE, RSS_FIXTURE


# ------------------------------------------------------------------ collectors (pure normalisers)
def test_normalize_rss_entry_extracts_ids_and_publisher():
    e = normalize_rss_entry(RSS_FIXTURE["feed"]["entry"][0])
    assert e["external_id"] == "111" and e["publisher_external_id"] == "900"
    assert e["genre_id"] == "7004" and e["price"] == 0.0 and e["currency"] == "PKR"
    assert str(e["release_date"]) == "2024-01-02"


def test_normalize_lookup_marks_games_and_parses_size():
    r = normalize_lookup_result(LOOKUP_FIXTURE["results"][0])
    assert r["is_game"] is True and r["file_size_bytes"] == 123456 and r["rating_count"] == 1200


def test_normalize_review_skips_app_entry():
    assert normalize_review({"im:name": {"label": "app"}}) is None
    r = normalize_review({"im:rating": {"label": "4"}, "id": {"label": "9"}, "title": {"label": "t"},
                          "updated": {"label": "2026-11-20T01:02:03-07:00"}})
    assert r["rating"] == 4 and r["posted_at"].hour == 8


@respx.mock
def test_provider_retries_then_succeeds_and_respects_403():
    url = "https://itunes.apple.com/pk/rss/topfreeapplications/limit=100/genre=6014/json"
    route = respx.get(url).mock(side_effect=[httpx.Response(503), httpx.Response(200, json=RSS_FIXTURE)])
    p = AppleChartsProvider(per_second=0)
    p.get_json.__func__  # noqa: B018
    import collectors.base as base
    base.time.sleep = lambda s: None  # no real waiting in tests
    rows = p.fetch_chart("pk", "free", "6014")
    assert len(rows) == 2 and route.call_count == 2
    respx.get("https://itunes.apple.com/us/rss/topfreeapplications/limit=100/json").mock(return_value=httpx.Response(403))
    with pytest.raises(AccessDenied):
        p.fetch_chart("us", "free")


# ------------------------------------------------------------------ auth & permissions
def test_register_first_user_is_owner_and_me(client, owner):
    assert owner["role"] == "owner"
    assert client.get("/api/auth/me").json()["email"] == "owner@example.com"


def test_unauthenticated_is_rejected(client):
    assert client.get("/api/apps").status_code == 401


def test_login_wrong_password(client, owner):
    client.post("/api/auth/logout")
    r = client.post("/api/auth/login", json={"email": "owner@example.com", "password": "wrong-password"})
    assert r.status_code == 401


def test_member_cannot_access_admin(client, owner):
    client.post("/api/auth/team", json={"email": "m@example.com", "role": "member", "temporary_password": "temporary-pass1"})
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "m@example.com", "password": "temporary-pass1"}).status_code == 200
    assert client.get("/api/admin/stats").status_code == 403
    assert client.get("/api/apps").status_code == 200


def test_password_reset_invalidates_old_session(client, owner, db):
    from app.models import User
    from app.security import create_token
    user = db.query(User).first()
    token = create_token(user, purpose="reset", minutes=5)
    old_cookie = client.cookies.get("eshvyn_session")
    assert client.post("/api/auth/password-reset/confirm", json={"token": token, "password": "brand-new-pass-2"}).json()["ok"]
    client.cookies.set("eshvyn_session", old_cookie)
    assert client.get("/api/auth/me").status_code == 401


def test_api_key_auth(client, owner):
    key = client.post("/api/auth/api-keys", json={"name": "ci"}).json()["key"]
    client.post("/api/auth/logout")
    client.cookies.clear()
    assert client.get("/api/apps", headers={"Authorization": f"Bearer {key}"}).status_code == 200


# ------------------------------------------------------------------ data endpoints
def test_charts_and_pakistan_puzzle_filter(client, owner, seeded):
    r = client.get("/api/charts", params={"country": "pk", "category_id": "6014", "chart": "free"}).json()
    assert [a["name"] for a in r["data"]] == ["Ludo Battle", "Block Puzzle"]
    assert r["meta"]["provenance"] == "observed"
    pk = client.get("/api/pakistan/games", params={"exclude_puzzle": True}).json()
    assert [a["name"] for a in pk["data"]] == ["Ludo Battle"]
    pk_all = client.get("/api/pakistan/games", params={"exclude_puzzle": False}).json()
    assert len(pk_all["data"]) == 2


def test_explorer_filters_sort_pagination_and_or(client, owner, seeded):
    r = client.get("/api/apps", params={"min_rating": 4.3}).json()
    assert r["meta"]["total"] == 1 and r["data"][0]["name"] == "Ludo Battle"
    r = client.get("/api/apps", params={"exclude_genre_id": "7012", "is_game": True}).json()
    assert [a["name"] for a in r["data"]] == ["Ludo Battle"]
    r = client.get("/api/apps", params={"min_rating": 4.9, "max_reviews": 100, "match": "any"}).json()
    assert [a["name"] for a in r["data"]] == ["Block Puzzle"]
    r = client.get("/api/apps", params={"sort": "name", "order": "asc", "page_size": 1, "page": 2}).json()
    assert r["meta"]["total"] == 2 and r["data"][0]["name"] == "Ludo Battle"
    assert r["data"][0]["downloads_30d"]["provenance"] == "unavailable"


def test_exports(client, owner, seeded):
    csv_r = client.get("/api/apps/export", params={"format": "csv"})
    assert csv_r.status_code == 200 and "Ludo Battle" in csv_r.text and "Insufficient data" in csv_r.text
    x = client.get("/api/apps/export", params={"format": "xlsx"})
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_app_detail_publisher_and_estimates_unavailable(client, owner, seeded):
    app_id = client.get("/api/apps", params={"q": "ludo"}).json()["data"][0]["id"]
    d = client.get(f"/api/apps/{app_id}").json()
    assert d["metrics"]["rating"]["provenance"] == "observed"
    assert d["metrics"]["downloads_lifetime"]["provenance"] == "unavailable"   # estimates not computed yet
    assert d["chart_presence"][0]["best_rank"] == 1
    est = client.get(f"/api/apps/{app_id}/estimates").json()
    assert est["downloads"]["us"]["downloads_lifetime"]["value"] is None
    pub = client.get(f"/api/publishers/{d['publisher']['id']}").json()
    assert pub["summary"]["apps"] == 1 and pub["seller_name"] == "Lahore Games Pvt"
    hist = client.get(f"/api/apps/{app_id}/ranks", params={"country": "pk", "category_id": "6014"}).json()
    assert hist["data"][0]["rank"] == 1


def test_watchlist_crud_and_org_isolation(client, owner, seeded):
    wl = client.post("/api/watchlists", json={"name": "Competitors"}).json()
    app_id = client.get("/api/apps").json()["data"][0]["id"]
    assert client.post(f"/api/watchlists/{wl['id']}/apps/{app_id}").json()["ok"]
    assert len(client.get(f"/api/watchlists/{wl['id']}").json()["apps"]) == 1
    assert client.delete(f"/api/watchlists/{wl['id']}/apps/{app_id}").json()["ok"]
    assert client.get("/api/watchlists/9999").status_code == 404


def test_admin_stats_and_sources(client, owner, seeded):
    s = client.get("/api/admin/stats").json()
    assert s["tables"]["apps"] == 2 and s["completeness"]["apps_enriched_pct"] == 100.0
    keys = {x["key"]: x["status"] for x in client.get("/api/admin/sources").json()}
    assert keys["apple_itunes_rss"] == "active" and keys["google_play_licensed"] == "awaiting_provider"


def test_overview(client, owner, seeded):
    o = client.get("/api/overview").json()
    assert o["counts"]["apps"] == 2 and o["pk_top_free_games"][0]["name"] == "Ludo Battle"


def test_lookup_maps_games_primary_genre_to_subgenre():
    r = normalize_lookup_result({"trackId": 5, "primaryGenreId": 6014, "primaryGenreName": "Games",
                                 "genreIds": ["6014", "7012", "6016"], "genres": ["Games", "Puzzle", "Entertainment"]})
    assert r["genre_id"] == "7012" and r["genre"] == "Puzzle" and r["is_game"] is True


def test_chart_subgenre_is_authoritative_and_not_downgraded(db):
    from app.ingest import upsert_app_from_chart
    e = normalize_rss_entry(RSS_FIXTURE["feed"]["entry"][0]) | {"genre_id": "6014", "genre": "Games"}
    a = upsert_app_from_chart(db, e, chart_genre="7015")
    assert a.primary_genre_id == "7015" and a.primary_genre == "Simulation"
    a = upsert_app_from_chart(db, e, chart_genre="6014")
    assert a.primary_genre_id == "7015"


def test_scheduler_due_logic(db):
    import datetime as dt
    from app import scheduler
    from app.models import CollectionJob
    before = dt.datetime.now().replace(hour=8, minute=0)
    after = dt.datetime.now().replace(hour=10, minute=0)
    assert scheduler.is_due(db, before) is False          # not yet 09:15
    assert scheduler.is_due(db, after) is True            # past time, nothing run today
    db.add(CollectionJob(source_key="apple_itunes_rss", job_type="charts", params={"trigger": "manual"},
                         status="succeeded", started_at=dt.datetime.utcnow()))
    db.commit()
    assert scheduler.is_due(db, after) is True            # manual runs don't count
    db.add(CollectionJob(source_key="apple_itunes_rss", job_type="charts", params={"trigger": "scheduler"},
                         status="succeeded", started_at=dt.datetime.utcnow()))
    db.commit()
    assert scheduler.is_due(db, after) is False           # already ran today
    assert scheduler.next_run(before).hour == 9 and scheduler.next_run(after).date() > after.date()


def test_scheduler_status_in_admin_stats(client, owner):
    s = client.get("/api/admin/stats").json()["scheduler"]
    assert s["time"] == "09:15" and s["countries"] == ["us", "pk"] and s["enabled"] is False


def test_interrupted_scheduled_run_is_retried(db):
    import datetime as dt
    from app import scheduler
    from app.models import CollectionJob
    db.add(CollectionJob(source_key="apple_itunes_rss", job_type="charts", params={"trigger": "scheduler"},
                         status="running", started_at=dt.datetime.utcnow()))
    db.commit()
    assert scheduler.mark_orphaned_jobs(db) == 1
    assert scheduler.is_due(db, dt.datetime.now().replace(hour=10, minute=0)) is True



# ------------------------------------------------------------------ download estimates
def test_ratings_ratio_model():
    import datetime as dt
    from estimation import downloads as dl
    e = dl.lifetime(1200)
    assert (e.value, e.lower, e.upper) == (60000, 24000, 120000) and e.confidence == 0.3
    assert dl.lifetime(0) is None and dl.lifetime(None) is None
    d0 = dt.date(2026, 11, 1)
    assert dl.last_30_days([(d0, 1000), (d0 + dt.timedelta(days=3), 1100)]) is None      # < 7 days history
    m = dl.last_30_days([(d0, 1000), (d0 + dt.timedelta(days=10), 1100)])
    assert m.value == round(100 / 10 * 30 / 0.02)                                          # 15,000
    assert dl.last_30_days([(d0, 1000), (d0 + dt.timedelta(days=10), 900)]) is None       # reset -> no estimate


def test_estimates_job_api_sort_and_filter(client, owner, seeded):
    from app.ingest import compute_download_estimates
    job = compute_download_estimates(seeded, countries=("us",))
    assert job.status == "succeeded" and job.records_written == 2
    r = client.get("/api/apps", params={"sort": "downloads", "order": "desc"}).json()
    top = r["data"][0]
    assert top["name"] == "Ludo Battle"
    dlv = top["downloads_lifetime"]
    assert dlv["provenance"] == "estimated" and dlv["value"] == 60000 and dlv["lower"] < dlv["value"] < dlv["upper"]
    assert dlv["validation_status"] == "unvalidated" and dlv["model_version"].endswith(":v0")
    assert top["downloads_30d"]["value"] is None and "7+ days" in top["downloads_30d"]["reason"]
    assert client.get("/api/apps", params={"min_downloads": 10000}).json()["meta"]["total"] == 1
    csv_text = client.get("/api/apps/export", params={"format": "csv"}).text
    assert "est_downloads_lifetime_us" in csv_text and "60000" in csv_text
    d = client.get(f"/api/apps/{top['id']}").json()
    assert d["estimates_by_country"]["us"]["downloads_lifetime"]["value"] == 60000
    assert d["estimates_by_country"]["pk"]["downloads_lifetime"]["value"] is None


def test_lookup_other_storefront_only_adds_snapshot(db):
    from app.ingest import apply_lookup
    from app.models import AppSnapshot
    base = normalize_lookup_result(LOOKUP_FIXTURE["results"][0])
    app = apply_lookup(db, base, "us")
    pk = dict(base, rating_count=77, rating=3.9, name="Ludo Battle PK")
    apply_lookup(db, pk, "pk")
    db.commit()
    assert app.rating_count == 1200 and app.name == "Ludo Battle"            # US stays primary
    snaps = {s.country: s.rating_count for s in db.query(AppSnapshot).filter_by(app_id=app.id)}
    assert snaps == {"us": 1200, "pk": 77}


def test_fetch_button_endpoints(client, owner, monkeypatch):
    from app import scheduler
    from app.routers import collect
    calls = []
    monkeypatch.setattr(collect, "_run", lambda *args: calls.append(1))
    r = client.post("/api/collect/refresh")
    assert r.status_code == 200 and calls == [1]
    st = client.get("/api/collect/status").json()
    assert "running" in st and "step" in st
    scheduler.state["running"] = True
    try:
        assert client.post("/api/collect/refresh").status_code == 409
    finally:
        scheduler.state["running"] = False
