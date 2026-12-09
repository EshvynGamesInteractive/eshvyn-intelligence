"""App Intelligence endpoints: revenue per download, market share, SDK adoption, explorer sorts (offline)."""
import datetime as dt

from app.models import App, AppAdsScan, AppgazersEstimate, Publisher, RankSnapshot


def _seed(db):
    hour = dt.datetime(2026, 11, 27, 9)
    p1 = Publisher(store="google_play", external_id="d1", name="Studio One")
    p2 = Publisher(store="google_play", external_id="d2", name="Studio Two")
    db.add_all([p1, p2])
    db.flush()
    apps = []
    for i, (pub, name) in enumerate([(p1, "Alpha"), (p1, "Beta"), (p2, "Gamma"), (p2, "Delta")], 1):
        a = App(store="google_play", external_id=f"com.x.{name.lower()}", name=name, publisher_id=pub.id, primary_genre="Casual")
        db.add(a)
        db.flush()
        db.add(RankSnapshot(store="google_play", country="pk", category_id="GAME", chart="free", captured_hour=hour,
                            rank=i, app_id=a.id, device="android", source_key="test"))
        apps.append(a)
    e = lambda app, **k: AppgazersEstimate(app_id=app.id, period_label="Oct 28 – Nov 27, 2026", **k)
    db.add_all([
        e(apps[0], status="estimated", revenue_low=100, revenue_high=300, revenue_mid=200, downloads_low=50, downloads_high=150, downloads_mid=100),
        e(apps[1], status="estimated", revenue_low=10, revenue_high=30, revenue_mid=20, downloads_low=None, downloads_high=None, downloads_mid=None,
          downloads_display="< 5K"),
        e(apps[2], status="estimated", revenue_low=400, revenue_high=1200, revenue_mid=800, downloads_low=200, downloads_high=600, downloads_mid=400),
        e(apps[3], status="below_floor", revenue_display="< $5K", downloads_mid=100, downloads_display="50 – 150"),
    ])
    db.add(AppAdsScan(publisher_id=p1.id, website="https://one.example", state="ok",
                      summary={"state": "ok", "platforms": 10, "networks": [
                          {"key": "admob", "name": "Google AdMob / Ad Manager", "kind": "sdk", "direct_count": 2},
                          {"key": "pubmatic", "name": "PubMatic", "kind": "exchange", "direct_count": 1}]}))
    db.add(AppAdsScan(publisher_id=p2.id, website="", state="no_website", summary={"state": "no_website"}))
    db.commit()
    return apps


def test_revenue_per_download_skips_open_ended_bands(client, owner, db):
    apps = _seed(db)
    r = client.get("/api/app-intel/revenue-per-download?store=google_play&country=pk&chart=free").json()
    by = {x["name"]: x for x in r["data"]}
    assert by["Alpha"]["rpd"] == 2.0 and by["Gamma"]["rpd"] == 2.0
    assert round(by["Alpha"]["rpd_low"], 3) == round(100 / 150, 3) and by["Alpha"]["rpd_high"] == 6.0
    assert by["Beta"]["status"] == "open_band" and "rpd" not in by["Beta"]
    assert by["Delta"]["status"] == "below_floor"
    assert r["meta"]["covered"] == 2 and r["meta"]["chart_size"] == 4
    assert r["summary"]["median_rpd"] == 2.0


def test_market_share_sums_to_one_per_metric(client, owner, db):
    _seed(db)
    r = client.get("/api/app-intel/market-share?store=google_play&country=pk&chart=free").json()
    assert round(sum(a["revenue_share"] for a in r["apps"]), 6) == 1.0
    pubs = {p["publisher"]["name"]: p for p in r["publishers"]}
    assert round(pubs["Studio Two"]["revenue_share"], 3) == round(800 / 1020, 3)  # Delta counts as ~$0 revenue
    assert r["summary"]["hhi_revenue"] == round(((220 / 1020) ** 2 + (800 / 1020) ** 2) * 10000)


def test_sdk_adoption_counts_only_sdk_networks(client, owner, db):
    _seed(db)
    r = client.get("/api/app-intel/sdk?store=google_play&country=pk&chart=free").json()
    assert [n["key"] for n in r["networks"]] == ["admob"]
    assert r["networks"][0]["apps"] == 2 and r["networks"][0]["adoption"] == 1.0
    assert r["states"] == {"ok": 2, "no_website": 2}
    assert r["meta"]["covered"] == 2


def test_explorer_sorts_by_last_viewed(client, owner, db):
    apps = _seed(db)
    apps[2].last_viewed_at = dt.datetime(2026, 11, 27, 12)
    db.commit()
    r = client.get("/api/apps?sort=last_viewed&order=desc&page_size=2").json()
    assert r["data"][0]["name"] == "Gamma"
