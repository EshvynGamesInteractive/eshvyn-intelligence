import datetime as dt

from app.models import (App, AppAdsScan, AppgazersEstimate, AppMonetization, Organization, Publisher, RankSnapshot,
                        TrackedApp, User)
from app.routers.monetization import parse_revenue_csv, refresh_facts


def own(db, name="My Game", kind="own", store="google_play", **kw):
    org = db.query(Organization).first()
    user = db.query(User).first()
    a = App(store=store, external_id=kw.pop("external_id", name.lower().replace(" ", ".")), name=name, primary_genre=kw.pop("genre", "Action"), is_game=True, **kw)
    db.add(a); db.flush()
    if kind:
        db.add(TrackedApp(org_id=org.id, app_id=a.id, kind=kind, added_by=user.id))
    db.commit()
    return a


def days(n):
    return [(dt.date.today() - dt.timedelta(days=n - i)).isoformat() for i in range(n)]


def test_admob_export_maps_names_currency_and_sums_ad_units():
    d = days(2)[0]
    csv = ("Date,Country,Ad source,Ad format,Estimated earnings (USD),Impressions\n"
           f"{d},Pakistan,AdMob Network,Rewarded,1.50,1000\n{d},Pakistan,AdMob Network,Rewarded,0.50,1000\n"
           f"{d},Atlantis,Unity Ads,Banner,0.20,400\n")
    rows, cur = parse_revenue_csv(csv)
    assert cur == "USD"
    pk = next(r for r in rows if r["country"] == "pk")
    assert pk["stream"] == "ads" and pk["ad_format"] == "rewarded" and pk["proceeds"] == 2.0 and pk["impressions"] == 2000
    assert pk["gross"] is None                                 # AdMob earnings are proceeds, never relabelled as gross
    assert next(r for r in rows if r["network"] == "Unity Ads")["country"] == "zz"   # unknown name kept, not dropped


def test_mixed_currencies_and_future_days_are_refused(client, owner, db):
    a = own(db)
    d = days(2)[0]
    r = client.post(f"/api/monetization/{a.id}/import", json={"csv": f"date,stream,currency,gross\n{d},iap,USD,5\n{d},iap,PKR,900", "stream": "iap"})
    assert r.status_code == 422 and "mixes currencies" in r.json()["detail"]
    future = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    assert client.post(f"/api/monetization/{a.id}/import", json={"csv": f"date,gross\n{future},5"}).status_code == 422


def test_revenue_import_joins_usage_for_arpdau_ecpm_arppu_and_per_session(client, owner, db):
    a = own(db)
    ds = days(3)
    usage = "date,dau,mau,sessions,playtime_seconds\n" + "\n".join(f"{d},100,1000,300,60000" for d in ds[:2])
    client.post(f"/api/usage/{a.id}/import", json={"csv": usage, "preview": False})
    csv = "date,stream,network,ad_format,gross,proceeds,impressions,payers\n" + "\n".join(
        f"{d},ads,AdMob,rewarded,,10,5000,\n{d},iap,,,20,14,,4" for d in ds)
    prev = client.post(f"/api/monetization/{a.id}/import", json={"csv": csv, "source": "Mixed", "currency": "usd"}).json()
    assert prev["preview"] and prev["rows"] == 6 and prev["streams"] == ["ads", "iap"] and prev["currency"] == "USD"
    assert client.get(f"/api/monetization/{a.id}/metrics").json()["series"] == []      # preview saves nothing
    client.post(f"/api/monetization/{a.id}/import", json={"csv": csv, "source": "Mixed", "preview": False})
    m = client.get(f"/api/monetization/{a.id}/metrics").json()
    s = m["summary"]
    assert s["revenue"] == 90.0 and s["ads"] == 30.0 and s["iap"] == 60.0       # ads use proceeds (no gross), IAP uses gross
    assert s["arpdau"] == 0.3                    # only the 2 days that have DAU: (30 + 30) / 200
    assert s["ad_arpdau"] == 0.1 and s["ad_per_session"] == round(20 / 600, 4)
    assert s["ad_per_minute"] == round(20 / 2000, 4)                          # 2 days × 1000 minutes
    assert s["ecpm"] == 2.0 and s["impressions_per_dau"] == 50.0
    assert s["arppu"] == 5.0 and s["payer_rate"] == 4.0
    assert s["fees"] == 18.0 and s["fee_rate_pct"] == 30.0                    # IAP gross 60 − proceeds 42
    assert [x["stream"] for x in s["mix"]] == ["iap", "ads"] and s["mix"][0]["share_pct"] == round(60 / 90 * 100, 2)
    assert m["by_network"][0]["key"] == "AdMob" and m["by_format"][0]["key"] == "rewarded"
    assert m["by_month"][0]["mau"] == 1000
    day3 = m["series"][-1]
    assert day3["dau"] is None and day3["arpdau"] is None                     # no usage that day: unknown, not zero


def test_worldwide_rows_win_over_country_rows_and_country_filter(client, owner, db):
    a = own(db)
    d = days(2)[0]
    csv = f"date,country,stream,gross\n{d},,iap,100\n{d},PK,iap,30\n{d},US,iap,70"
    client.post(f"/api/monetization/{a.id}/import", json={"csv": csv, "preview": False})
    assert client.get(f"/api/monetization/{a.id}/metrics").json()["summary"]["revenue"] == 100.0
    assert client.get(f"/api/monetization/{a.id}/metrics?country=pk").json()["summary"]["revenue"] == 30.0
    by = client.get(f"/api/monetization/{a.id}/metrics").json()["by_country"]
    assert [b["key"] for b in by] == ["US", "PK"] and by[0]["share_pct"] == 70.0


def test_only_own_apps_and_members_can_import(client, owner, db):
    comp = own(db, "Rival", kind="competitor")
    r = client.post(f"/api/monetization/{comp.id}/import", json={"csv": "date,gross\n2024-01-01,5"})
    assert r.status_code == 404


def test_market_mix_estimates_and_ad_networks(client, owner, db):
    pub = Publisher(store="google_play", external_id="studio", name="Studio")
    db.add(pub); db.flush()
    g1 = own(db, "Hybrid Game", kind=None, publisher_id=pub.id)
    g2 = own(db, "Iap Game", kind=None, genre="Puzzle")
    g3 = own(db, "Unchecked", kind=None)
    hour = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    for i, g in enumerate((g1, g2, g3), 1):
        db.add(RankSnapshot(captured_hour=hour, store="google_play", country="pk", category_id="GAME", chart="grossing", rank=i, app_id=g.id))
    db.add(AppMonetization(app_id=g1.id, store="google_play", contains_ads=True, has_iap=True, iap_range="$0.99 - $49.99 per item", top_iaps=[], price_text="Free"))
    db.add(AppMonetization(app_id=g2.id, store="google_play", contains_ads=False, has_iap=True, iap_range="", top_iaps=[], price_text="Free"))
    db.add(AppgazersEstimate(app_id=g1.id, status="estimated", revenue_mid=1000, revenue_low=500, revenue_high=2000, downloads_mid=500))
    db.add(AppAdsScan(publisher_id=pub.id, state="ok", summary={"networks": [{"name": "AppLovin", "kind": "ad_network", "direct_count": 2},
                                                                             {"name": "x.com", "kind": "other", "direct_count": 1}]}))
    db.commit()
    m = client.get("/api/monetization/market?store=google_play&country=pk&chart=grossing").json()
    assert [g["model"] for g in m["games"]] == ["hybrid", "iap_only", "unknown"]
    assert m["games"][0]["estimate"]["rpd"] == 2.0 and m["games"][0]["facts"]["iap_range"].startswith("$0.99")
    assert m["mix"]["checked"] == 2 and m["mix"]["contains_ads_pct"] == 50.0 and m["mix"]["has_iap_pct"] == 100.0
    assert m["estimates"]["games_estimated"] == 1
    n = client.get("/api/monetization/ad-networks?store=google_play&country=pk").json()
    assert n["with_file"] == 1 and n["networks"] == [{"network": "AppLovin", "studios": 1, "share_pct": 100.0, "examples": ["Hybrid Game"]}]


def test_refresh_facts_saves_play_and_app_store_listing_facts(owner, db):
    p = own(db, "Play Game", kind="competitor", external_id="com.play.game")
    i = own(db, "Ios Game", kind="competitor", store="ios", external_id="123")
    gone = own(db, "Gone", kind="competitor", store="ios", external_id="999")
    briefs = lambda pkgs, cc: {"com.play.game": {"contains_ads": True, "has_iap": True, "iap_range": "$1.99 - $9.99 per item"}}

    def details(ext, cc):
        if ext == "999":
            return {"available": False}
        return {"available": True, "monetization": {"has_iap": True, "price_text": "Free",
                                                    "top_iaps": [{"name": "VIP", "price": "$4.99", "subscription": True}, {"name": "Gems", "price": "$0.99"}]}}
    out = refresh_facts(db, play_briefs=briefs, appstore_details=details)
    assert out == {"play": 1, "ios": 1, "unavailable": 1, "errors": 0}
    fp, fi = db.get(AppMonetization, p.id), db.get(AppMonetization, i.id)
    assert fp.contains_ads is True and fp.iap_range == "$1.99 - $9.99 per item"
    assert fi.contains_ads is None and fi.has_subscription is True and fi.top_iaps[0]["name"] == "VIP"
    assert db.get(AppMonetization, gone.id).status == "unavailable"
    assert refresh_facts(db, play_briefs=briefs, appstore_details=details)["play"] == 0     # fresh facts are not re-fetched


def test_competitors_show_estimate_next_to_your_actual_30_days(client, owner, db):
    mine = own(db)
    rival = own(db, "Rival", kind="competitor")
    db.add(AppgazersEstimate(app_id=rival.id, status="estimated", revenue_mid=3000, downloads_mid=1000))
    db.commit()
    d = days(2)[0]
    client.post(f"/api/monetization/{mine.id}/import", json={"csv": f"date,stream,gross\n{d},iap,40\n{d},ads,10", "preview": False})
    rows = {r["name"]: r for r in client.get("/api/monetization/competitors").json()["data"]}
    assert rows["My Game"]["actual_30d"]["revenue"] == 50.0 and rows["My Game"]["actual_30d"]["in_app"] == 40.0
    assert rows["Rival"]["estimate"]["rpd"] == 3.0 and rows["Rival"]["actual_30d"] is None
