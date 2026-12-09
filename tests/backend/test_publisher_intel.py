"""Publisher Intelligence: revenue, growth, market share, countries, metrics, advertising match (offline)."""
import datetime as dt

from app.models import App, AppgazersEstimate, AppSnapshot, Publisher, PublisherAdActivity, RankSnapshot
from app.routers import publisher_intel as pi


def _seed(db):
    today = dt.date.today()
    now = dt.datetime.combine(today, dt.time(9))
    prev = now - dt.timedelta(hours=20)
    p1 = Publisher(store="google_play", external_id="d1", name="Big Studio", country="SG", country_source="google_play_legal_address")
    p2 = Publisher(store="google_play", external_id="d2", name="Small Studio")
    db.add_all([p1, p2])
    db.flush()
    apps = []
    for i, (pub, name, game) in enumerate([(p1, "A1", True), (p1, "A2", True), (p2, "B1", True), (p2, "Utility", False)], 1):
        a = App(store="google_play", external_id=f"com.x.{i}", name=name, publisher_id=pub.id, is_game=game,
                primary_genre="Casual" if game else "Tools", release_date=today - dt.timedelta(days=30 * i))
        db.add(a)
        db.flush()
        apps.append(a)
    # latest run: A1 #1 free, A2 #2 free, B1 #3 free, Utility #1 grossing; previous run: B1 missing
    for a, rank, chart in [(apps[0], 1, "free"), (apps[1], 2, "free"), (apps[2], 3, "free"), (apps[3], 1, "grossing")]:
        db.add(RankSnapshot(store="google_play", country="pk", category_id="GAME", chart=chart, captured_hour=now, rank=rank,
                            app_id=a.id, device="android", source_key="t"))
    for a, rank in [(apps[0], 2), (apps[1], 1)]:
        db.add(RankSnapshot(store="google_play", country="pk", category_id="GAME", chart="free", captured_hour=prev, rank=rank,
                            app_id=a.id, device="android", source_key="t"))
    db.add_all([AppgazersEstimate(app_id=apps[0].id, status="estimated", revenue_mid=600, downloads_mid=300),
                AppgazersEstimate(app_id=apps[1].id, status="estimated", revenue_mid=200, downloads_mid=100),
                AppgazersEstimate(app_id=apps[2].id, status="estimated", revenue_mid=200, downloads_mid=400)])
    for a, v0, v1 in [(apps[0], 1000, 3000), (apps[2], 500, 600)]:
        db.add(AppSnapshot(app_id=a.id, country="pk", captured_on=today - dt.timedelta(days=1), max_installs=v0, source_key="t"))
        db.add(AppSnapshot(app_id=a.id, country="pk", captured_on=today, max_installs=v1, source_key="t"))
    db.commit()
    return p1, p2, apps


def test_publisher_revenue_ranking_and_games_filter(client, owner, db):
    p1, p2, _ = _seed(db)
    r = client.get("/api/publisher-intel/revenue?store=google_play&country=pk").json()
    top = r["publishers"][0]
    assert top["publisher"]["name"] == "Big Studio" and top["revenue"] == 800 and round(top["share"], 2) == 0.8
    assert r["summary"]["apps"] == 4 and r["summary"]["apps_estimated"] == 3
    g = client.get("/api/publisher-intel/revenue?store=google_play&country=pk&games_only=true").json()
    assert g["summary"]["apps"] == 3


def test_publisher_growth_counters_and_positions(client, owner, db):
    _seed(db)
    r = client.get("/api/publisher-intel/growth?store=google_play&country=pk&games_only=true").json()
    by = {x["publisher"]["name"]: x for x in r["publishers"]}
    assert by["Big Studio"]["per_day"] == 2000 and by["Big Studio"]["positions_change"] == 0
    assert by["Small Studio"]["per_day"] == 100 and by["Small Studio"]["positions_change"] == 1
    assert r["summary"]["gaining_positions"] == 1


def test_publisher_market_share_rank_weighted(client, owner, db):
    _seed(db)
    r = client.get("/api/publisher-intel/market-share?store=google_play&country=pk&chart=free").json()
    by = {x["publisher"]["name"]: x for x in r["publishers"]}
    w_big, w_small = 1 + 1 / 2, 1 / 3
    assert round(by["Big Studio"]["weighted_share"], 4) == round(w_big / (w_big + w_small), 4)
    assert by["Big Studio"]["positions"] == 2 and by["Big Studio"]["best_rank"] == 1
    assert round(by["Small Studio"]["revenue_share"], 2) == 0.2


def test_publisher_countries_chart_ownership(client, owner, db):
    _seed(db)
    r = client.get("/api/publisher-intel/countries?country=pk").json()
    assert r["countries"][0]["country"] == "SG" and r["summary"]["unknown"] == 1
    share = {x["country"]: x for x in r["chart_share"]}
    assert share["SG"]["positions"] == 2 and share["??"]["positions"] == 2


def test_publisher_metrics_profile(client, owner, db):
    p1, _, _ = _seed(db)
    m = client.get(f"/api/publisher-intel/{p1.id}/metrics").json()
    assert m["revenue"]["value"] == 800 and m["revenue"]["apps_estimated"] == 2
    assert m["installs_counter"] is None  # no PlayListing rows in this fixture
    assert m["growth"]["per_day"] == 2000 and m["growth"]["chart_positions"] == 2


def _fake(*cands):
    return lambda q: {"1": [{"1": {"1": n, "2": i, "3": c, "4": {"2": {"1": str(lo), "2": str(hi)}}}} for n, i, c, lo, hi in cands]}


def test_match_advertiser_rules():
    # exact name, single country -> match (biggest)
    best, _ = pi.match_advertiser(["Supercell"], None, _fake(("Supercell Oy", "AR1", "FI", 2000, 3000), ("Supercell Oy", "AR2", "FI", 5, 5)))
    assert best["id"] == "AR1"
    # same name in several countries, publisher country unknown -> ambiguous (None)
    best, cands = pi.match_advertiser(["King"], None, _fake(("king", "AR3", "HK", 5, 5), ("King", "AR4", "TR", 1, 1)))
    assert best is None and len(cands) == 2
    # ...but the publisher's own country disambiguates
    best, _ = pi.match_advertiser(["King"], "TR", _fake(("king", "AR3", "HK", 5, 5), ("King", "AR4", "TR", 1, 1)))
    assert best["id"] == "AR4"
    # unrelated names never match
    best, _ = pi.match_advertiser(["Big Studio"], None, _fake(("Bigger Things Ltd", "AR5", "US", 10, 10)))
    assert best is None


def test_ads_scan_stores_regions_and_country(client, owner, db, monkeypatch):
    _, p2, _ = _seed(db)
    calls = []

    def fake_atc(method, req):
        calls.append(method)
        if method == "SearchSuggestions":
            return {"1": [{"1": {"1": "Small Studio", "2": "AR9", "3": "PK", "4": {"2": {"1": "100", "2": "200"}}}}]}
        return {"1": [{"2": "CR1", "4": 3, "6": {"1": "1790000000"}, "7": {"1": "1795000000"}}], "4": "10", "5": "20"}
    monkeypatch.setattr(pi, "_atc", fake_atc)
    r = client.get(f"/api/publisher-intel/{p2.id}/ads").json()
    assert r["status"] == "matched" and r["advertiser_id"] == "AR9" and r["regions"] == {"us": [10, 20], "pk": [10, 20]}
    assert r["formats"] == {"video": 2}
    db.expire_all()
    assert db.get(Publisher, p2.id).country == "PK"  # filled from the verified advertiser
    o = client.get("/api/publisher-intel/ads?store=google_play&country=pk").json()
    assert o["summary"]["matched"] == 1 and o["summary"]["advertising_in_region"] == 1


def test_ads_scan_stops_on_rate_limit(client, owner, db, monkeypatch):
    _seed(db)

    def limited(method, req):
        raise pi.RateLimited("paused")
    monkeypatch.setattr(pi, "_atc", limited)
    r = client.post("/api/publisher-intel/ads/scan?store=google_play&country=pk&limit=5").json()
    assert r["stopped"] == "rate_limited" and r["scanned"] == 0
    assert {x.status for x in db.query(PublisherAdActivity).all()} == {"rate_limited"}
