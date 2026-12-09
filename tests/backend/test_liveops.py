import datetime as dt
import json

from app import liveops as lo
from app.models import App, AppMonetization, AppSnapshot, AppTag, LiveOpsEvent, LiveOpsScan, Organization, RankSnapshot, TrackedApp, User
from app.routers.liveops import scan_events


def game(db, name="Game", store="google_play", kind="competitor", ext=None):
    org, user = db.query(Organization).first(), db.query(User).first()
    a = App(store=store, external_id=ext or name.lower().replace(" ", "."), name=name, primary_genre="Action", is_game=True)
    db.add(a); db.flush()
    if kind:
        db.add(TrackedApp(org_id=org.id, app_id=a.id, kind=kind, added_by=user.id))
    db.commit()
    return a


NOW = dt.datetime.utcnow().replace(microsecond=0)


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def test_tags_read_mechanics_and_season_on_word_boundaries():
    mech, season = lo.tag_text("Winter Raid Tournament", "Double XP and a new season pass! Collect all stickers")
    assert {"raid_boss", "tournament", "boost", "pass", "collection"} <= set(mech) and season == "winter_holidays"
    assert lo.tag_text("Compass update", "Passion")[0] == []          # 'pass' inside other words is not a pass
    assert lo.tag_text("Eid Mubarak gifts")[1] == "ramadan_eid"


def test_parse_ios_events_from_catalog_payload():
    payload = {"data": [{"relationships": {"app-events": {"data": [{"id": "68", "attributes": {
        "eventKind": "newSeason", "kind": "NEW SEASON", "name": "The Winter Hunt", "subtitle": "Snow everywhere",
        "startDate": "2026-12-01T08:00:00Z", "endDate": "2027-01-01T06:00:00Z", "promotionStartDate": "2026-11-28T08:00:00Z",
        "url": "https://apps.apple.com/us/app/x/id1?eventid=68", "lockupArtwork": {"url": "https://is1-ssl.mzstatic.com/a/{w}x{h}{c}.{f}"}}}]}}}]}
    [e] = lo.parse_ios_events(payload)
    assert e["kind"] == "new_season" and e["kind_label"] == "New Season" and e["start_at"] == dt.datetime(2026, 12, 1, 8)
    assert e["image_url"].endswith("640x360bb.jpg")


def play_event_page(eid, title, desc, start, end, label="Event"):
    node = [[eid, [[["com.x.game", 7]]]], [title, desc, [0, desc]], [[start - 3600], [[[start], [end]]]], [label, [[3]]],
            [[None, 2, [1080, 1920], [None, None, "https://play-lh.googleusercontent.com/img"]]]]
    blob = [[None, [[{"4": ["x"]}, node]]]]
    return f"<script>AF_initDataCallback({{key: 'ds:3', hash: '1', data:{json.dumps(blob)}, sideChannel: {{}}}});</script>"


def test_parse_play_event_details_and_listing_links():
    start = int(dt.datetime(2026, 12, 8, 10).replace(tzinfo=dt.timezone.utc).timestamp())
    page = play_event_page("4830", "Champions Raid", "Raid Battles all week", start, start + 6 * 86400, "Offer")
    e = lo.parse_play_event(page, "4830")
    assert e["title"] == "Champions Raid" and e["kind"] == "offer" and e["start_at"] == dt.datetime(2026, 12, 8, 10)
    assert e["end_at"] - e["start_at"] == dt.timedelta(days=6) and e["image_url"].startswith("https://play-lh")
    assert lo.play_event_ids('<a href="/store/apps/eventdetails/123456789">a</a><a href="/store/apps/eventdetails/123456789">') == ["123456789"]
    assert lo.parse_play_event("<html>changed</html>", "4830") is None


def test_scan_stores_events_keeps_history_and_marks_known_play_events_seen(owner, db):
    p = game(db, "Play Game", ext="com.play")
    i = game(db, "Ios Game", store="ios", ext="111")
    calls = {"play": []}

    def ios_fetch(ext, cc):
        return [{"external_id": "e1", "kind": "special_event", "kind_label": "Special Event", "title": "Halloween Raid", "subtitle": "",
                 "description": "", "start_at": NOW - dt.timedelta(days=1), "end_at": NOW + dt.timedelta(days=2), "promo_start_at": None,
                 "url": "", "image_url": ""}]

    def play_fetch(ext, cc, known):
        calls["play"].append(set(known))
        return [{"external_id": k} for k in known] or [{"external_id": "p1", "kind": "offer", "kind_label": "Offer", "title": "Starter pack sale",
                                                        "subtitle": "", "description": "50% off", "start_at": NOW, "end_at": NOW + dt.timedelta(days=3),
                                                        "promo_start_at": None, "url": "", "image_url": ""}]
    out = scan_events(db, ios_fetch=ios_fetch, play_fetch=play_fetch)
    assert out["new"] == 2 and out["scanned"] == 4            # tracked games are checked in the US and PK storefronts
    e1 = db.query(LiveOpsEvent).filter_by(external_id="e1").one()
    assert e1.season == "halloween" and "raid_boss" in e1.mechanics and e1.countries == ["pk", "us"]
    assert "sale" in db.query(LiveOpsEvent).filter_by(external_id="p1").one().mechanics
    for s in db.query(LiveOpsScan).all():
        s.fetched_at = NOW - dt.timedelta(days=2)
    db.commit()
    out2 = scan_events(db, ios_fetch=lambda ext, cc: [], play_fetch=play_fetch)
    assert out2["new"] == 0 and calls["play"][-1] == {"p1"}      # the second Play check asks only for new events' details
    assert db.query(LiveOpsEvent).count() == 2                   # ended / vanished events are kept as history


def test_scan_skips_fresh_games_and_unavailable_listing(owner, db):
    game(db, "Gone", store="ios", ext="999")
    out = scan_events(db, ios_fetch=lambda ext, cc: None, play_fetch=lambda *a: [])
    assert out["unavailable"] == 2
    assert scan_events(db, ios_fetch=lambda ext, cc: None, play_fetch=lambda *a: [])["scanned"] == 0


def add_event(db, app, ext, kind="special_event", start=None, days=3, title="Event", countries=("pk", "us"), mech=None, season=""):
    start = start or NOW - dt.timedelta(days=1)
    e = LiveOpsEvent(store=app.store, external_id=ext, app_id=app.id, kind=kind, kind_label=lo.KIND_LABELS[kind], title=title, subtitle="", description="",
                     start_at=start, end_at=start + dt.timedelta(days=days), url="", image_url="", countries=list(countries),
                     mechanics=mech if mech is not None else lo.tag_text(title)[0], season=season or lo.tag_text(title)[1])
    db.add(e); db.commit()
    return e


def test_events_overview_calendar_and_breakdowns(client, owner, db):
    a = game(db, "Rival")
    add_event(db, a, "1", title="Winter Raid", days=2)
    add_event(db, a, "2", kind="offer", title="Starter pack sale", start=NOW + dt.timedelta(days=3), days=5)
    add_event(db, a, "3", title="Old tournament", start=NOW - dt.timedelta(days=20), days=40)
    add_event(db, a, "4", title="Done", start=NOW - dt.timedelta(days=10), days=2)
    ev = client.get("/api/liveops/events?store=google_play&scope=tracked&status=live").json()
    assert {x["title"] for x in ev["data"]} == {"Winter Raid", "Old tournament"}
    assert client.get("/api/liveops/events?store=google_play&scope=tracked&status=upcoming").json()["data"][0]["kind"] == "offer"
    assert client.get("/api/liveops/events?store=google_play&scope=tracked&max_days=14").json()["total"] == 3
    o = client.get("/api/liveops/overview?store=google_play&scope=tracked").json()
    assert o["kpis"]["live_now"] == 2 and o["kpis"]["starting_7d"] == 1 and o["top_games"][0]["events"] == 4
    cal = client.get("/api/liveops/calendar?store=google_play&scope=tracked").json()
    assert len(cal["games"][0]["events"]) == 4
    seasons = client.get("/api/liveops/breakdown?store=google_play&scope=tracked&by=season").json()
    assert seasons["groups"][0]["key"] == "winter_holidays"
    dur = client.get("/api/liveops/breakdown?store=google_play&scope=tracked&by=duration").json()
    assert [g["key"] for g in dur["groups"]] == ["2–3 days", "4–7 days", "Over 30 days"]
    mech = {g["key"]: g["events"] for g in client.get("/api/liveops/breakdown?store=google_play&scope=tracked&by=mechanic").json()["groups"]}
    assert mech["raid_boss"] == 1 and mech["sale"] == 1 and mech["tournament"] == 1


def test_chart_scope_uses_events_seen_in_that_storefront(client, owner, db):
    a = game(db, "Charting", kind=None)
    hour = NOW.replace(minute=0, second=0)
    db.add(RankSnapshot(captured_hour=hour, store="google_play", country="pk", category_id="GAME", chart="free", rank=1, app_id=a.id))
    db.commit()
    add_event(db, a, "us-only", countries=["us"])
    add_event(db, a, "pk", countries=["pk"])
    rows = client.get("/api/liveops/events?store=google_play&country=pk&scope=charts").json()["data"]
    assert [r["app"]["name"] for r in rows] == ["Charting"] and len(rows) == 1


def test_correlation_compares_grossing_rank_before_and_during(client, owner, db):
    a = game(db, "Ranked")
    start = (NOW - dt.timedelta(days=3)).replace(hour=12)
    for i, rank in ((-3, 40), (-2, 40), (-1, 40), (0, 20), (1, 10), (2, 15)):
        h = (start + dt.timedelta(days=i)).replace(minute=0, second=0)
        db.add(RankSnapshot(captured_hour=h, store="google_play", country="pk", category_id="GAME", chart="grossing", rank=rank, app_id=a.id))
    db.commit()
    add_event(db, a, "c1", start=start, days=7, title="Big event")
    c = client.get("/api/liveops/correlation?store=google_play&country=pk&scope=tracked").json()
    assert c["measured"] == 1 and c["events"][0]["rank_before"] == 40.0 and c["events"][0]["rank_during"] == 15.0
    assert c["events"][0]["rank_change"] == 25.0 and c["improved"] == 1


def test_systems_benchmark_updates_and_deconstruction(client, owner, db):
    mine = game(db, "Mine", store="ios", kind="own", ext="1")
    rival = game(db, "Rival", store="ios", ext="2")
    db.add(AppTag(app_id=rival.id, tag="battle-pass", scheme="feature", matched_terms=["battle pass"]))
    db.add(AppMonetization(app_id=rival.id, store="ios", has_iap=True, iap_range="", price_text="Free",
                           top_iaps=[{"name": "Season Pass", "price": "$9.99"}, {"name": "Gems", "price": "$0.99"}]))
    add_event(db, rival, "s1", kind="new_season", title="Season 12", days=30)
    add_event(db, rival, "s2", title="Elite pass rewards", days=3)
    d = dt.date.today()
    db.add(AppSnapshot(app_id=rival.id, country="us", captured_on=d - dt.timedelta(days=2), version="1.0", release_notes=""))
    db.add(AppSnapshot(app_id=rival.id, country="us", captured_on=d - dt.timedelta(days=1), version="1.1", release_notes="Halloween event and new skins"))
    db.commit()
    s = client.get("/api/liveops/systems?store=ios&scope=tracked&system=pass").json()
    assert s["games_tagged"] == 1 and s["events_total"] == 2 and s["season_days_median"] == 30.0
    assert [i["name"] for i in s["iap_items"]] == ["Season Pass"]
    b = client.get("/api/liveops/benchmark?store=ios").json()
    rows = {r["app"]["name"]: r for r in b["rows"]}
    assert rows["Rival"]["events"] == 2 and rows["Rival"]["versions"] == 2 and rows["Mine"]["group"] == "own"
    u = client.get("/api/liveops/updates?store=ios&scope=tracked").json()
    assert u["updates"][0]["to_version"] == "1.1" and u["updates"][0]["season"] == "halloween" and "new_content" in u["updates"][0]["mechanics"]
    assert client.put(f"/api/liveops/deconstruction/{rival.id}", json={"sections": {"core_loop": "Merge, upgrade, battle", "bogus": "x"}}).status_code == 422
    r = client.put(f"/api/liveops/deconstruction/{rival.id}", json={"sections": {"core_loop": "Merge, upgrade, battle", "summary": "  "}}).json()
    assert r["sections"] == {"core_loop": "Merge, upgrade, battle"}
    full = client.get(f"/api/liveops/deconstruction/{rival.id}").json()
    assert full["sections"]["core_loop"].startswith("Merge") and full["facts"]["events_total"] == 2 and full["facts"]["tags"] == {"feature": ["battle-pass"]}
    assert client.get("/api/liveops/deconstructions").json()["data"][0]["filled"] == 1
