"""Verify Firebase Authentication ID tokens without a service account.

Firebase ID tokens are RS256 JWTs signed by Google's `securetoken` keys. We check the signature against Google's
published JWKs, the audience (project id), issuer, expiry and that the email is verified, as Firebase documents for
third-party verification: https://firebase.google.com/docs/auth/admin/verify-id-tokens#verify_id_tokens_using_a_third-party_jwt_library
"""
from __future__ import annotations

import re
import threading
import time
from typing import Any, Callable, Dict, Optional

import httpx
import jwt

JWKS_URL = "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
_lock = threading.Lock()
_cache: Dict[str, Any] = {"keys": {}, "expires": 0.0}
fetch_jwks: Optional[Callable[[], Dict[str, Any]]] = None  # tests replace this


class FirebaseTokenError(Exception):
    pass


def _download() -> Dict[str, Any]:
    r = httpx.get(JWKS_URL, timeout=10)
    r.raise_for_status()
    m = re.search(r"max-age=(\d+)", r.headers.get("cache-control", ""))
    return {"jwks": r.json(), "max_age": int(m.group(1)) if m else 3600}


def _keys(force: bool = False) -> Dict[str, Any]:
    with _lock:
        if force or time.time() >= _cache["expires"] or not _cache["keys"]:
            got = (fetch_jwks or _download)()
            _cache["keys"] = {k["kid"]: jwt.PyJWK(k).key for k in got["jwks"].get("keys", [])}
            _cache["expires"] = time.time() + max(60, min(got.get("max_age", 3600), 86400))
        return _cache["keys"]


def verify_id_token(token: str, project_id: str) -> Dict[str, Any]:
    """Return the token claims, or raise FirebaseTokenError."""
    try:
        kid = jwt.get_unverified_header(token).get("kid")
    except jwt.PyJWTError as exc:
        raise FirebaseTokenError("Malformed token") from exc
    try:
        keys = _keys()
        if kid not in keys:  # Google rotated keys since our last download
            keys = _keys(force=True)
    except Exception as exc:  # network failure etc.
        raise FirebaseTokenError("Could not load Firebase signing keys") from exc
    key = keys.get(kid)
    if key is None:
        raise FirebaseTokenError("Unknown signing key")
    try:
        claims = jwt.decode(token, key, algorithms=["RS256"], audience=project_id,
                            issuer=f"https://securetoken.google.com/{project_id}", leeway=30,
                            options={"require": ["exp", "iat", "sub", "aud", "iss"]})
    except jwt.PyJWTError as exc:
        raise FirebaseTokenError(f"Invalid token: {exc}") from exc
    if not claims.get("sub") or claims.get("auth_time", 0) > time.time() + 30:
        raise FirebaseTokenError("Invalid token subject or auth time")
    if not claims.get("email"):
        raise FirebaseTokenError("This sign-in has no email address")
    if not claims.get("email_verified"):
        raise FirebaseTokenError("Verify your email address first (check your inbox), then sign in again")
    return claims
