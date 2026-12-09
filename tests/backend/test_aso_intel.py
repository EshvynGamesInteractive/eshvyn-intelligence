"""ASO Intelligence: traffic score, opportunity, image helpers, listing audit, search terms, search ads (offline)."""
import datetime as dt
import struct
import zlib

import pytest

from app import aso_intel as ai
from app.models import App, KeywordRank, Publisher, PublisherAdActivity, TrackedApp, TrackedKeyword, User


@pytest.fixture(autouse=True)
def _clear_cache():
    ai._cache.clear()
    yield
    ai._cache.clear()


def _fake_suggest(table):
    return lambda prefix, country="us": table.get(prefix, [])


def test_traffic_score_from_autocomplete_depth(monkeypatch):
    table = {"l": ["ludo", "lidl"], "c": ["candy crush", "car games"], "ca": ["candy crush"], "car": ["car games", "car parking"],
             "carr": ["carrom pool", "carrom board"]}
    monkeypatch.setattr(ai, "play_suggest", _fake_suggest(table))
    top = ai.traffic("ludo", "google_play", "pk")
    assert top["score"] == 100 and top["prefix"] == "l" and top["position"] == 1
    mid = ai.traffic("car parking", "google_play", "pk")
    assert mid["prefix"] == "car" and mid["position"] == 2 and 40 < mid["score"] < 90
    head = ai.traffic("carrom", "google_play", "pk")       # only longer searches starting with it are suggested
    assert head["prefix"] == "carr" and "Not suggested on its own" in head["note"] and head["score"] > 0
    none = ai.traffic("zzqx puzzle", "google_play", "pk")
    assert none["score"] == 0 and none["prefix"] is None


def test_short_word_floor(monkeypatch):
    monkeypatch.setattr(ai, "play_suggest", _fake_suggest({"cat": ["cat games", "cat"]}))
    r = ai.traffic("cat", "google_play", "us")
    assert r["score"] == 24 and r["prefix"] == "cat"


def test_opportunity_formula():
    assert ai.opportunity(100, 0) == 100 and ai.opportunity(0, 0) == 0
    assert ai.opportunity(64, 36) == 64 and ai.opportunity(None, 10) is None


def _png(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def test_png_decoder_and_size_sniffing():
    w, h, px = ai.decode_png(_png(4, 3, (200, 30, 30)))
    assert (w, h) == (4, 3) and px[0] == (200, 30, 30, 255) and len(px) == 12
    assert ai.png_size(_png(10, 20, (0, 0, 0))) == (10, 20)
    jpeg = b"\xff\xd8\xff\xc0\x00\x11\x08" + struct.pack(">HH", 696, 392) + b"\x03" + b"\x00" * 9
    assert ai.png_size(jpeg) == (392, 696)
    assert ai.small_image_url("https://play-lh.googleusercontent.com/abc=w526-h296") == "https://play-lh.googleusercontent.com/abc=s16"
    assert ai.small_image_url("https://is1-ssl.mzstatic.com/x/AppIcon.png/512x512bb.jpg").endswith("/16x16bb.png")


def _seed(db):
    pub = Publisher(store="google_play", external_id="d", name="Dev")
    db.add(pub)
    db.flush()
    mine = App(store="google_play", external_id="com.me.ludo", name="My Ludo", primary_genre_id="GAME_BOARD", primary_genre="Board",
               publisher_id=pub.id, rating_count=10, icon_url="https://x/icon", screenshots=["https://x/1"],
               description="Play ludo with friends. Ludo offline board game.\nFun dice game.")
    peers = [App(store="google_play", external_id=f"com.peer.{i}", name=f"Peer {i}", primary_genre_id="GAME_BOARD", primary_genre="Board",
                 publisher_id=pub.id, rating_count=1000 * (i + 1), icon_url=f"https://x/p{i}", screenshots=[f"https://x/s{i}{k}" for k in range(6)],
                 description=" ".join(["multiplayer tournament dice board classic"] * 20)) for i in range(4)]
    db.add_all([mine, *peers])
    db.flush()
    return mine, peers, pub


def test_listing_audit_endpoint(client, owner, db, monkeypatch):
    mine, peers, _ = _seed(db)
    user = db.query(User).first()
    db.add(TrackedApp(org_id=user.org_id, app_id=mine.id, kind="own", added_by=user.id))
    for term in ("ludo", "carrom", "cat"):
        db.add(TrackedKeyword(org_id=user.org_id, term=term, store="google_play", country="pk", created_by=user.id))
    # a category leader ranks top-10 for "carrom" -> relevant to this Board game; "cat" relates to nothing here
    db.add(KeywordRank(term="carrom", store="google_play", country="pk", captured_hour=dt.datetime(2026, 11, 27, 9), app_id=peers[0].id, position=3))
    db.commit()
    colors = {"https://x/icon": (220, 40, 40), "https://x/p0": (225, 45, 40)}
    monkeypatch.setattr(ai, "icon_features", lambda url: {"avg_rgb": colors.get(url, (20, 60, 200)), "avg_hex": "#000000", "brightness": 0.5,
                                                          "contrast": 0.8, "saturation": 0.6, "dominant": [{"color": "red", "share": 0.7}],
                                                          "transparent_share": 0} if url else None)
    monkeypatch.setattr(ai, "screenshot_orientation", lambda urls: {"portrait": len(urls[:4])} if urls else {})
    # mine: one phone set of 3; leaders: phone set of 5 plus a bigger-looking tablet set of 4 (total 9)
    sets = {mine.external_id: [{"width": 1080, "height": 1920, "count": 3, "orientation": "portrait"}]}
    for p in peers:
        sets[p.external_id] = [{"width": 1080, "height": 1920, "count": 5, "orientation": "portrait"},
                               {"width": 2560, "height": 1600, "count": 4, "orientation": "landscape"}]
    monkeypatch.setattr(ai, "play_screenshot_sets", lambda pkgs, country="us": {k: v for k, v in sets.items() if k in pkgs})
    d = client.get(f"/api/aso-intel/listing-audit/{mine.id}").json()
    kw = {k["term"]: k for k in d["metadata"]["keywords"]}
    assert set(kw) == {"ludo", "carrom"} and d["keywords_not_relevant"] == ["cat"]
    assert kw["ludo"]["why"] == "its words appear in the listing" and kw["carrom"]["why"] == "apps in its category rank for it"
    assert kw["ludo"]["description_mentions"] == 2 and kw["ludo"]["in_title"] is True
    texts = " ".join(r["text"] for r in d["recommendations"])
    assert "“cat”" not in texts and "“carrom”" in texts
    assert d["icon"]["vs_peers"]["closest"]["name"] == "Peer 0"
    sh = d["screenshots"]
    assert sh["main_set"] == 3 and sh["peer_median"] == 5 and sh["peer_total_median"] == 6
    assert "Main screenshot set has 3 images vs 5" in texts
    assert "multiplayer" in d["description"]["missing_category_terms"]


def test_keyword_relevance_rules():
    app = App(store="google_play", external_id="x", name="Ragdoll Break", description="Smash the ragdoll stickman", primary_genre="Action", genres=[])
    assert ai.keyword_relevance("ragdoll", app, set(), set()) == "its words appear in the listing"
    assert ai.keyword_relevance("supermarket", app, set(), set()) is None
    assert ai.keyword_relevance("cat", app, {"cat"}, set()) == "the app ranks for it"
    assert ai.keyword_relevance("racing", app, set(), {"racing"}) == "apps in its category rank for it"


def test_search_terms_import_play_and_apple_formats(client, owner, db):
    mine, _, _ = _seed(db)
    user = db.query(User).first()
    path = f"/api/aso-intel/search-terms/{mine.id}/import"
    play = "Search term,Store listing visitors,Store listing acquirers\nludo,5000,1000\nludo game,2000,300\nTotal,7000,1300\n"
    assert client.post(path, json={"csv": play}).status_code == 404     # not own yet
    db.add(TrackedApp(org_id=user.org_id, app_id=mine.id, kind="own", added_by=user.id))
    db.commit()
    prev = client.post(path, json={"csv": play}).json()
    assert prev["preview"] and prev["terms"] == 2 and prev["installs"] == 1300   # the Total row is skipped
    assert client.post(path, json={"csv": play, "preview": False}).json()["preview"] is False
    org = client.get(f"/api/aso-intel/search-terms/{mine.id}?kind=organic").json()
    assert org["terms"][0]["term"] == "ludo" and org["terms"][0]["conversion"] == 0.2 and round(org["summary"]["top3_share"], 2) == 1.0
    asa = ("Report: Search terms\nDate range: Nov 1 - Nov 7\n\nSearch Term,Impressions,Taps,Installs (Tap-Through),Spend,Currency\n"
           "ludo,10000,500,100,250.00,USD\nludo king,4000,100,10,80.00,USD\n")
    r = client.post(path, json={"csv": asa, "source": "apple_search_ads", "preview": False}).json()
    assert r["kind"] == "paid" and r["installs"] == 110 and r["spend"] == 330.0
    paid = client.get(f"/api/aso-intel/search-terms/{mine.id}?kind=paid").json()
    t = paid["terms"][0]
    assert t["term"] == "ludo" and t["cpt"] == 0.5 and t["cpi"] == 2.5 and round(t["ttr"], 2) == 0.05
    assert paid["summary"]["cpi"] == 3.0
    bad = client.post(path, json={"csv": "Search term,Installs\nludo,abc\n"})
    assert bad.status_code == 422
    dup = client.post(path, json={"csv": "Date,Search term,Installs\n2026-11-01,ludo,1\n2026-11-01,ludo,2\n"})
    assert dup.status_code == 422 and "Duplicate" in dup.json()["detail"]


def test_search_ads_competitors(client, owner, db, monkeypatch):
    mine, peers, pub = _seed(db)
    other = Publisher(store="google_play", external_id="o", name="Other Dev")
    db.add(other)
    db.flush()
    peers[1].publisher_id = other.id
    hour = dt.datetime.utcnow().replace(minute=0, second=0, microsecond=0)
    for i, a in enumerate([peers[0], peers[1], mine], 1):
        db.add(KeywordRank(term="ludo", store="google_play", country="pk", captured_hour=hour, app_id=a.id, position=i))
    db.add(PublisherAdActivity(publisher_id=pub.id, status="matched", advertiser_name="Dev Ltd", advertiser_id="AR1",
                               regions={"us": [10, 20], "pk": [5, 5]}, formats={"video": 3}))
    db.add(PublisherAdActivity(publisher_id=other.id, status="no_match", query="Other Dev"))
    db.commit()
    monkeypatch.setattr(ai, "traffic", lambda t, s, c: {"score": 80, "label": "Very high", "note": ""})
    r = client.get("/api/aso-intel/search-ads?term=ludo&store=google_play&country=pk").json()
    assert [x["position"] for x in r["results"]] == [1, 2, 3]
    assert r["summary"]["checked"] == 3 and r["summary"]["advertising"] == 2 and r["summary"]["paid_pressure"] == 67
    assert r["results"][1]["ads"]["status"] == "no_match"
