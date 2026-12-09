import datetime as dt

from app.models import App, PlayListing, Publisher, RankSnapshot
from app.routers import pk_studios


def pub(db, name, country=None, source="unknown", store="google_play", **kw):
    p = Publisher(store=store, external_id=name.lower().replace(" ", "."), name=name, country=country, country_source=source, **kw)
    db.add(p); db.flush()
    return p


def game(db, p, name, released, ratings=100, installs=None, rank_pk=None):
    a = App(store=p.store, external_id=f"com.{name.lower().replace(' ', '')}", name=name, publisher_id=p.id, is_game=True,
            primary_genre="Action", rating=4.0, rating_count=ratings, release_date=released)
    db.add(a); db.flush()
    if installs:
        db.add(PlayListing(app_id=a.id, installs=f"{installs}+", min_installs=installs, max_installs=installs))
    if rank_pk:
        db.add(RankSnapshot(store=p.store, country="pk", category_id="GAME", chart="free", captured_hour=dt.datetime(2026, 12, 1, 9), app_id=a.id, rank=rank_pk))
    return a


def test_publishers_ranked_and_review_overrides(client, owner, db):
    lahore = pub(db, "Lahore Games", "PK", "google_play_legal_address")
    kar = pub(db, "Karachi Studio", "PK", "matched_google_play_developer_name")
    foreign = pub(db, "Not Pakistani", "PK", "matched_google_play_developer_name")
    ios_only = pub(db, "Islamabad iOS", store="ios")
    game(db, lahore, "Ludo Battle", dt.date(2024, 1, 1), installs=1_000_000, rank_pk=3)
    game(db, lahore, "Carrom Pro", dt.date(2025, 6, 1), installs=50_000)
    game(db, kar, "Bus Sim", dt.date(2023, 1, 1), installs=5_000_000)
    game(db, foreign, "Other", dt.date(2023, 1, 1))
    game(db, ios_only, "Truck PK", dt.date(2025, 1, 1))
    db.commit()
    r = client.get("/api/pakistan/publishers").json()
    names = [x["name"] for x in r["data"]]
    assert names[:2] == ["Lahore Games", "Karachi Studio"]            # charting in PK ranks first, then installs
    top = r["data"][0]
    assert top["charting_pk_now"] == 1 and top["best_pk_rank_now"] == 3 and top["installs"] == 1_050_000 and top["games"] == 2
    assert top["source_label"].startswith("Google Play trader address")
    # team says "Not Pakistani" is in Singapore, and confirms the iOS-only studio is Pakistani
    assert client.put(f"/api/pakistan/publishers/{foreign.id}/review", json={"country": "SG", "note": "Singapore office"}).status_code == 200
    client.put(f"/api/pakistan/publishers/{ios_only.id}/review", json={"country": "PK", "evidence_url": "https://example.com/about"})
    names = [x["name"] for x in client.get("/api/pakistan/publishers").json()["data"]]
    assert "Not Pakistani" not in names and "Islamabad iOS" in names
    assert client.put(f"/api/pakistan/publishers/{foreign.id}/review", json={"country": "pk"}).status_code == 422
    client.delete(f"/api/pakistan/publishers/{foreign.id}/review")
    assert "Not Pakistani" in [x["name"] for x in client.get("/api/pakistan/publishers").json()["data"]]


def test_developers_cadence_and_candidates(client, owner, db):
    p = pub(db, "Lahore Games", "PK", "google_play_legal_address")
    for i, d in enumerate([dt.date(2022, 1, 1), dt.date(2022, 3, 2), dt.date(2022, 5, 1)]):
        game(db, p, f"G{i}", d)
    c1 = pub(db, "Pixel Forge (SMC-Private) Limited", website="https://pixelforge.pk/")
    c2 = pub(db, "Charting Only Studio")
    game(db, c2, "Hit", dt.date(2025, 1, 1), rank_pk=10)
    pub(db, "Random US LLC")
    db.commit()
    d = client.get("/api/pakistan/developers").json()["data"][0]
    assert d["median_days_between_releases"] == 60 and d["first_release"] == "2022-01-01" and d["games"] == 3
    cands = client.get("/api/pakistan/candidates").json()["data"]
    assert [c["name"] for c in cands] == ["Pixel Forge (SMC-Private) Limited", "Charting Only Studio"]
    assert ".pk website" in cands[0]["signals"] and any("SMC" in s for s in cands[0]["signals"])


def test_check_address_sets_country_from_play(client, owner, db, monkeypatch):
    p = pub(db, "Unknown Studio")
    game(db, p, "Rickshaw Run", dt.date(2025, 1, 1))
    ios = pub(db, "Apple Only", store="ios")
    db.commit()
    monkeypatch.setattr(pk_studios, "_briefs", lambda pkgs, country: {pkgs[0]: {"developer_country": "PK", "developer_legal_name": "Unknown Studio (Pvt) Ltd"}})
    r = client.post("/api/pakistan/publishers/check-address", json={"publisher_ids": [p.id, ios.id]}).json()
    assert r["pakistani"] == 1 and r["skipped"][0]["name"] == "Apple Only"
    assert "Unknown Studio" in [x["name"] for x in client.get("/api/pakistan/publishers").json()["data"]]
