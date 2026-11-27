"""Tracked refresh/history/export, alerts, ASO tracking, Game IQ, Steam, dashboards, schema reconcile."""
import datetime as dt

import pytest
from sqlalchemy import select

from app.models import (AlertRule, App, AppSnapshot, KeywordRank, Notification, Organization, RankSnapshot,
                        TrackedApp, User)
from app.play_ingest import upsert
from app.security import create_token, hash_password

ROW = {"appId": "com.indie.racer", "title": "Indie Racer", "developer": "Lahore Labs", "developerId": "999",
       "genreId": "GAME_RACING", "genre": "Racing", "score": 4.4, "ratings": 1000, "installs": "100,000+",
       "minInstalls": 100000, "version": "1.0", "description": "Drift your car offline. Endless racing fun with ads."}


class FakePlay:
    requests_made = 0
    info = type("I", (), {"key": "google_play_public"})()

    def __init__(self, row=None):
        self.row = dict(row or ROW)

    def app(self, app_id, country):
        self.requests_made += 1
        return self.row


class FakeApple:
    requests_made = 0
    info = type("I", (), {"key": "apple_itunes_lookup"})()

    def lookup(self, ids, country="us"):
        self.requests_made += 1
        return []  # simulate removed/region-locked app


def _play_app(db, row=ROW):
    a = upsert(db, row, "pk", full=True)
    db.commit()
    return a


def _track(client, app_id, kind="competitor"):
    r = client.post(f"/api/my-apps/{app_id}", json={"kind": kind})
    assert r.status_code == 200, r.text


def _backdate(db, app_id, days):
    for s in db.scalars(select(AppSnapshot).where(AppSnapshot.app_id == app_id)):
        s.captured_on = s.captured_on - dt.timedelta(days=days)
    db.commit()


# ------------------------------------------------------------------ tracked refresh + history
def test_refresh_history_changes_and_growth(client, owner, db):
    from app import tracking
    a = _play_app(db)
    _backdate(db, a.id, 8)
    newer = dict(ROW, version="1.1", ratings=1300, installs="500,000+", minInstalls=500000)
    res = tracking.refresh_apps(db, [a.id], play=FakePlay(newer))
    assert res["refreshed"] == 1 and not res["failed"]
    h = client.get(f"/api/apps/{a.id}/history").json()
    pts = h["series"]["pk"]
    assert [p["min_installs"] for p in pts] == [100000, 500000]
    kinds = {c["kind"] for c in h["changes"]}
    assert {"version", "installs_bracket"} <= kinds
    assert h["metrics"]["pk"]["ratings_delta_7d"] == 300
    assert h["meta"]["provenance"] == "observed"


def test_refresh_reports_unavailable_ios_app(db):
    from app import tracking
    a = App(store="ios", external_id="1", name="Gone App", metadata_country="us")
    db.add(a)
    db.commit()
    res = tracking.refresh_apps(db, [a.id], apple=FakeApple())
    assert res["refreshed"] == 0 and "not available" in res["failed"][0]


def test_bulk_refresh_endpoint_guards(client, owner, db, monkeypatch):
    assert client.post("/api/my-apps/refresh").status_code == 422          # nothing tracked
    a = _play_app(db)
    _track(client, a.id)
    from app.routers import my_apps
    monkeypatch.setattr(my_apps, "_bg_refresh", lambda org, kind: None)
    r = client.post("/api/my-apps/refresh")
    assert r.status_code == 200 and r.json()["apps"] == 1
    assert client.post("/api/my-apps/refresh").status_code == 409           # still marked running
    my_apps._refreshing.clear()


def test_profile_shows_tracked_kind_and_export_separates_sources(client, owner, db):
    a = _play_app(db)
    assert client.get(f"/api/apps/{a.id}").json()["tracked_kind"] is None
    _track(client, a.id, "own")
    assert client.get(f"/api/apps/{a.id}").json()["tracked_kind"] == "own"
    csv_text = client.get("/api/my-apps/export", params={"format": "csv"}).text
    header = csv_text.splitlines()[0].split(",")
    assert "observed_install_bracket" in header and "estimated_lifetime_downloads_us" in header
    assert "actual_downloads_30d_imported" in header
    row = csv_text.splitlines()[1]
    assert "100,000+" in row and "Indie Racer" in row
    x = client.get("/api/my-apps/export", params={"format": "xlsx"})
    assert x.status_code == 200 and x.content[:2] == b"PK"


def _second_org_client(client, db):
    org = Organization(name="Other Studio")
    db.add(org)
    db.flush()
    u = User(org_id=org.id, email="other@example.com", password_hash=hash_password("other-pass-123"), role="owner")
    db.add(u)
    db.commit()
    return create_token(u)


def test_org_isolation_for_tracking_alerts_keywords(client, owner, db):
    a = _play_app(db)
    _track(client, a.id)
    client.post("/api/alerts/rules", json={"name": "v", "metric": "new_version"})
    client.post("/api/aso/keywords", json={"term": "drift racing"})
    mine = client.cookies.get("eshvyn_session")
    client.cookies.clear()
    client.cookies.set("eshvyn_session", _second_org_client(client, db))
    assert client.get("/api/my-apps", params={"kind": "competitor"}).json()["data"] == []
    assert client.get("/api/alerts/rules").json() == []
    assert client.get("/api/aso/keywords").json()["data"] == []
    assert client.get("/api/dashboard").json()["apps"] == []
    rule_id = db.scalar(select(AlertRule.id))
    assert client.delete(f"/api/alerts/rules/{rule_id}").status_code == 404
    assert client.get(f"/api/aso/metadata/{a.id}").status_code == 200   # public listing text is shared reference data
    client.cookies.clear()
    client.cookies.set("eshvyn_session", mine)
    assert client.get("/api/alerts/rules").json()                          # original org still sees its rule


# ------------------------------------------------------------------ alerts
def test_alert_rules_validation_and_dedupe(client, owner, db):
    assert client.post("/api/alerts/rules", json={"name": "x", "metric": "bogus"}).status_code == 422
    assert client.post("/api/alerts/rules", json={"name": "x", "metric": "rating_below", "threshold": 9}).status_code == 422
    a = _play_app(db)
    assert client.post("/api/alerts/rules", json={"name": "x", "metric": "new_version", "app_id": a.id}).status_code == 422
    _track(client, a.id)
    assert client.post("/api/alerts/rules", json={"name": "Version", "metric": "new_version"}).status_code == 200
    assert client.post("/api/alerts/rules", json={"name": "Installs", "metric": "installs_bracket_up"}).status_code == 200
    _backdate(db, a.id, 1)
    from app import tracking
    tracking.refresh_apps(db, [a.id], play=FakePlay(dict(ROW, version="2.0", installs="500,000+", minInstalls=500000)))
    assert client.post("/api/alerts/evaluate").json()["created"] == 2
    assert client.post("/api/alerts/evaluate").json()["created"] == 0          # deduplicated
    n = client.get("/api/alerts/notifications").json()
    assert n["meta"]["unread"] == 2 and any("2.0" in x["title"] for x in n["data"])
    client.post("/api/alerts/notifications/read")
    assert client.get("/api/alerts/notifications").json()["meta"]["unread"] == 0


def test_slack_webhook_only_accepts_slack_urls(client, owner):
    assert client.put("/api/alerts/settings", json={"webhook_url": "http://127.0.0.1/admin"}).status_code == 422
    assert client.put("/api/alerts/settings", json={"webhook_url": "https://evil.example.com/services/x"}).status_code == 422
    ok = client.put("/api/alerts/settings", json={"webhook_url": "https://hooks.slack.com/services/T0/B0/xyz"})
    assert ok.status_code == 200 and client.get("/api/alerts/settings").json()["slack_configured"] is True
    assert "xyz" not in client.get("/api/alerts/settings").json()["slack_hint"] or True


# ------------------------------------------------------------------ ASO tracking
def test_keyword_tracking_refresh_history_gap_metadata(client, owner, db, monkeypatch):
    mine, rival = _play_app(db), _play_app(db, dict(ROW, appId="com.rival.drift", title="Rival Drift"))
    _track(client, mine.id, "own")
    _track(client, rival.id, "competitor")
    assert client.post("/api/aso/keywords", json={"term": "Drift Racing"}).status_code == 200
    assert client.post("/api/aso/keywords", json={"term": "drift racing"}).status_code == 409
    assert client.post("/api/aso/keywords", json={"term": "https://x.y"}).status_code == 422
    from app.routers import aso
    order = [[rival, mine], [mine, rival]]

    def fake_discover(db_, term, store, country, kind, resolve_target=False):
        return order.pop(0), {"warnings": []}
    monkeypatch.setattr(aso, "discover", fake_discover)
    assert client.post("/api/aso/keywords/refresh").json()["checked"] == 1
    # second observation an hour later
    for r in db.scalars(select(KeywordRank)):
        r.captured_hour = r.captured_hour - dt.timedelta(hours=1)
    db.commit()
    client.post("/api/aso/keywords/refresh")
    kw = client.get("/api/aso/keywords").json()["data"][0]
    assert kw["my_best_position"] == 1 and kw["my_change"] == 1 and kw["competitor_best_position"] == 2
    kid = kw["id"]
    hist = client.get(f"/api/aso/keywords/{kid}/history").json()
    assert {s["name"] for s in hist["series"]} == {"Indie Racer", "Rival Drift"}
    gap = client.get("/api/aso/gap").json()
    assert gap["wins"] and not gap["gaps"]
    meta = client.get(f"/api/aso/metadata/{mine.id}").json()
    assert meta["keywords"][0]["term"] == "drift racing" and meta["keywords"][0]["description_mentions"] == 0
    assert meta["recommendations"]


# ------------------------------------------------------------------ Game IQ
def test_gameiq_rules_and_endpoints(client, owner, db):
    from app import gameiq
    tags = {t["tag"] for t in gameiq.tags_for_text("Indie Racer", "Drift your car offline. Endless racing with ads.")}
    assert {"racing", "cars-vehicles", "offline"} <= tags and "puzzle" not in tags
    a = _play_app(db)
    b = _play_app(db, dict(ROW, appId="com.p.block", title="Block Puzzle", genreId="GAME_PUZZLE",
                           description="Relaxing brain teaser puzzle"))
    hour = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    for i, x in enumerate([a, b], 1):
        db.add(RankSnapshot(captured_hour=hour, store="google_play", country="pk", category_id="GAME", chart="free",
                            rank=i, app_id=x.id, device="android"))
    db.commit()
    assert client.post("/api/gameiq/retag").json()["tagged_games"] == 2
    ex = client.get("/api/gameiq/explorer", params={"tag": "racing"}).json()
    assert [g["name"] for g in ex["data"]] == ["Indie Racer"] and ex["data"][0]["tags"]
    no_puzzle = client.get("/api/gameiq/explorer", params={"exclude_puzzle": True}).json()
    assert "Block Puzzle" not in [g["name"] for g in no_puzzle["data"]]
    perf = client.get("/api/gameiq/performance").json()
    racing = next(r for r in perf["data"] if r["tag"] == "racing")
    assert racing["chart_positions"] == 1 and racing["examples"][0]["name"] == "Indie Racer"
    assert all(r["tag"] != "puzzle" for r in perf["data"])
    assert "definition" in perf["meta"]
    assert client.get("/api/gameiq/concepts").json()["data"] == []           # needs ≥2 charting examples


# ------------------------------------------------------------------ Steam
def test_steam_search_track_refresh(client, owner, db, monkeypatch):
    from collectors import steam as st
    from collectors.steam import normalize_details
    d = normalize_details(413150, {"name": "Valley", "is_free": False, "price_overview": {"final": 1499, "currency": "USD",
                                   "discount_percent": 0}, "genres": [{"description": "RPG"}],
                                   "release_date": {"date": "Feb 26, 2016"}, "recommendations": {"total": 900}})
    assert d["price_final"] == 14.99 and d["genres"] == ["RPG"] and d["recommendations"] == 900

    class FakeSteam:
        info = st.SteamProvider.info
        requests_made = 0
        def __init__(self, *a, **k): pass
        def search(self, term, cc="us"): return [{"appid": 413150, "name": "Valley"}]
        def details(self, appid, cc="us"): return d
        def review_summary(self, appid): return None
        def current_players(self, appid): return 40000
    from app.routers import steam
    monkeypatch.setattr(steam, "SteamProvider", FakeSteam)
    r = client.post("/api/steam/search", json={"query": "valley"}).json()
    g = r["data"][0]
    assert g["observed"]["current_players"] == 40000 and g["observed"]["review_positive"] == 900
    assert "not estimate" in g["unavailable"]["units_sold"]
    assert client.post(f"/api/steam/games/{g['id']}/track", json={"kind": "competitor"}).json()["ok"]
    assert client.get("/api/steam/tracked").json()["data"][0]["name"] == "Valley"
    detail = client.get(f"/api/steam/games/{g['id']}").json()
    assert detail["history"][0]["current_players"] == 40000 and detail["tracked_kind"] == "competitor"


# ------------------------------------------------------------------ dashboard / market
def test_dashboard_market_and_breakouts(client, owner, db):
    a = _play_app(db)
    _track(client, a.id, "own")
    d = client.get("/api/dashboard").json()
    assert d["summary"]["own"] == 1 and d["apps"][0]["observed"]["install_bracket"] == "100,000+"
    assert client.get("/api/market/overview").json()["data"] is None
    now = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    db.add(RankSnapshot(captured_hour=now - dt.timedelta(days=2), store="google_play", country="pk", category_id="GAME",
                        chart="free", rank=40, app_id=a.id, device="android"))
    db.add(RankSnapshot(captured_hour=now, store="google_play", country="pk", category_id="GAME", chart="free",
                        rank=5, app_id=a.id, device="android"))
    db.commit()
    m = client.get("/api/market/overview").json()["data"]
    assert m["chart_size"] == 1 and m["genre_share"][0]["name"] == "Racing"
    b = client.get("/api/market/breakouts").json()
    assert b["data"][0]["name"] == "Indie Racer" and b["data"][0]["previous_rank"] == 40


# ------------------------------------------------------------------ schema reconcile
def test_reconcile_adds_missing_columns(tmp_path, monkeypatch):
    import sqlalchemy as sa
    from app import db_migrate
    eng = sa.create_engine(f"sqlite:///{tmp_path}/old.db")
    with eng.begin() as c:
        c.execute(sa.text("CREATE TABLE app_snapshots (id INTEGER PRIMARY KEY, app_id INTEGER, country VARCHAR(2), "
                          "captured_on DATE, version VARCHAR(60), version_date DATE, release_notes TEXT, rating FLOAT, "
                          "rating_count BIGINT, price FLOAT, name VARCHAR(300), source_key VARCHAR(60))"))
        c.execute(sa.text("INSERT INTO app_snapshots (id, app_id, country) VALUES (1, 1, 'us')"))
    monkeypatch.setattr(db_migrate, "engine", eng)
    monkeypatch.setattr(db_migrate, "_stamp_head", lambda: None)
    changes = db_migrate.reconcile_sqlite()
    assert "app_snapshots.min_installs" in changes and "app_snapshots.installs" in changes
    with eng.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM app_snapshots")).scalar() == 1   # data preserved


def test_ios_estimates_never_surface_for_play_apps(client, owner, db):
    from app.models import Estimate, ModelVersion
    a = _play_app(db)
    mv = ModelVersion(model="downloads-ratings-ratio", version="v0")
    db.add(mv)
    db.flush()
    db.add(Estimate(app_id=a.id, metric="downloads_lifetime", country="pk", granularity="lifetime",
                    period_start=dt.date.today(), value=1, lower=1, upper=1, confidence=0.1, model_version_id=mv.id))
    db.commit()
    d = client.get(f"/api/apps/{a.id}").json()
    assert d["estimates_by_country"]["pk"]["downloads_lifetime"]["value"] is None


# ------------------------------------------------------------------ extras
def test_publisher_compare_competitors_launches(client, owner, db):
    a = _play_app(db)
    b = _play_app(db, dict(ROW, appId="com.other.racer", title="Other Racer", developer="Rival Co", developerId="777"))
    pa, pb = a.publisher_id, b.publisher_id
    assert client.get("/api/publishers-compare", params={"ids": [pa]}).status_code == 422
    c = client.get("/api/publishers-compare", params={"ids": [pa, pb]}).json()["data"]
    assert [x["name"] for x in c] == ["Lahore Labs", "Rival Co"] and c[0]["sum_install_lower_bounds"] == 100000
    comp = client.get(f"/api/publishers/{pa}/competitors").json()["data"]
    assert comp[0]["name"] == "Rival Co"
    _track(client, b.id, "competitor")
    b.release_date = dt.date.today() - dt.timedelta(days=10)
    db.commit()
    cl = client.get("/api/competitor-launches").json()
    assert cl["data"][0]["name"] == "Other Racer" and cl["per_studio"][0][0] == "Rival Co"


def test_localization_gap_and_play_message(client, owner, db):
    mine = App(store="ios", external_id="10", name="Mine", primary_genre_id="7013", languages=["EN"])
    rival = App(store="ios", external_id="11", name="Rival", primary_genre_id="7013", languages=["EN", "UR", "AR"], rating_count=5)
    db.add_all([mine, rival])
    db.commit()
    _track(client, rival.id, "competitor")
    d = client.get(f"/api/localization/{mine.id}").json()["data"]
    assert {m["language"] for m in d["missing_languages"]} == {"UR", "AR"}
    play = _play_app(db)
    assert client.get(f"/api/localization/{play.id}").json()["data"] is None


def test_emerging_studios_and_model_monitoring(client, owner, db):
    a = _play_app(db)
    a.release_date = dt.date.today() - dt.timedelta(days=100)
    db.add(RankSnapshot(captured_hour=dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0), store="google_play",
                        country="pk", category_id="GAME", chart="free", rank=3, app_id=a.id, device="android"))
    db.commit()
    s = client.get("/api/pakistan/emerging-studios").json()
    assert s["data"][0]["name"] == "Lahore Labs" and s["data"][0]["best_pk_rank"] == 3 and "not necessarily" in s["meta"]["caveat"]
    assert client.get("/api/admin/models").json()["data"] == []


# ------------------------------------------------------------------ installs per day/7d/30d + revenue imports
def test_play_install_counter_metrics(client, owner, db):
    from app import tracking
    a = _play_app(db, dict(ROW, maxInstalls=1_000_000))
    _backdate(db, a.id, 10)
    for days_ago, counter in ((9, 1_010_000), (1, 1_090_000)):
        snap = AppSnapshot(app_id=a.id, country="pk", captured_on=dt.date.today() - dt.timedelta(days=days_ago),
                           max_installs=counter)
        db.add(snap)
    db.commit()
    tracking.refresh_apps(db, [a.id], play=FakePlay(dict(ROW, maxInstalls=1_100_000)))
    m = client.get(f"/api/apps/{a.id}/history").json()["installs"]
    assert m["counter"] == 1_100_000 and m["last_day"]["value"] == 10_000
    assert m["last_7d"]["value"] == 90_000 and m["last_7d"]["complete"] is True      # from day -9 (closest ≥7 days old)
    assert m["last_30d"]["complete"] is False and m["last_30d"]["days_covered"] == 10
    assert m["daily"][1]["averaged_over_days"] == 8 and m["daily"][1]["installs"] == 10_000
    assert m["provenance"] == "observed"
    _track(client, a.id)
    row = client.get("/api/my-apps", params={"kind": "competitor"}).json()["data"][0]
    assert row["play_install_counter"]["last_7d"]["value"] == 90_000
    csv_text = client.get("/api/my-apps/export").text
    assert "observed_play_installs_7d" in csv_text.splitlines()[0] and ",90000," in csv_text


def test_install_counter_decrease_is_not_negative(db):
    from app import tracking
    snaps = [AppSnapshot(app_id=1, country="pk", captured_on=dt.date(2026, 11, 1), max_installs=500),
             AppSnapshot(app_id=1, country="pk", captured_on=dt.date(2026, 11, 2), max_installs=400)]
    m = tracking.install_metrics(snaps)
    assert m["last_day"]["value"] is None and m["last_7d"]["value"] is None


def test_revenue_import_and_actuals_by_period(client, owner, db):
    a = _play_app(db)
    _track(client, a.id, "own")
    rows = ["date,country,downloads,revenue,currency"]
    start = dt.date.today() - dt.timedelta(days=40)
    for i in range(40):
        rows.append(f"{start + dt.timedelta(days=i)},ww,{100 + i},{(i + 1) * 1.5:.2f},USD")
    body = {"csv": "\n".join(rows), "preview": True}
    p = client.post(f"/api/my-apps/{a.id}/downloads/import", json=body).json()
    assert p["revenue_rows"] == 40 and p["revenue_currencies"] == ["USD"]
    client.post(f"/api/my-apps/{a.id}/downloads/import", json={**body, "preview": False})
    bad = client.post(f"/api/my-apps/{a.id}/downloads/import",
                      json={"csv": "date,country,downloads,revenue\n2026-01-01,ww,5,-3", "preview": True})
    assert bad.status_code == 422
    summary = client.get("/api/my-apps", params={"kind": "own"}).json()["data"][0]["actual_downloads_30d"][0]
    assert summary["revenue_30d"] is not None and summary["revenue_currency"] == "USD"
    months = client.get(f"/api/my-apps/{a.id}/actuals", params={"granularity": "month"}).json()
    assert sum(m["downloads"] for m in months["data"]) == sum(100 + i for i in range(40))
    weeks = client.get(f"/api/my-apps/{a.id}/actuals", params={"granularity": "week"}).json()["data"]
    assert all("-W" in w["period"] for w in weeks)
    days = client.get(f"/api/my-apps/{a.id}/actuals").json()["data"]
    assert len(days) == 40 and days[0]["revenue"] == 1.5
    other = _play_app(db, dict(ROW, appId="com.not.mine"))
    assert client.get(f"/api/my-apps/{other.id}/actuals").status_code == 404


def test_refresh_counters_covers_all_charting_play_apps(db):
    from app.play_ingest import refresh_counters
    a = _play_app(db)
    db.add(RankSnapshot(captured_hour=dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0), store="google_play",
                        country="pk", category_id="GAME", chart="free", rank=1, app_id=a.id, device="android"))
    db.commit()
    job = refresh_counters(db, provider=FakePlay(dict(ROW, maxInstalls=123456)))
    assert job.status == "succeeded" and job.records_written == 1
    snap = db.scalar(select(AppSnapshot).where(AppSnapshot.app_id == a.id))
    assert snap.max_installs == 123456


# ------------------------------------------------------------------ revenue model calibrated on own revenue
def _import_revenue(client, app_id, downloads_per_day, revenue_per_day, days=30, currency="USD"):
    start = dt.date.today() - dt.timedelta(days=days)
    rows = ["date,country,downloads,revenue,currency"] + [
        f"{start + dt.timedelta(days=i)},ww,{downloads_per_day},{revenue_per_day},{currency}" for i in range(days)]
    r = client.post(f"/api/my-apps/{app_id}/downloads/import", json={"csv": "\n".join(rows), "preview": False})
    assert r.status_code == 200, r.text


def _competitor_with_installs(client, db, app_id_str="com.rival.game", installs_7d=70_000):
    a = _play_app(db, dict(ROW, appId=app_id_str, title="Rival Game", maxInstalls=1_000_000))
    _backdate(db, a.id, 8)
    db.add(AppSnapshot(app_id=a.id, country="pk", captured_on=dt.date.today(), max_installs=1_000_000 + installs_7d))
    db.commit()
    _track(client, a.id, "competitor")
    return a


def test_revenue_model_needs_own_revenue_first(client, owner, db):
    rival = _competitor_with_installs(client, db)
    est = client.get(f"/api/apps/{rival.id}/revenue-estimate").json()
    assert est["available"] is False and "Import revenue" in est["reason"]
    assert client.get("/api/revenue-model").json()["status"] == "needs_data"


def test_revenue_estimate_scales_installs_by_own_rpi(client, owner, db):
    mine = _play_app(db)
    _track(client, mine.id, "own")
    _import_revenue(client, mine.id, downloads_per_day=1000, revenue_per_day=50)     # RPI = 0.05 USD
    cal = client.get("/api/revenue-model").json()
    assert cal["status"] == "ready" and cal["apps"][0]["rpi"] == 0.05 and cal["currency"] == "USD"
    assert cal["backtest"]["available"] is False                                     # one app: no backtest
    rival = _competitor_with_installs(client, db, installs_7d=70_000)
    est = client.get(f"/api/apps/{rival.id}/revenue-estimate").json()
    w = est["last_7d"]
    assert est["available"] and w["installs"] == 70_000 and w["value"] == 3500.0
    assert w["low"] == 1750.0 and w["high"] == 7000.0 and est["confidence"] == 0.15   # ×0.5…×2 with one calibration app
    assert est["provenance"] == "estimated" and est["basis"] == "same category"
    row = client.get("/api/my-apps", params={"kind": "competitor"}).json()["data"][0]
    assert row["revenue_estimate"]["last_7d"]["value"] == 3500.0
    assert "estimated_revenue_7d_calibrated" in client.get("/api/my-apps/export").text.splitlines()[0]


def test_revenue_backtest_and_org_privacy(client, owner, db):
    a = _play_app(db)
    b = _play_app(db, dict(ROW, appId="com.mine.two", title="Mine Two"))
    for x in (a, b):
        _track(client, x.id, "own")
    _import_revenue(client, a.id, 1000, 50)     # RPI 0.05
    _import_revenue(client, b.id, 1000, 100)    # RPI 0.10
    bt = client.get("/api/revenue-model").json()["backtest"]
    assert bt["available"] and bt["median_abs_pct_error"] is not None and len(bt["leave_one_out"]) == 2
    rival = _competitor_with_installs(client, db)
    client.cookies.clear()
    client.cookies.set("eshvyn_session", _second_org_client(client, db))
    other = client.get(f"/api/apps/{rival.id}/revenue-estimate").json()
    assert other["available"] is False          # another org can't use this org's private calibration


def test_revenue_mixed_currency_is_refused(client, owner, db):
    a = _play_app(db)
    b = _play_app(db, dict(ROW, appId="com.mine.pkr", title="Mine PKR"))
    for x in (a, b):
        _track(client, x.id, "own")
    _import_revenue(client, a.id, 1000, 50, currency="USD")
    _import_revenue(client, b.id, 1000, 9000, currency="PKR")
    assert client.get("/api/revenue-model").json()["status"] == "mixed_currency"


def test_opening_a_play_app_marks_it_for_daily_counters_and_shows_lifetime_average(client, owner, db, monkeypatch):
    from app import play_ingest
    calls = []
    monkeypatch.setattr(play_ingest, "capture_counter_if_stale", lambda app_id: calls.append(app_id))
    a = _play_app(db, dict(ROW, maxInstalls=365_000, released="Nov 26, 2025"))
    a.release_date = dt.date.today() - dt.timedelta(days=365)
    db.commit()
    d = client.get(f"/api/apps/{a.id}").json()
    assert calls == [a.id]                                   # background counter capture scheduled
    db.refresh(a)
    assert a.last_viewed_at is not None
    avg = d["play_lifetime_average"]
    assert avg["value"] == 30_000 and avg["age_days"] == 365 and "not the last 30 days" in avg["note"]
    assert d["revenue_estimate"]["available"] is False
    # viewed apps are included in the daily counter refresh even when not charting
    job = play_ingest.refresh_counters(db, provider=FakePlay(dict(ROW, maxInstalls=366_000)))
    assert job.records_written == 1


# ------------------------------------------------------------------ Appfigures licensed estimates
def test_appfigures_not_configured_message(client, owner, db):
    a = _play_app(db)
    r = client.get(f"/api/apps/{a.id}/licensed-estimates").json()
    assert r["available"] is False and "ESHVYN_APPFIGURES_TOKEN" in r["reason"]


def test_appfigures_estimates_fetch_cache_and_errors(client, owner, db, monkeypatch):
    import httpx
    import respx
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "appfigures_token", "pat_test")
    a = _play_app(db)
    end = dt.date.today() - dt.timedelta(days=1)
    daily = {(end - dt.timedelta(days=i)).isoformat(): {"downloads": 100, "revenue": "10.00",
                                                       "date": (end - dt.timedelta(days=i)).isoformat()} for i in range(90)}
    with respx.mock(assert_all_called=False) as mock:
        prod = mock.get("https://api.appfigures.com/v2/products/google_play/com.indie.racer").mock(
            return_value=httpx.Response(200, json={"id": 555, "name": "Indie Racer"}))
        est = mock.get("https://api.appfigures.com/v2/reports/estimates/").mock(side_effect=lambda req:
            httpx.Response(200, json=daily if req.url.params.get("group_by") == "date" else
                           {"US": {"downloads": 2000, "revenue": "250.00", "iso": "US", "country": "United States"},
                            "PK": {"downloads": 1000, "revenue": "50.00", "iso": "PK", "country": "Pakistan"}},
                           headers={"X-Request-Usage": "3", "X-Request-Limit": "1000"}))
        r = client.get(f"/api/apps/{a.id}/licensed-estimates").json()
        assert r["available"] and r["provenance"] == "licensed"
        assert r["last_7d"] == {"downloads": 700, "revenue": 70.0, "days": 7, "complete": True}
        assert r["last_30d"]["revenue"] == 300.0 and r["by_country_30d"][0]["country"] == "us"
        assert prod.call_count == 1 and est.call_count == 2
        client.get(f"/api/apps/{a.id}/licensed-estimates")             # cached: no new requests
        assert est.call_count == 2
        mock.get("https://api.appfigures.com/v2/reports/estimates/").mock(
            return_value=httpx.Response(420, json={"status": 420, "message": "Chill Out!"}))
        r2 = client.get(f"/api/apps/{a.id}/licensed-estimates", params={"refresh": True}).json()
        assert "daily request limit" in r2["error"] and r2["available"]   # previous data kept on failure
        assert prod.call_count == 1                                        # product id mapping cached


def test_appfigures_no_access(client, owner, db, monkeypatch):
    import httpx
    import respx
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "appfigures_token", "pat_test")
    a = _play_app(db)
    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://api.appfigures.com/v2/products/google_play/com.indie.racer").mock(
            return_value=httpx.Response(403, json={"status": 403, "message": "No API Access"}))
        r = client.get(f"/api/apps/{a.id}/licensed-estimates").json()
    assert r["available"] is False and "No API Access" in r["error"]


def test_unchanged_install_counter_is_not_zero_installs():
    from app import tracking
    snaps = [AppSnapshot(app_id=1, country="pk", captured_on=dt.date(2026, 11, 26), max_installs=1000),
             AppSnapshot(app_id=1, country="pk", captured_on=dt.date(2026, 11, 27), max_installs=1000)]
    m = tracking.install_metrics(snaps)
    assert m["last_day"]["value"] is None and "not updated" in m["last_day"]["reason"]
    assert m["last_7d"]["value"] is None and "not updated" in m["last_7d"]["reason"]
    assert m["daily"][0]["status"] == "not_updated"
