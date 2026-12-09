import json
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import firebase_auth
from app.config import get_settings

PROJECT = "eshvyn-test"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(key, kid):
    d = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key()))
    d.update(kid=kid, alg="RS256", use="sig")
    return d


def token(email="owner@example.com", verified=True, key=KEY, kid="k1", aud=PROJECT, exp=3600, **extra):
    now = int(time.time())
    claims = {"iss": f"https://securetoken.google.com/{aud}", "aud": aud, "sub": "uid-1", "iat": now, "exp": now + exp,
              "auth_time": now, "email": email, "email_verified": verified, **extra}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


@pytest.fixture()
def firebase(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "firebase_project_id", PROJECT)
    monkeypatch.setattr(s, "owner_emails", [])
    monkeypatch.setattr(firebase_auth, "fetch_jwks", lambda: {"jwks": {"keys": [_jwk(KEY, "k1")]}, "max_age": 3600})
    firebase_auth._cache.update(keys={}, expires=0.0)
    yield s
    firebase_auth._cache.update(keys={}, expires=0.0)


def me(client, tok):
    client.cookies.clear()
    return client.get("/api/auth/me", headers={"Authorization": f"Bearer {tok}"})


def test_verified_user_gets_isolated_member_workspace(client, owner, firebase):
    assert me(client, token()).json()["email"] == "owner@example.com"
    r1 = me(client, token("alice@example.com"))
    r2 = me(client, token("bob@example.com"))
    assert r1.status_code == 200 and r1.json()["role"] == "member"
    assert r2.status_code == 200 and r2.json()["role"] == "member"
    assert r1.json()["org_id"] != r2.json()["org_id"]
    assert r1.json()["org_id"] != owner["org_id"]
    # regular members cannot access admin endpoints
    assert client.get("/api/admin/users", headers={"Authorization": f"Bearer {token('alice@example.com')}"}).status_code == 403


def test_bad_tokens_rejected(client, owner, firebase):
    assert me(client, token(verified=False)).status_code == 401           # unverified email/password account
    assert me(client, token(key=OTHER)).status_code == 401                # forged signature
    assert me(client, token(aud="someone-else")).status_code == 401       # another Firebase project
    assert me(client, token(exp=-120)).status_code == 401                 # expired
    assert me(client, token(kid="nope")).status_code == 401               # unknown key
    assert me(client, "garbage").status_code == 401


def test_owner_bootstrap_and_admin_approval(client, db, firebase, monkeypatch):
    monkeypatch.setattr(firebase, "owner_emails", ["Boss@Example.com"])
    r = me(client, token("boss@example.com"))
    assert r.status_code == 200 and r.json()["role"] == "owner"
    h = {"Authorization": f"Bearer {token('boss@example.com')}"}
    assert client.post("/api/admin/users", json={"email": "Analyst@Example.com", "role": "analyst"}, headers=h).status_code == 201
    assert client.post("/api/admin/users", json={"email": "analyst@example.com"}, headers=h).status_code == 409
    assert me(client, token("analyst@example.com")).json()["role"] == "analyst"
    # an approved user's account can be disabled by an admin
    uid = [u for u in client.get("/api/admin/users", headers=h).json() if u["email"] == "analyst@example.com"][0]["id"]
    client.patch(f"/api/admin/users/{uid}", json={"is_active": False}, headers=h)
    assert me(client, token("analyst@example.com")).status_code == 403


def test_password_login_can_be_turned_off(client, owner, monkeypatch):
    monkeypatch.setattr(get_settings(), "password_login", False)
    assert client.post("/api/auth/login", json={"email": "owner@example.com", "password": "correct-horse-1"}).status_code == 403
    assert client.post("/api/auth/register", json={"email": "x@example.com", "password": "correct-horse-1", "name": "X"}).status_code == 403
