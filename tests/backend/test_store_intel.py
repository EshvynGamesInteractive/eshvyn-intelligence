"""Store Intelligence: featuring parsers, market size/growth, revenue growth, segments, acquisition import (offline)."""
import datetime as dt
import json

from app import store_intel as si
from app.models import (App, AppgazersEstimate, AppgazersHistory, AppSnapshot, FeaturedPlacement, Publisher,
                        RankSnapshot, TrackedApp, User)

APPLE_TODAY = '<html><script type="application/json" id="serialized-server-data">' + json.dumps({"data": [{"intent": {}, "data": {"shelves": [
    {"contentType": "unifiedMessage", "items": [{"$kind": "UnifiedMessage"}]},
    {"contentType": "todayCard", "items": [
        {"$kind": "TodayCard", "heading": "GAMES WE LOVE", "title": "Paws and<br>Reflect", "media": {"kind": "brandedSingleApp"},
         "clickAction": {"pageUrl": "https://apps.apple.com/us/iphone/story/id1"},
         "overlay": {"lockup": {"$kind": "Lockup", "adamId": "111", "title": "Wish Upon a Cat",
                                "offer": {"$kind": "OfferAction", "adamId": "111", "title": "Get"}}}},
        {"$kind": "TodayCard", "heading": "", "title": "No apps here", "media": {"kind": "artwork"}},
    ]},
    {"contentType": "todayCard", "items": [
        {"$kind": "TodayCard", "heading": "OUR FAVORITES", "title": "Essential Games", "media": {"kind": "list"},
         "media2": [{"$kind": "Lockup", "adamId": "222", "title": "Royal Match"}, {"$kind": "Lockup", "adamId": "333", "title": "Roblox"}]}]},
]}}]}) + '</script></html>'

PLAY_HOME = """<html><section><div><span>Top charts</span></div></section>
<section><h2>Big deals in great games</h2><div>Time to level up</div>
<a href="/store/apps/details?id=com.roblox.client" aria-label="Roblox Rated 4.5">x</a>
<a href="/store/apps/details?id=com.playrix.township">y</a></section>
<section><h2>Popular games</h2><a href="/store/apps/details?id=com.tencent.igfit"><span>PUBG MOBILE FLASH</span></a>
<a href="/store/apps/details?id=com.ludo.king">z</a></section></html>"""


def test_parse_apple_today_keeps_cards_with_apps_only():
    cards = si.parse_apple_today(APPLE_TODAY)
    assert [c["section"] for c in cards] == ["Paws and Reflect", "Essential Games"]
    assert cards[0]["label"] == "GAMES WE LOVE" and cards[0]["kind"] == "brandedSingleApp"
    assert cards[0]["apps"] == [("111", "Wish Upon a Cat")]  # the OfferAction with the same id isn't a second app
    assert cards[1]["apps"] == [("222", "Royal Match"), ("333", "Roblox")]


def test_parse_play_home_clusters_and_labels():
    clusters = si.parse_play_home(PLAY_HOME)
    assert [(c["section"], c["label"]) for c in clusters] == [("Big deals in great games", "Time to level up"), ("Popular games", "")]
    assert [p for p, _ in clusters[0]["apps"]] == ["com.roblox.client", "com.playrix.township"]
    assert clusters[0]["apps"][0][1] == "Roblox"


def _market(db, store="google_play"):
    today = dt.date.today()
    hour_now = dt.datetime.combine(today, dt.time(9))
    hour_prev = hour_now - dt.timedelta(hours=20)
    pub = Publisher(store=store, external_id="dev", name="Dev")
    db.add(pub)
    db.flush()
    apps = []
    for i, (name, genre) in enumerate([("Ludo A", "Board"), ("Ludo B", "Board"), ("Shooter", "Action")], 1):
        a = App(store=store, external_id=f"com.t.{i}", name=name, primary_genre=genre, is_game=True, publisher_id=pub.id,
                rating_count=1000 * i)
        db.add(a)
        db.flush()
        apps.append(a)
    # Top Grossing: Ludo B climbs 5 -> 2, Shooter drops 2 -> 4, Ludo A new at 1
    for app, now, prev in [(apps[0], 1, None), (apps[1], 2, 5), (apps[2], 4, 2)]:
        db.add(RankSnapshot(store=store, country="pk", category_id="GAME", chart="grossing", captured_hour=hour_now, rank=now,
                            app_id=app.id, device="android", source_key="t"))
        if prev:
            db.add(RankSnapshot(store=store, country="pk", category_id="GAME", chart="grossing", captured_hour=hour_prev, rank=prev,
                                app_id=app.id, device="android", source_key="t"))
    db.add_all([AppgazersEstimate(app_id=apps[0].id, status="estimated", revenue_mid=300, downloads_mid=100, revenue_display="$300"),
                AppgazersEstimate(app_id=apps[1].id, status="estimated", revenue_mid=100, downloads_mid=100, revenue_display="$100"),
                AppgazersEstimate(app_id=apps[2].id, status="below_floor", revenue_mid=None, downloads_mid=50)])
    db.add_all([AppgazersHistory(app_id=apps[1].id, day=today - dt.timedelta(days=1), revenue_mid=80),
                AppgazersHistory(app_id=apps[1].id, day=today, revenue_mid=100)])
    for app, v0, v1 in [(apps[0], 1000, 1600), (apps[1], 500, 600), (apps[2], 900, 950)]:
        db.add(AppSnapshot(app_id=app.id, country="pk", captured_on=today - dt.timedelta(days=1), max_installs=v0, rating_count=v0, source_key="t"))
        db.add(AppSnapshot(app_id=app.id, country="pk", captured_on=today, max_installs=v1, rating_count=v1, source_key="t"))
    db.commit()
    return apps


def test_market_size_by_genre(client, owner, db):
    _market(db)
    r = client.get("/api/store-intel/market-size?store=google_play&country=pk").json()
    g = {x["genre"]: x for x in r["genres"]}
    assert g["Board"]["est_revenue"] == 400 and g["Board"]["apps"] == 2
    assert g["Action"]["apps_estimated"] == 1 and g["Action"]["est_revenue"] == 0
    assert r["summary"]["apps"] == 3 and round(g["Board"]["revenue_share"], 3) == 1.0


def test_market_growth_observed_and_snapshots(client, owner, db):
    _market(db)
    assert si.capture_market(db) == 2  # Board + Action for google_play/pk
    r = client.get("/api/store-intel/market-growth?store=google_play&country=pk").json()
    g = {x["genre"]: x for x in r["genres"]}
    assert g["Board"]["observed_per_day"] == 700 and g["Action"]["observed_per_day"] == 50
    assert r["meta"]["snapshot_days"] == 1 and g["Board"]["revenue_change"] is None
    assert r["churn"]["entered"] == 1


def test_revenue_growth_risers_fallers(client, owner, db):
    _market(db)
    r = client.get("/api/store-intel/revenue-growth?store=google_play&country=pk").json()
    names = lambda rows: [x["app"]["name"] for x in rows]
    assert names(r["risers"]) == ["Ludo A", "Ludo B"]  # new entries first, then biggest climbs and names(r["fallers"]) == ["Shooter"]
    b = next(x for x in r["apps"] if x["app"]["name"] == "Ludo B")
    assert b["change"] == 3 and round(b["revenue_change"], 2) == 0.25
    assert next(x for x in r["apps"] if x["app"]["name"] == "Ludo A")["status"] == "entered"


def test_featuring_endpoint_marks_tracked_apps(client, owner, db):
    apps = _market(db)
    user = db.query(User).first()
    db.add(TrackedApp(org_id=user.org_id, app_id=apps[0].id, kind="own", added_by=user.id))
    today = dt.date.today()
    db.add_all([FeaturedPlacement(store="google_play", country="pk", surface="games", captured_on=today, section="Big deals",
                                  label="Time to level up", kind="cluster", section_position=1, position=i, external_id=a.external_id,
                                  name=a.name, app_id=a.id) for i, a in enumerate(apps[:2], 1)])
    db.commit()
    r = client.get("/api/store-intel/featuring?store=google_play&country=pk&surface=games").json()
    assert r["summary"]["unique_apps"] == 2 and r["summary"]["tracked_featured"] == ["Ludo A"]
    assert r["sections"][0]["apps"][0]["tracked"] == "own"
    h = client.get("/api/store-intel/featuring/history?store=google_play&country=pk").json()
    assert h["captured_days"] == 1 and len(h["apps"]) == 2


def test_segments_crud_and_report(client, owner, db):
    _market(db)
    r = client.post("/api/store-intel/segments", json={"name": "Ludo", "filters": {"keywords": "ludo", "games_only": True, "bogus": 1}})
    assert r.status_code == 200 and r.json()["filters"] == {"keywords": ["ludo"], "games_only": True}
    sid = r.json()["id"]
    rep = client.get(f"/api/store-intel/segments/{sid}/report").json()
    assert rep["summary"]["apps"] == 2 and rep["summary"]["est_revenue"] == 400
    assert client.get("/api/store-intel/segments").json()["data"][0]["apps"] == 2
    assert client.put(f"/api/store-intel/segments/{sid}", json={"name": "All", "filters": {"games_only": True}}).status_code == 200
    assert client.get(f"/api/store-intel/segments/{sid}/report").json()["summary"]["apps"] == 3
    assert client.post("/api/store-intel/segments", json={"name": "x", "filters": {"price": "cheap"}}).status_code == 422
    assert client.delete(f"/api/store-intel/segments/{sid}").status_code == 200
    assert client.get(f"/api/store-intel/segments/{sid}/report").status_code == 404


def test_acquisition_import_play_console_headers(client, owner, db):
    apps = _market(db)
    user = db.query(User).first()
    path = f"/api/store-intel/acquisition/{apps[0].id}/import"
    csv_text = ("Date,Package Name,Acquisition Channel,Store Listing Visitors,Store Listing Acquirers\n"
                "2026-11-01,com.t.1,Google Play search,5000,1000\n2026-11-01,com.t.1,Google Play explore,4000,500\n"
                "2026-11-02,com.t.1,Google Play search,5000,1500\n")
    assert client.post(path, json={"csv": csv_text}).status_code == 404  # not an own app yet
    db.add(TrackedApp(org_id=user.org_id, app_id=apps[0].id, kind="own", added_by=user.id))
    db.commit()
    prev = client.post(path, json={"csv": csv_text}).json()
    assert prev["preview"] is True and prev["total"] == 3000 and prev["sources"][0] == ["Google Play search", 2500]
    assert client.post(path, json={"csv": csv_text, "preview": False}).json()["preview"] is False
    d = client.get(f"/api/store-intel/acquisition/{apps[0].id}?granularity=day").json()
    s = {x["source"]: x for x in d["sources"]}
    assert d["summary"]["total"] == 3000 and s["Google Play search"]["conversion"] == 0.25
    assert len(d["series"]) == 2
    bad = client.post(path, json={"csv": "date,source,downloads\n2026-13-40,x,5\n"})
    assert bad.status_code == 422
    dup = client.post(path, json={"csv": "date,source,downloads\n2026-11-01,a,1\n2026-11-01,a,2\n"})
    assert dup.status_code == 422 and "Duplicate" in dup.json()["detail"]
