from sqlalchemy import select

from app.models import Organization, User
from app.play_ingest import upsert
from app.security import create_token, hash_password

ROW = {"appId": "com.dash.game", "title": "Dash Game", "developer": "Dev", "developerId": "1", "genreId": "GAME_CASUAL",
       "score": 4.0, "ratings": 10, "installs": "1,000+", "minInstalls": 1000, "maxInstalls": 1500}


def _app(db):
    a = upsert(db, ROW, "pk", full=True)
    db.commit()
    return a


def test_dashboard_crud_and_validation(client, owner, db):
    a = _app(db)
    bad = client.post("/api/custom-dashboards", json={"name": "X", "widgets": [{"type": "nope"}]})
    assert bad.status_code == 422 and "unknown type" in bad.json()["detail"]
    assert client.post("/api/custom-dashboards", json={"name": "X", "widgets": [{"type": "app_installs"}]}).status_code == 422
    assert client.post("/api/custom-dashboards", json={"name": "X", "widgets": [
        {"type": "top_chart", "config": {"store": "google_play", "country": "PAK"}}]}).status_code == 422
    body = {"name": "Market watch", "widgets": [
        {"type": "summary_kpis", "width": 3},
        {"type": "app_installs", "title": "My game", "config": {"app_id": a.id}},
        {"type": "top_chart", "width": 2, "config": {"store": "google_play", "country": "pk", "category_id": "GAME",
                                                     "chart": "free", "limit": 10, "evil": "<script>"}}]}
    d = client.post("/api/custom-dashboards", json=body).json()
    assert len(d["widgets"]) == 3 and all(w["id"] for w in d["widgets"])
    assert "evil" not in d["widgets"][2]["config"]                     # unknown config keys are dropped
    assert client.get("/api/custom-dashboards").json()[0]["widget_count"] == 3
    body["widgets"] = body["widgets"][::-1]
    body["name"] = "Renamed"
    up = client.put(f"/api/custom-dashboards/{d['id']}", json=body).json()
    assert up["name"] == "Renamed" and up["widgets"][0]["type"] == "top_chart"
    dup = client.post(f"/api/custom-dashboards/{d['id']}/duplicate").json()
    assert dup["name"] == "Renamed (copy)" and dup["shared"] is False
    assert client.delete(f"/api/custom-dashboards/{dup['id']}").json()["ok"]
    assert len(client.get("/api/custom-dashboards").json()) == 1


def test_dashboard_sharing_and_org_isolation(client, owner, db):
    d = client.post("/api/custom-dashboards", json={"name": "Private", "shared": False, "widgets": []}).json()
    s = client.post("/api/custom-dashboards", json={"name": "Team", "shared": True, "widgets": []}).json()
    owner_cookie = client.cookies.get("eshvyn_session")
    # a member of the same org sees only the shared one and can't edit it
    client.post("/api/auth/team", json={"email": "m2@example.com", "role": "member", "temporary_password": "temporary-pass1"})
    member = db.scalar(select(User).where(User.email == "m2@example.com"))
    client.cookies.clear()
    client.cookies.set("eshvyn_session", create_token(member))
    names = [x["name"] for x in client.get("/api/custom-dashboards").json()]
    assert names == ["Team"]
    assert client.get(f"/api/custom-dashboards/{d['id']}").status_code == 404
    assert client.put(f"/api/custom-dashboards/{s['id']}", json={"name": "hack", "widgets": []}).status_code == 403
    # another org sees nothing
    org = Organization(name="Other")
    db.add(org)
    db.flush()
    other = User(org_id=org.id, email="o@example.com", password_hash=hash_password("other-pass-123"), role="owner")
    db.add(other)
    db.commit()
    client.cookies.clear()
    client.cookies.set("eshvyn_session", create_token(other))
    assert client.get("/api/custom-dashboards").json() == []
    assert client.get(f"/api/custom-dashboards/{s['id']}").status_code == 404
    client.cookies.clear()
    client.cookies.set("eshvyn_session", owner_cookie)
