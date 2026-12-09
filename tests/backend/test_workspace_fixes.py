"""Regression tests for Workspace audit findings WS-01 (viewer mutations)."""
from sqlalchemy import select
from app.models import Organization, User
from app.play_ingest import upsert
from app.security import create_token

ROW = {'appId': 'com.fix.game', 'title': 'Fix Game', 'developer': 'QA', 'developerId': 'qa', 'genreId': 'GAME_ACTION',
       'score': 4, 'ratings': 10, 'installs': '1,000+', 'minInstalls': 1000}


def _as(client, user):
    client.cookies.clear()
    client.cookies.set('eshvyn_session', create_token(user))


def test_viewer_cannot_change_existing_watchlists_or_saved_searches(client, owner, db):
    app = upsert(db, ROW, 'pk', full=True); db.commit()
    wid = client.post('/api/watchlists', json={'name': 'Members list'}).json()['id']
    assert client.post(f'/api/watchlists/{wid}/apps/{app.id}').status_code == 200
    sid = client.post('/api/saved-searches', json={'name': 'S', 'route': '/apps', 'query': {}}).json()['id']
    viewer = User(org_id=owner['org_id'], email='viewer@example.com', password_hash='x', role='viewer')
    db.add(viewer); db.commit()
    _as(client, viewer)
    # reads still work for viewers in the same organization
    assert client.get('/api/watchlists').json()[0]['count'] == 1
    assert client.get(f'/api/watchlists/{wid}').status_code == 200
    assert len(client.get('/api/saved-searches').json()) == 1
    # every mutation is refused and nothing changes
    for method, url in [('delete', f'/api/watchlists/{wid}/apps/{app.id}'), ('post', f'/api/watchlists/{wid}/apps/{app.id}'),
                        ('delete', f'/api/watchlists/{wid}'), ('delete', f'/api/saved-searches/{sid}')]:
        assert getattr(client, method)(url).status_code == 403, url
    assert client.get('/api/watchlists').json()[0]['count'] == 1
    assert len(client.get('/api/saved-searches').json()) == 1


def test_member_can_mutate_and_other_org_member_still_isolated(client, owner, db):
    wid = client.post('/api/watchlists', json={'name': 'Org list'}).json()['id']
    member = User(org_id=owner['org_id'], email='member@example.com', password_hash='x', role='member')
    org2 = Organization(name='Other'); db.add_all([member, org2]); db.flush()
    stranger = User(org_id=org2.id, email='stranger@example.com', password_hash='x', role='admin')
    db.add(stranger); db.commit()
    _as(client, stranger)
    assert client.delete(f'/api/watchlists/{wid}').status_code == 404
    _as(client, member)
    assert client.post('/api/saved-searches', json={'name': 'M', 'route': '/apps', 'query': {}}).status_code == 200
    assert client.delete(f'/api/watchlists/{wid}').status_code == 200
