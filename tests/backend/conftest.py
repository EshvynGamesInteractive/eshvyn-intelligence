import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["ESHVYN_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ESHVYN_SECRET_KEY"] = "test-secret"
os.environ["ESHVYN_COLLECT_REQUESTS_PER_SECOND"] = "0"
os.environ["ESHVYN_SCHEDULER_ENABLED"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.reference import seed_reference  # noqa: E402


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = SessionLocal()
    seed_reference(s)
    yield s
    s.close()


@pytest.fixture()
def client(db):
    with TestClient(create_app(create_tables=False)) as c:
        yield c


@pytest.fixture()
def owner(client):
    r = client.post("/api/auth/register", json={"email": "owner@example.com", "password": "correct-horse-1", "name": "Owner"})
    assert r.status_code == 200, r.text
    return r.json()


RSS_FIXTURE = {"feed": {"entry": [
    {"im:name": {"label": "Ludo Battle"}, "id": {"attributes": {"im:id": "111", "im:bundleId": "com.x.ludo"}},
     "im:artist": {"label": "Lahore Games", "attributes": {"href": "https://apps.apple.com/pk/developer/lahore/id900?uo=2"}},
     "category": {"attributes": {"im:id": "7004", "label": "Board"}},
     "im:price": {"attributes": {"amount": "0.00", "currency": "PKR"}},
     "im:image": [{"label": "https://img/1.png"}], "im:releaseDate": {"label": "2024-01-02T00:00:00-07:00"}},
    {"im:name": {"label": "Block Puzzle"}, "id": {"attributes": {"im:id": "222", "im:bundleId": "com.y.puzzle"}},
     "im:artist": {"label": "Puzzle Co", "attributes": {"href": "https://apps.apple.com/pk/developer/p/id901?uo=2"}},
     "category": {"attributes": {"im:id": "7012", "label": "Puzzle"}},
     "im:price": {"attributes": {"amount": "0.00", "currency": "PKR"}},
     "im:image": [{"label": "https://img/2.png"}], "im:releaseDate": {"label": "2023-05-01T00:00:00-07:00"}},
]}}

LOOKUP_FIXTURE = {"results": [
    {"wrapperType": "software", "trackId": 111, "trackName": "Ludo Battle", "bundleId": "com.x.ludo", "artistId": 900,
     "artistName": "Lahore Games", "sellerName": "Lahore Games Pvt", "primaryGenreId": 7004, "primaryGenreName": "Board",
     "genreIds": ["7004", "6014"], "genres": ["Games", "Board"], "price": 0.0, "currency": "USD",
     "averageUserRating": 4.5, "userRatingCount": 1200, "version": "2.0", "currentVersionReleaseDate": "2026-11-01T10:00:00Z",
     "releaseDate": "2024-01-02T08:00:00Z", "fileSizeBytes": "123456", "minimumOsVersion": "13.0",
     "languageCodesISO2A": ["EN", "UR"], "description": "Play ludo", "releaseNotes": "Bug fixes", "screenshotUrls": ["s1"]},
    {"wrapperType": "software", "trackId": 222, "trackName": "Block Puzzle", "bundleId": "com.y.puzzle", "artistId": 901,
     "artistName": "Puzzle Co", "primaryGenreId": 7012, "primaryGenreName": "Puzzle", "genreIds": ["7012", "6014"],
     "price": 0.0, "averageUserRating": 4.1, "userRatingCount": 50},
]}


class FakeCharts:
    from collectors.apple import AppleChartsProvider as _P
    info = _P.info

    def __init__(self):
        self.requests_made = 0

    def fetch_chart(self, country, chart, genre_id=None, limit=100):
        from collectors.apple import normalize_rss_entry
        self.requests_made += 1
        return [normalize_rss_entry(e) for e in RSS_FIXTURE["feed"]["entry"]]


class FakeLookup:
    from collectors.apple import AppleLookupProvider as _P
    info = _P.info

    def __init__(self):
        self.requests_made = 0

    def lookup(self, ids, country="us"):
        from collectors.apple import normalize_lookup_result
        self.requests_made += 1
        return [normalize_lookup_result(r) for r in LOOKUP_FIXTURE["results"] if str(r["trackId"]) in set(ids)]


@pytest.fixture()
def seeded(db):
    from app.ingest import collect_charts, enrich_apps
    collect_charts(db, countries=["pk"], genres=["6014", "7004", "7012"], charts=["free"], provider=FakeCharts())
    enrich_apps(db, provider=FakeLookup())
    return db
