import datetime as dt
import json

from app import ad_libraries as al
from app.models import AdResearchCreative, Publisher, PublisherAdActivity

TODAY = dt.date.today()


class Resp:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status
        self.content = json.dumps(body).encode()

    def json(self):
        return self.body


def test_names_match_ignores_suffixes_but_needs_a_distinctive_word():
    assert al.names_match("Dream Games", "Dream Games Publishing Ltd")
    assert al.names_match("CENTURY GAMES PTE. LTD.", "Century Games")
    assert not al.names_match("Games", "Super Games Inc")                 # nothing distinctive
    assert not al.names_match("Dream Games", "Dreamscape Games")
    assert not al.names_match("Rovio", "")


def meta_ad(i, page, stop=None, media_body="Play now"):
    return {"id": str(i), "page_id": "77", "page_name": page, "ad_delivery_start_time": "2026-10-01T10:00:00+0000",
            "ad_delivery_stop_time": stop, "ad_creative_bodies": [media_body], "ad_creative_link_titles": ["Royal Match"],
            "publisher_platforms": ["FACEBOOK", "AUDIENCE_NETWORK"], "eu_total_reach": 120000}


def test_meta_search_keeps_token_out_of_stored_links_and_maps_errors():
    calls = []

    def get(url, params=None, timeout=None):
        calls.append(params)
        media = params["media_type"]
        return Resp({"data": [meta_ad(1 if media == "VIDEO" else 2, "Dream Games")]})
    ads = al.meta_search("SECRET", "Dream Games", get=get, today=TODAY)
    assert {a["format"] for a in ads} == {"video", "image"} and len(calls) == 2
    a = ads[0]
    assert "SECRET" not in json.dumps(ads) and a["url"].startswith("https://www.facebook.com/ads/library/?id=")
    assert a["platforms"] == ["Facebook", "Audience Network"] and a["reach"] == 120000 and a["last"] == TODAY.isoformat()
    assert calls[0]["ad_reached_countries"] == "['ALL']" and calls[0]["ad_type"] == "ALL"
    for code, kind in ((190, "auth"), (613, "rate_limited")):
        try:
            al.meta_search("T", "x", get=lambda *a, **k: Resp({"error": {"code": code, "message": "m"}}, 400))
            assert False
        except al.LibraryError as e:
            assert e.kind == kind


def test_tiktok_search_paginates_and_reads_both_spellings():
    pages = [
        {"data": {"ads": [{"ad": {"id": 5, "first_shown_date": 20261001, "last_shown_date": 20261020, "status": "active",
                                  "videos": [{"url": "https://cdn.example/v.mp4"}], "reach": {"unique_user_seen": "11K"}},
                           "advertiser": {"buisness_id": 9, "business_name": "Dream Games"}}],
                  "has_more": "true", "search_id": "S1"}, "error": {"code": "ok"}},
        {"data": {"ads": [{"ad": {"id": 6, "first_shown_date": "20261005", "last_shown_date": "20261006",
                                  "image_urls": ["https://cdn.example/i.jpg"], "reach": {"unique_users_seen": "2K"}},
                           "advertiser": {"business_id": 9, "business_name": "Dream Games"}}],
                  "has_more": False}, "error": {"code": "ok"}},
    ]
    bodies = []

    def post(url, params=None, json=None, timeout=None, headers=None):
        bodies.append(json)
        return Resp(pages[len(bodies) - 1])
    ads = {a["id"]: a for a in al.tiktok_search("tok", "Dream Games", post=post, today=TODAY)}
    assert ads["5"]["format"] == "video" and ads["5"]["reach"] == "11K" and ads["5"]["advertiser_id"] == "9"
    assert ads["6"]["format"] == "image" and ads["6"]["first"] == "2026-10-05" and ads["6"]["reach"] == "2K"
    assert bodies[1]["search_id"] == "S1" and "search_id" not in bodies[0]
    try:
        al.tiktok_token("k", "s", post=lambda *a, **k: Resp({"error": "invalid_client"}, 401))
        assert False
    except al.LibraryError as e:
        assert e.kind == "auth"


def test_each_user_saves_their_own_key_and_ads_stay_in_their_workspace(client, owner, db, monkeypatch):
    from app.models import AdLibraryCredential, AdLibraryLookup, Organization, User
    from app.routers import advertising_intel as ai
    from app.secret_box import seal, unseal
    monkeypatch.setattr(al.time, "sleep", lambda s: None)
    p = Publisher(store="google_play", external_id="dream", name="Dream Games")
    q = Publisher(store="google_play", external_id="other", name="Lonely Studio")
    db.add_all([p, q]); db.flush()
    db.add_all([PublisherAdActivity(publisher_id=p.id, status="matched", advertiser_name="Dream Games Publishing Ltd"),
                PublisherAdActivity(publisher_id=q.id, status="no_match")])
    db.commit()
    tokens_seen = []

    def get(url, params=None, timeout=None):
        tokens_seen.append(params["access_token"])
        if params["access_token"] == "BAD-TOKEN-1234":
            return Resp({"error": {"code": 190, "message": "bad"}}, 400)
        term = params["search_terms"]
        base = abs(hash(term + params["media_type"])) % 10**8
        return Resp({"data": [meta_ad(base, "Dream Games"), meta_ad(base + 1, "Someone Else Media")]})
    monkeypatch.setattr(al.httpx, "get", get)

    # Wrong key is refused and nothing is stored; a good key is stored encrypted with only a hint shown.
    r = client.put("/api/advertising/libraries/meta/key", json={"token": "BAD-TOKEN-1234"})
    assert r.status_code == 422 and "expired" in r.json()["detail"] and db.query(AdLibraryCredential).count() == 0
    assert client.put("/api/advertising/libraries/tiktok/key", json={"client_key": "k"}).status_code == 422
    r = client.put("/api/advertising/libraries/meta/key", json={"token": "OWNER-SECRET-9876"}).json()
    assert r["saved"] and r["status"] == "ok" and r["hint"] == "…9876"
    cred = db.query(AdLibraryCredential).one()
    db.refresh(cred)
    assert "OWNER-SECRET" not in cred.secret and unseal(cred.secret) == {"token": "OWNER-SECRET-9876"}
    lib = client.get("/api/advertising/libraries").json()
    assert "OWNER-SECRET" not in json.dumps(lib) and lib["libraries"][0]["configured"] and lib["libraries"][0]["hint"] == "…9876"

    # Scan with the owner's own key: only Dream Games ads, into the owner's workspace.
    out = client.post("/api/advertising/libraries/scan", json={"network": "meta"}).json()
    assert out["status"] == "ok" and out["studios_checked"] == 2 and out["studios_matched"] == 1
    assert set(tokens_seen[1:]) == {"OWNER-SECRET-9876"}
    owner_org = db.query(User).filter_by(email="owner@example.com").one().org_id
    rows = [r.payload for r in db.query(AdResearchCreative).filter_by(org_id=owner_org).all()]
    assert rows and {r["network"] for r in rows} == {"Meta"} and all(r["advertiser"] == "Dream Games" for r in rows)
    assert all("SECRET" not in json.dumps(r) for r in rows) and rows[0]["placement"] == "Facebook, Audience Network"
    nets = {g["name"]: g["creatives"] for g in client.get("/api/advertising/analysis").json()["groups"]["network"]}
    assert nets["Meta"] == len(rows)

    # Another workspace with its own key: its ads land only there, made with its own token.
    other = Organization(name="Other Studio"); db.add(other); db.flush()
    stranger = User(org_id=other.id, email="x@other.com", name="X", password_hash="x", role="owner"); db.add(stranger); db.flush()
    db.add(AdLibraryCredential(user_id=stranger.id, network="meta", org_id=other.id, secret=seal({"token": "OTHER-TOKEN-5555"}),
                               hint="…5555", status="ok", message=""))
    db.commit()
    tokens_seen.clear()
    ai.scan_ad_libraries(db)
    assert "OTHER-TOKEN-5555" in tokens_seen and "OWNER-SECRET-9876" in tokens_seen
    assert db.query(AdResearchCreative).filter_by(org_id=other.id).count() == len(rows)
    assert db.query(AdResearchCreative).filter_by(org_id=owner_org).count() == len(rows)      # no duplicates
    assert db.query(AdLibraryLookup).filter_by(user_id=stranger.id).count() == 2

    # A teammate sees that someone on the team is connected, but has no key of their own.
    client.cookies.clear()
    client.post("/api/auth/register", json={"email": "mate@example.com", "password": "correct-horse-2", "name": "Mate"})
    mate = client.get("/api/advertising/libraries").json()["libraries"][0]
    assert mate["configured"] is False and mate["teammates_connected"] == 1 and mate["studios_checked"] == 0
    assert client.post("/api/advertising/libraries/scan", json={"network": "meta"}).status_code == 422

    # An expired key is marked and skipped by the daily job until saved again; removing a key keeps the ads.
    c2 = db.get(AdLibraryCredential, (stranger.id, "meta")); c2.secret = seal({"token": "BAD-TOKEN-1234"}); db.commit()
    res = ai.scan_ad_libraries(db)
    bad = [x for x in res["runs"] if x["user_id"] == stranger.id][0]
    db.refresh(c2)
    assert bad["status"] == "auth" and c2.status == "auth"
    assert all(x["user_id"] != stranger.id for x in ai.scan_ad_libraries(db)["runs"])
    client.cookies.clear()
    client.post("/api/auth/login", json={"email": "owner@example.com", "password": "correct-horse-1"})
    assert client.delete("/api/advertising/libraries/meta/key").json()["deleted"]
    assert db.query(AdResearchCreative).filter_by(org_id=owner_org).count() == len(rows)
    assert client.get("/api/advertising/libraries").json()["libraries"][0]["configured"] is False
