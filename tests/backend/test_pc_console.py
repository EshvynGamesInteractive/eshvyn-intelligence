import datetime as dt

from app import pc_console as pc
from app.models import ConsoleProduct, PlatformChartEntry, SteamGame, SteamworksDaily, TrackedSteamGame
from app.routers.pc_console import collect_charts, parse_steamworks_csv


class NoNet(pc.Fetcher):
    def __init__(self):
        self.requests = 0


def xbox_product(pid, title, price=59.99, msrp=59.99, pub="Pub A", genre="Shooter", rating=4.5, count=1000):
    return {"productId": pid, "title": title, "developerName": "Dev " + pub[-1], "publisherName": pub, "categories": [genre],
            "availableOn": ["XboxSeriesX", "PC"], "releaseDate": "2025-10-01T00:00:00Z", "averageRating": rating, "ratingCount": count,
            "specificPrices": {"purchaseable": [{"listPrice": price, "msrp": msrp, "currency": "USD"}]},
            "images": {"boxArt": {"url": "https://img/x.png"}}, "contentRating": {"boardName": "ESRB", "rating": "M"}}


def test_parsers_read_store_payloads():
    mp = pc.parse_steam_most_played({"response": {"ranks": [{"rank": 1, "appid": 730, "last_week_rank": 2, "peak_in_game": 1_000_000}]}})
    assert mp == [{"rank": 1, "product_id": "730", "name": "", "extra": {"peak_in_game": 1_000_000, "last_week_rank": 2}}]
    ts = pc.parse_steam_top_sellers({"response": {"start_date": 1, "ranks": [{"rank": 1, "appid": 10, "item": {
        "name": "Game", "best_purchase_option": {"final_price_in_cents": 2999, "discount_pct": 25}}}]}})
    assert ts[0]["name"] == "Game" and ts[0]["extra"]["price"] == 29.99 and ts[0]["extra"]["discount_pct"] == 25
    x = pc.parse_xbox_product(xbox_product("9ABC", "Halo", price=29.99, msrp=59.99))
    assert x["price"] == 29.99 and x["list_price"] == 59.99 and x["platforms"] == ["XboxSeriesX", "PC"] and x["content_rating"] == "ESRB M"
    p = pc.parse_ps_concept({"id": 1, "name": "GT", "media": [{"type": "IMAGE", "role": "MASTER", "url": "u"}]})
    assert p["product_id"] == "1" and p["image_url"] == "u" and p["price"] is None


def test_sales_band_is_a_range_and_skips_free_games():
    b = pc.sales_band(1000, 20.0, False)
    assert (b["units_low"], b["units_mid"], b["units_high"]) == (20000, 30000, 60000)
    assert b["gross_mid"] == round(30000 * 12.0) and b["net_mid"] == round(30000 * 12.0 * 0.7)
    assert pc.sales_band(1000, 0, True) is None and pc.sales_band(0, 20, False) is None
    assert "gross_mid" not in pc.sales_band(10, None, False)


def fake_fetchers(day_ranks):
    def steam(chart, f, limit):
        if chart == "most_played":
            return [{"rank": 1, "product_id": "100", "name": "", "extra": {"peak_in_game": 5000}},
                    {"rank": 2, "product_id": "200", "name": "", "extra": {"peak_in_game": 3000}}]
        return [{"rank": 1, "product_id": "200", "name": "Paid Hit", "extra": {"price": 20.0}}]

    def xbox(chart, f, limit):
        order = day_ranks if chart == "most_wishlisted" else ["9A", "9B"]
        prods = {"9A": xbox_product("9A", "Alpha", pub="Pub A", genre="Shooter"),
                 "9B": xbox_product("9B", "Beta", price=0, msrp=0, pub="Pub B", genre="Racing")}
        return [{"rank": i + 1, "product_id": pid, "name": prods[pid]["title"], "extra": {}, "product": pc.parse_xbox_product(prods[pid])}
                for i, pid in enumerate(order)]

    def ps(chart, f, limit):
        p = pc.parse_ps_concept({"id": 7, "name": "Gran", "media": []})
        return [{"rank": 1, "product_id": "7", "name": "Gran", "extra": {}, "product": p}]
    return {"steam": steam, "xbox": xbox, "playstation": ps}


def seed_steam(db):
    db.add_all([SteamGame(appid=100, name="Free Shooter", app_type="game", is_free=True, price_final=0.0, genres=["Action", "Free To Play"],
                          developers=["Studio X"], publishers=["Pub X"], review_positive=50000, enriched_at=dt.datetime.utcnow()),
                SteamGame(appid=200, name="Paid Hit", app_type="game", price_final=20.0, genres=["Action", "Indie"],
                          developers=["Studio Y"], publishers=["Pub Y"], review_positive=1000, enriched_at=dt.datetime.utcnow())])
    db.commit()


def test_collect_and_read_charts_rankings_genres_market(client, owner, db):
    seed_steam(db)
    r = collect_charts(db, fetcher=NoNet(), fetchers=fake_fetchers(["9A", "9B"]), enrich=False)
    assert r["rows"] == 2 + 1 + 2 + 2 + 1 + 1 and not r["errors"]
    again = collect_charts(db, fetcher=NoNet(), fetchers=fake_fetchers(["9A", "9B"]), enrich=False)
    assert again["rows"] == 0 and "already captured" in again["charts"]["xbox.most_popular"]
    assert db.query(ConsoleProduct).count() == 3

    c = client.get("/api/pc/charts?store=xbox&chart=most_popular").json()
    assert [x["name"] for x in c["rows"]] == ["Alpha", "Beta"] and c["rows"][0]["publishers"] == ["Pub A"]
    s = client.get("/api/pc/charts?store=steam&chart=most_played").json()
    assert s["rows"][0]["name"] == "Free Shooter" and s["rows"][0]["peak_players"] == 5000
    assert client.get("/api/pc/charts?store=steam&chart=nope").status_code == 422

    ex = client.get("/api/pc/explorer?store=xbox&price=free").json()
    assert [x["name"] for x in ex["rows"]] == ["Beta"] and ex["rows"][0]["ranks"]["most_popular"] == 2
    assert "Shooter" in client.get("/api/pc/explorer").json()["facets"]["genres"]

    rk = client.get("/api/pc/rankings?by=publisher&store=steam").json()
    assert rk["rows"][0]["name"] == "Pub Y"            # rank 2 + rank 1 on two charts beats rank 1 on one
    assert rk["rows"][0]["score"] == 99 + 100
    g = client.get("/api/pc/genres?store=steam").json()
    assert g["rows"][0]["genre"] == "Action" and g["rows"][0]["games"] == 2
    assert client.get("/api/pc/genres?store=playstation").status_code == 422
    m = client.get("/api/pc/market?store=steam").json()
    assert m["kpis"]["free_share_pct"] == 50.0 and m["kpis"]["median_price"] == 20.0 and m["player_trend"][0]["top100_peak_players"] == 8000

    est = client.get("/api/pc/estimates?scope=charts").json()
    paid = next(x for x in est["rows"] if x["name"] == "Paid Hit")
    assert paid["estimate"]["units_mid"] == 30000 and est["summary"]["free_to_play"] == 1 and est["meta"]["provenance"] == "estimated"


def test_wishlist_rank_movement_across_days(client, owner, db):
    yesterday = dt.date.today() - dt.timedelta(days=1)
    for rank, pid in enumerate(["9B", "9A"], 1):
        db.add(PlatformChartEntry(store="xbox", chart="most_wishlisted", captured_on=yesterday, rank=rank, product_id=pid, name=pid, extra={}))
    db.commit()
    collect_charts(db, fetcher=NoNet(), fetchers=fake_fetchers(["9A", "9B"]), enrich=False)
    w = client.get("/api/pc/wishlist-ranks").json()
    assert w["rows"][0]["name"] == "Alpha" and w["rows"][0]["change"] == 1 and w["rows"][0]["days_on_chart"] == 2
    c = client.get("/api/pc/charts?store=xbox&chart=most_wishlisted").json()
    assert c["rows"][0]["previous_rank"] == 2 and c["rows"][0]["change"] == 1


STEAMWORKS = """Wishlist report for Game
Exported 2026-11-30
DateLocal,Adds,Deletes,PurchasesAndActivations,Gifts
2026-11-01,100,10,5,1
2026-11-01,50,0,5,0
2026-11-02,80,20,10,0
"""


def test_steamworks_csv_parse_skips_preamble_and_sums_flows():
    p = parse_steamworks_csv(STEAMWORKS)
    assert p["columns"] == ["wishlist_adds", "wishlist_deletes", "wishlist_purchases", "wishlist_gifts"]
    assert p["rows"][0] == {"day": dt.date(2026, 11, 1), "wishlist_adds": 150, "wishlist_deletes": 10, "wishlist_purchases": 10, "wishlist_gifts": 1}
    pt = parse_steamworks_csv("Date,Median time played\n2026-11-01,3h 5m\n")
    assert pt["rows"][0]["median_playtime_min"] == 185


def test_steamworks_import_metrics_and_clear(client, owner, db):
    seed_steam(db)
    gid = db.query(SteamGame).filter_by(appid=200).one().id
    prev = client.post(f"/api/pc/steamworks/{gid}/import", json={"csv": STEAMWORKS, "preview": True}).json()
    assert prev["preview"] and prev["rows"] == 2 and db.query(SteamworksDaily).count() == 0
    client.post(f"/api/pc/steamworks/{gid}/import", json={"csv": STEAMWORKS, "preview": False})
    client.post(f"/api/pc/steamworks/{gid}/import", json={"csv": "Date,Followers,Net Units Sold\n2026-11-01,900,4\n2026-11-02,950,6\n", "preview": False})
    m = client.get(f"/api/pc/steamworks/{gid}/metrics").json()
    s = m["summary"]
    assert s["wishlist_adds"] == 230 and s["wishlist_purchases"] == 20 and s["conversion_pct"] == round(100 * 20 / 230, 2)
    assert s["wishlist_net"] == (150 - 10 - 10 - 1) + (80 - 20 - 10) and s["followers"] == 950 and s["followers_change"] == 50
    assert s["units_sold"] == 10 and m["series"][0]["wishlist_adds"] == 150   # second file kept the first file's columns
    assert db.query(TrackedSteamGame).filter_by(game_id=gid).one().kind == "own"
    games = client.get("/api/pc/steamworks/games").json()["data"]
    assert games[0]["id"] == gid and games[0]["rows"] == 2
    est = client.get("/api/pc/estimates?scope=tracked").json()
    assert est["rows"][0]["actual"]["units"] == 10
    bad = client.post(f"/api/pc/steamworks/{gid}/import", json={"csv": "Date,Adds\n2999-01-01,5\n", "preview": True})
    assert bad.status_code == 422
    assert client.delete(f"/api/pc/steamworks/{gid}/data").json()["deleted"] == 2
