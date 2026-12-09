"""Acceptance checks added while auditing WORKSPACE_TEST_GUIDE.md.
Uses conftest's temporary database; never touches the running workspace.
"""
import datetime as dt
import pytest
from sqlalchemy import select
from app.models import User
from app.security import create_token
from app.play_ingest import upsert

ROW = {'appId': 'com.audit.game', 'title': 'Audit Game', 'developer': 'QA', 'developerId': 'qa', 'genreId': 'GAME_ACTION', 'score': 4, 'ratings': 10, 'installs': '1,000+', 'minInstalls': 1000}

@pytest.mark.parametrize('route,body', [
    ('/api/watchlists', {'name': 'Viewer must not create'}),
    ('/api/saved-searches', {'name': 'Viewer must not create', 'route': '/apps', 'query': {'is_game': 'true'}}),
])
def test_guide_viewer_cannot_create_workspace_records(client, owner, db, route, body):
    user = db.scalar(select(User))
    user.role = 'viewer'
    db.commit()
    client.cookies.clear()
    client.cookies.set('eshvyn_session', create_token(user))
    response = client.post(route, json=body)
    assert response.status_code == 403, response.text

@pytest.mark.parametrize('bad_csv', [
    'date,country,downloads\n2099-01-01,ww,1',
    'date,country,downloads\n2026-01-01,ww,-1',
    'date,country,downloads\n2026-01-01,ww,1.5',
    'wrong,country,downloads\n2026-01-01,ww,1',
    'date,country,downloads\n2026-01-01,ww,1\n2026-01-01,ww,2',
    'date,country,downloads\n2026-01-01,world,1',
    'date,country,downloads,revenue,currency\n2026-01-01,ww,1,-1,USD',
    'date,country,downloads,revenue,currency\n2026-01-01,ww,1,1.12345,USD',
    'date,country,downloads,revenue,currency\n2026-01-01,ww,1,1,US',
])
def test_guide_import_rejects_invalid_rows(client, owner, db, bad_csv):
    app = upsert(db, ROW, 'pk', full=True)
    db.commit()
    client.post(f'/api/my-apps/{app.id}', json={'kind': 'own'})
    response = client.post(f'/api/my-apps/{app.id}/downloads/import', json={'csv': bad_csv, 'preview': False})
    assert response.status_code == 422, response.text
    assert client.get('/api/my-apps').json()['data'][0]['actual_downloads_30d'] == []


def test_guide_three_day_import_preview_idempotency_and_activity(client, owner, db):
    app = upsert(db, ROW, 'pk', full=True)
    db.commit()
    client.post(f'/api/my-apps/{app.id}', json={'kind': 'own'})
    assert client.get('/api/overview').json()['activity'][0]['action'] == 'app.track'
    end = dt.date.today() - dt.timedelta(days=1)
    csv = 'date,country,downloads\n' + '\n'.join(f'{end-dt.timedelta(days=i)},ww,{10*(i+1)}' for i in range(3))
    route = f'/api/my-apps/{app.id}/downloads/import'
    preview = client.post(route, json={'csv': csv, 'preview': True})
    assert preview.status_code == 200 and preview.json()['rows'] == 3
    assert client.get('/api/my-apps').json()['data'][0]['actual_downloads_30d'] == []
    for _ in range(2):
        assert client.post(route, json={'csv': csv, 'preview': False}).status_code == 200
        actual = client.get('/api/my-apps').json()['data'][0]['actual_downloads_30d'][0]
        assert actual['value'] is None and actual['observed_total'] == 60 and actual['days_covered'] == 3
    client.delete(f'/api/my-apps/{app.id}')
    assert client.get('/api/my-apps').json()['data'] == []
    assert client.get(f'/api/apps/{app.id}').status_code == 200


def test_guide_saved_search_roundtrip(client, owner):
    body = {'name': 'PK games audit', 'route': '/apps', 'query': {'is_game': 'true', 'ranked_in': 'pk'}}
    response = client.post('/api/saved-searches', json=body)
    assert response.status_code == 200
    sid = response.json()['id']
    saved = client.get('/api/saved-searches').json()[0]
    assert saved['query'] == body['query']
    assert client.delete(f'/api/saved-searches/{sid}').status_code == 200
    assert client.get('/api/saved-searches').json() == []


def test_guide_watchlist_duplicate_delete_and_org_privacy(client, owner, db):
    from app.models import Organization, AuditLog
    app = upsert(db, ROW, 'pk', full=True)
    db.commit()
    wid = client.post('/api/watchlists', json={'name': 'QA list'}).json()['id']
    sid = client.post('/api/saved-searches', json={'name': 'QA search', 'route': '/apps', 'query': {}}).json()['id']
    for _ in range(2):
        assert client.post(f'/api/watchlists/{wid}/apps/{app.id}').status_code == 200
    assert client.get('/api/watchlists').json()[0]['count'] == 1
    owner_cookie = client.cookies.get('eshvyn_session')
    other_org = Organization(name='QA other org'); db.add(other_org); db.flush()
    other = User(org_id=other_org.id, email='qa-other@example.com', password_hash='unused', role='member')
    db.add(other); db.add(AuditLog(org_id=owner['org_id'], action='qa.private', target='private')); db.commit()
    client.cookies.clear(); client.cookies.set('eshvyn_session', create_token(other))
    assert client.get('/api/watchlists').json() == []
    assert client.get(f'/api/watchlists/{wid}').status_code == 404
    assert client.get('/api/saved-searches').json() == []
    assert client.delete(f'/api/saved-searches/{sid}').status_code == 404
    assert client.get('/api/overview').json()['activity'] == []
    client.cookies.clear(); client.cookies.set('eshvyn_session', owner_cookie)
    assert client.delete(f'/api/watchlists/{wid}/apps/{app.id}').status_code == 200
    assert client.get('/api/watchlists').json()[0]['count'] == 0
    assert client.delete(f'/api/watchlists/{wid}').status_code == 200
    assert client.get('/api/watchlists').json() == []


def test_guide_today_and_too_many_import_rows(client, owner, db):
    app = upsert(db, ROW, 'pk', full=True); db.commit()
    client.post(f'/api/my-apps/{app.id}', json={'kind': 'own'})
    route = f'/api/my-apps/{app.id}/downloads/import'
    today = dt.date.today()
    for csv in [f'date,country,downloads\n{today},ww,1',
                'date,country,downloads\n' + '\n'.join(f'{today-dt.timedelta(days=i+1)},ww,1' for i in range(10001))]:
        assert client.post(route, json={'csv': csv, 'preview': False}).status_code == 422
    assert client.get('/api/my-apps').json()['data'][0]['actual_downloads_30d'] == []


def test_guide_dashboard_widget_limit(client, owner):
    response = client.post('/api/custom-dashboards', json={'name': 'Too many', 'widgets': [{'type': 'summary_kpis'} for _ in range(25)]})
    assert response.status_code == 422
