import datetime as dt

import pytest
from sqlalchemy import select, func

from app.discovery import discover, parse_target
from app.models import App, Organization, TrackedApp, OwnedDailyDownload, User, Estimate, ModelVersion
from app.security import create_token, hash_password
from app.play_ingest import upsert
from collectors.base import AccessDenied, ProviderError

ROW = {"appId": "com.example.game", "title": "Different Display Name", "developer": "Indie Studio",
       "developerId": "12345", "genreId": "GAME_ACTION", "score": 4.5, "ratings": 1000,
       "installs": "50,000+", "minInstalls": 50000}


class FakePlay:
    requests_made = 1
    def search(self, term, country, limit=20):
        return [ROW]
    def app(self, app_id, country):
        return ROW
    def developer(self, term, country):
        return [ROW]


@pytest.mark.parametrize('query,store,kind,identity', [
    ('https://play.google.com/store/apps/details?id=com.example.game&hl=en', 'google_play', 'app', 'com.example.game'),
    ('https://play.google.com/store/apps/developer?id=Indie+Studio', 'google_play', 'publisher', 'Indie Studio'),
    ('https://apps.apple.com/us/developer/example/id12345', 'ios', 'publisher', '12345'),
    ('https://apps.apple.com/us/app/example/id12345', 'ios', 'app', '12345'),
    ('com.example.game', 'google_play', 'app', 'com.example.game'),
])
def test_target_parser(query, store, kind, identity):
    assert parse_target(query, 'google_play') == (store, kind, identity)


def test_no_arbitrary_url_fetch():
    with pytest.raises(ValueError):
        parse_target('https://localhost/admin?id=123', 'google_play')


def test_search_preserves_provider_results_and_publisher(db, client, owner, monkeypatch):
    import app.discovery as d
    monkeypatch.setattr(d, 'GooglePlayProvider', FakePlay)
    r = client.post('/api/discover', json={'query': 'Indie Studio', 'kind': 'publisher'})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['data'][0]['name'] == 'Different Display Name'  # must not re-filter by query text
    assert body['publishers'][0]['name'] == 'Indie Studio'
    assert body['meta']['live'] is True
    assert body['data'][0]['play_installs']['value'] == 50000


def test_owned_tracking_import_validation_coverage_and_org_isolation(db, client, owner):
    a = upsert(db, ROW, 'pk', full=True)
    db.commit()
    assert client.post(f'/api/my-apps/{a.id}', json={'kind': 'own'}).status_code == 200
    end = dt.date.today() - dt.timedelta(days=1)
    csv = 'date,country,downloads\n' + '\n'.join(f'{end-dt.timedelta(days=i)},pk,10' for i in range(29))
    route = f'/api/my-apps/{a.id}/downloads/import'
    assert client.post(route, json={'csv': csv, 'preview': True}).json()['rows'] == 29
    assert db.scalar(select(func.count()).select_from(OwnedDailyDownload)) == 0
    assert client.post(route, json={'csv': csv, 'preview': False}).status_code == 200
    metric = client.get('/api/my-apps').json()['data'][0]['actual_downloads_30d'][0]
    assert metric['value'] is None and metric['observed_total'] == 290
    csv += f'\n{end-dt.timedelta(days=29)},pk,0'
    for _ in range(2):
        assert client.post(route, json={'csv': csv, 'preview': False}).status_code == 200
    metric = client.get('/api/my-apps').json()['data'][0]['actual_downloads_30d'][0]
    assert metric['value'] == 290 and metric['days_covered'] == 30
    assert db.scalar(select(func.count()).select_from(OwnedDailyDownload)) == 30
    assert client.post(route, json={'csv': csv + '\ninvalid,pk,20', 'preview': False}).status_code == 422
    assert db.scalar(select(func.count()).select_from(OwnedDailyDownload)) == 30
    org = Organization(name='Other'); db.add(org); db.flush()
    other = User(org_id=org.id, email='other@example.com', name='Other', role='member', password_hash=hash_password('long-test-password'))
    db.add(other); db.commit()
    client.cookies.clear()
    client.cookies.set('eshvyn_session', create_token(other))
    assert client.get('/api/my-apps').json()['data'] == []
    assert client.post(route, json={'csv': csv, 'preview': False}).status_code == 404


def test_latest_estimate_is_per_app_not_global_batch(db):
    from app.estimates import load
    a = App(store='ios', external_id='1', name='Older batch')
    b = App(store='ios', external_id='2', name='New batch')
    mv = ModelVersion(model='test', version='v1')
    db.add_all([a,b,mv]);db.flush()
    for app, age in [(a, 1), (b, 0)]:
        db.add(Estimate(app_id=app.id, metric='downloads_30d',country='us',granularity='30d',
                        period_start=dt.date.today()-dt.timedelta(days=age), value=10, lower=5,upper=20,
                        confidence=0.1,model_version_id=mv.id))
    db.commit()
    assert set(load(db,[a.id,b.id])) == {a.id,b.id}


def test_keyword_positions_preserve_order_and_history(client, owner, db, monkeypatch):
    import app.discovery as d
    import app.routers.aso as aso
    class KeywordPlay(FakePlay):
        def search(self, *args, **kwargs):
            return [ROW, {**ROW, 'appId': 'com.example.second', 'title': 'Second'}]
        def suggest(self, *args):
            return ['racing games']
    # App details must preserve the requested ID as the real provider does.
    class Provider(KeywordPlay):
        def app(self, app_id, country):
            return {**ROW, 'appId': app_id}
    monkeypatch.setattr(d, 'GooglePlayProvider', Provider)
    monkeypatch.setattr(aso, 'GooglePlayProvider', Provider)
    # Suggestions and traffic come from the store's autocomplete (app.aso_intel); keep the test offline.
    import app.aso_intel as ai
    monkeypatch.setattr(ai, 'suggestions', lambda term, store, country: ['racing games'])
    monkeypatch.setattr(ai, 'traffic', lambda term, store, country: {'score': 50, 'label': 'Medium', 'note': ''})
    for _ in range(2):
        response = client.post('/api/aso/research', json={'term': 'racing'})
        assert response.status_code == 200, response.text
        assert [r['position'] for r in response.json()['data']] == [1,2]
        assert response.json()['suggestions'] == ['racing games']
    rows = client.get('/api/aso/history?term=racing').json()['data']
    assert len(rows) == 2
    assert [r['position'] for r in rows] == [1,2]
