import datetime as dt

from app import trends as tr
from app.models import App, AppSnapshot, PlatformChartEntry, RankSnapshot, RobloxSnapshot, SteamGame
from app.routers.trend_finder import collect_roblox, install_trend, summarize_competition, trend_status

TODAY = dt.date.today()


def test_roblox_sorts_skip_sponsored_and_keep_ranks():
    data = {"sorts": [
        {"sortId": "up-and-coming", "games": [{"universeId": 1, "name": "Ad", "isSponsored": True},
                                              {"universeId": 2, "name": "Snipe Pets", "playerCount": 900, "totalUpVotes": 90, "totalDownVotes": 10}]},
        {"sortId": "top-trending", "games": [{"universeId": 2, "name": "Snipe Pets"}, {"universeId": 3, "name": "Obby"}]},
        {"sortId": "fun-with-friends", "games": [{"universeId": 4, "name": "Ignored"}]}]}
    g = tr.parse_roblox_sorts(data)
    assert set(g) == {2, 3} and g[2]["sorts"] == {"up-and-coming": 1, "top-trending": 1} and g[3]["sorts"] == {"top-trending": 2}


def test_percentiles_and_score_reweight_missing_parts():
    assert tr.percentiles([1, 2, 3, None]) == [0.0, 50.0, 100.0, None]
    c = tr.score([{"raw": {"momentum": 10, "freshness": -5, "scale": 1, "approval": None}},
                  {"raw": {"momentum": 1, "freshness": -50, "scale": 9, "approval": None}}])
    top = c[0]
    assert top["raw"]["momentum"] == 10 and top["components"]["approval"] is None
    assert top["score"] == round((0.50 * 100 + 0.20 * 100 + 0.20 * 0) / 0.90)


def test_play_fit_rules():
    f = tr.play_fit("Snipe For Animals", "Snipe an animal, keep them in your pen to earn money, buy better guns")
    assert f["label"] == "High" and f["model"] in ("hybrid", "iap")
    assert tr.play_fit("Skyrim-like", "A vast open world RPG")["label"] == "Low"
    assert tr.play_fit("Zzz", "")["fit"] is None
    assert tr.play_fit("Dawn of War", "Return to the RTS roots with deeply satisfying strategy gameplay", ["Action", "Strategy"])["label"] == "Low"
    capped = tr.play_fit("Big Idle", "An idle tycoon", ["Casual"], price=59.99)
    assert capped["label"] == "Medium" and "capped" in capped["reasons"][-1]
    assert tr.keyword_for("[UPD3] Anime Pixel Legends 🔥") == "anime pixel legends"


def mk_app(db, name, store="google_play", age=30, ext=None):
    a = App(store=store, external_id=ext or name, name=name, is_game=True, primary_genre="Casual",
            release_date=TODAY - dt.timedelta(days=age), rating=4.5, rating_count=500, description="Idle tycoon merge game")
    db.add(a); db.flush()
    return a


def ranks(db, hour, store, chart, apps):
    for i, a in enumerate(apps, 1):
        db.add(RankSnapshot(captured_hour=hour, store=store, country="us", category_id="GAME" if store == "google_play" else "6014",
                            chart=chart, rank=i, app_id=a.id))


def test_finder_scores_new_mobile_games_and_roblox(client, owner, db):
    new_climber, new_flat, old = mk_app(db, "Merge Climber", age=20), mk_app(db, "Flat New", age=200), mk_app(db, "Old Giant", age=3000)
    now = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    ranks(db, now - dt.timedelta(days=8), "google_play", "free", [old, new_flat, new_climber])
    ranks(db, now, "google_play", "free", [new_climber, old, new_flat])
    for d, n in ((TODAY - dt.timedelta(days=6), 1000), (TODAY, 7000)):
        db.add(AppSnapshot(app_id=new_climber.id, country="us", captured_on=d, max_installs=n))
    db.commit()
    collect_roblox(db, [{"universe_id": 7, "root_place_id": 70, "name": "Pet Obby", "genre": "Obby", "description": "Collect pets and jump",
                         "created": dt.datetime.utcnow() - dt.timedelta(days=10), "playing": 5000, "visits": 1_000_000,
                         "up_votes": 900, "down_votes": 100, "sorts": {"up-and-coming": 1}, "icon_url": "i"}])
    assert db.query(RobloxSnapshot).count() == 1

    r = client.get("/api/trends/finder?source=all&country=us").json()
    gp = r["sources"]["google_play"]["rows"]
    assert [x["name"] for x in gp] == ["Merge Climber"]          # 'Old Giant' is not new; 'Flat New' is older than 6 months
    top = gp[0]
    assert top["signals"]["rank_gain_7d"] == 2 and top["signals"]["installs_per_day"] == 1000 and top["fit"]["label"] == "High"
    assert top["trend"]["status"] == "rising" and "launch" in top["trend"]["why"] and top["bet"] is not None
    every = client.get("/api/trends/finder?source=google_play&max_age=365&show=all").json()["sources"]["google_play"]
    assert {x["name"]: x["trend"]["status"] for x in every["rows"]} == {"Merge Climber": "rising", "Flat New": "stable"}
    assert every["counts"]["stable"] == 1
    assert [x["name"] for x in client.get("/api/trends/finder?source=google_play&max_age=365").json()["sources"]["google_play"]["rows"]] == ["Merge Climber"]
    rb = r["sources"]["roblox"]["rows"][0]
    assert rb["name"] == "Pet Obby" and rb["signals"]["like_ratio"] == 90.0 and rb["signals"]["visits_per_day_basis"] == "since launch"
    assert r["best_bets"] and "not a forecast" in r["method"]["note"]
    assert client.get("/api/trends/finder?source=nope").status_code == 422


def test_steam_candidates_need_recent_release(client, owner, db):
    db.add_all([SteamGame(appid=1, name="Fresh Idle", app_type="game", release_date=(TODAY - dt.timedelta(days=40)).strftime("%b %d, %Y"),
                          genres=["Casual", "Simulation"], short_description="An idle factory clicker", review_positive=4000),
                SteamGame(appid=2, name="Classic", app_type="game", release_date="Aug 21, 2012", genres=["Action"], review_positive=900000)])
    for pid, rank, lw in (("1", 5, 40), ("2", 1, 1)):
        db.add(PlatformChartEntry(store="steam", chart="top_sellers", captured_on=TODAY, rank=rank, product_id=pid, name="", extra={"last_week_rank": lw}))
    db.commit()
    assert client.get("/api/trends/finder?source=steam").json()["sources"]["steam"]["rows"] == []     # free games only by default
    rows = client.get("/api/trends/finder?source=steam&free_only=false").json()["sources"]["steam"]["rows"]
    assert [x["name"] for x in rows] == ["Fresh Idle"] and rows[0]["signals"]["rank_gain_7d"] == 35 and rows[0]["signals"]["reviews_per_day"] == 100.0


def test_competition_summary_levels(db):
    apps = []
    for i in range(7):
        a = App(store="google_play", external_id=f"x{i}", name=f"Clone {i}", is_game=True); db.add(a); db.flush(); apps.append(a)
    class L:
        def __init__(self, n): self.max_installs, self.min_installs = n, n
    s = summarize_competition(apps, {a.id: L(5_000_000 if i < 6 else 10) for i, a in enumerate(apps)})
    assert s["level"] == "Crowded" and s["with_1m_installs"] == 6 and s["top"][0]["installs"] == 5_000_000
    assert summarize_competition(apps[:2], {})["level"] == "Open"


def test_shortlist_add_list_remove(client, owner, db):
    r = client.post("/api/trends/shortlist", json={"source": "roblox", "key": "7", "name": "Pet Obby", "note": "try pets + obby", "snapshot": {"score": 80, "junk": 1}})
    assert r.status_code == 200
    client.post("/api/trends/shortlist", json={"source": "roblox", "key": "7", "name": "Pet Obby", "note": "updated"})
    data = client.get("/api/trends/shortlist").json()["data"]
    assert len(data) == 1 and data[0]["note"] == "updated" and data[0]["snapshot"] == {"score": 80}
    assert client.delete(f"/api/trends/shortlist/{data[0]['id']}").json()["ok"]
    assert client.get("/api/trends/shortlist").json()["data"] == []


def test_install_trend_and_status():
    d0 = TODAY - dt.timedelta(days=3)
    it = install_trend([(d0, 10_000), (TODAY, 16_000)], None, 40)     # 2000/day now vs 400/day since launch
    assert it["recent_per_day"] == 2000 and it["ratio"] == 5.0 and trend_status(None, False, it["ratio"])["status"] == "rising"
    assert trend_status(None, False, 0.8)["status"] == "stable" and trend_status(None, False, 0.3)["status"] == "slowing"
    assert trend_status(5, False)["status"] == "rising" and trend_status(1, False)["status"] == "stable" and trend_status(-9, False)["status"] == "slowing"
    assert trend_status(None, False)["status"] == "new" and trend_status(None, True)["status"] == "rising"


def test_new_free_pools_genre_lists(client, owner, db):
    puzzle, paid = mk_app(db, "Sort Jam", age=12), mk_app(db, "Paid Thing", age=12)
    paid.price = 2.99
    now = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    for i, a in enumerate([puzzle, paid], 1):
        db.add(RankSnapshot(captured_hour=now, store="google_play", country="us", category_id="GAME_PUZZLE", chart="free", rank=i, app_id=a.id))
    ios = mk_app(db, "Arrow Puzzle", store="ios", age=5)
    db.add(RankSnapshot(captured_hour=now, store="ios", country="us", category_id="6014", chart="new_free", rank=1, app_id=ios.id))
    db.commit()
    r = client.get("/api/trends/finder?source=all").json()["sources"]
    gp = r["google_play_new"]["rows"]
    assert [x["name"] for x in gp] == ["Sort Jam"] and gp[0]["signals"]["list"] == "Top Free · Puzzle" and gp[0]["trend"]["status"] == "new"
    io = r["ios_new"]["rows"]
    assert io[0]["name"] == "Arrow Puzzle" and io[0]["signals"]["list"] == "New Free" and io[0]["source"] == "ios_new"
    assert r["google_play"]["rows"] == []      # not on the overall Top Free list
