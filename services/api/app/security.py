from __future__ import annotations

import datetime as dt
import hashlib
import secrets
from typing import Optional, Tuple

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import ApiKey, User, utcnow

_ph = PasswordHasher()
COOKIE = "eshvyn_session"
ROLE_RANK = {"viewer": 0, "member": 1, "analyst": 2, "admin": 3, "owner": 4}


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _pw_fingerprint(user: User) -> str:
    return hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def create_token(user: User, purpose: str = "session", minutes: Optional[int] = None) -> str:
    s = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    payload = {"sub": str(user.id), "org": user.org_id, "purpose": purpose, "pwf": _pw_fingerprint(user),
               "iat": now, "exp": now + dt.timedelta(minutes=minutes or s.access_token_minutes)}
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def decode_token(token: str, db: Session, purpose: str = "session") -> Optional[User]:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if data.get("purpose") != purpose:
        return None
    user = db.get(User, int(data["sub"]))
    # password change invalidates all outstanding tokens
    if not user or not user.is_active or data.get("pwf") != _pw_fingerprint(user):
        return None
    return user


def new_api_key() -> Tuple[str, str, str]:
    raw = "esk_" + secrets.token_urlsafe(32)
    return raw, raw[:12], hashlib.sha256(raw.encode()).hexdigest()


def _user_from_api_key(raw: str, db: Session) -> Optional[User]:
    key = db.scalar(select(ApiKey).where(ApiKey.prefix == raw[:12], ApiKey.revoked_at.is_(None)))
    if key and secrets.compare_digest(key.key_hash, hashlib.sha256(raw.encode()).hexdigest()):
        key.last_used_at = utcnow()
        db.commit()
        return db.get(User, key.user_id)
    return None


NOT_APPROVED = "not_approved"


def _user_from_firebase(token: str, db: Session) -> Optional[User]:
    """Firebase ID token -> Eshvyn user.

    Owner emails (ESHVYN_OWNER_EMAILS) get the primary workspace with role="owner".
    Any other verified Firebase user gets their own personal workspace (org) with role="member".
    """
    from sqlalchemy import func
    from app.firebase_auth import FirebaseTokenError, verify_id_token
    from app.models import AuditLog, Organization
    s = get_settings()
    try:
        claims = verify_id_token(token, s.firebase_project_id)
    except FirebaseTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc))
    email = claims["email"].lower()
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    is_owner_email = email in {e.lower() for e in s.owner_emails}
    if user is None:
        display_name = claims.get("name") or email.split("@")[0]
        if is_owner_email:
            org = db.scalar(select(Organization).order_by(Organization.id))
            if org is None:
                org = Organization(name="Eshvyn Games")
                db.add(org)
                db.flush()
            role = "owner"
        else:
            org = Organization(name=f"{display_name}'s workspace")
            db.add(org)
            db.flush()
            role = "member"
        user = User(org_id=org.id, email=email, name=display_name, password_hash="!firebase", role=role)
        db.add(user)
        db.flush()
        db.add(AuditLog(org_id=org.id, user_id=user.id, action="user.register", target=email,
                        meta={"via": "firebase", "bootstrap_owner": is_owner_email}))
        db.commit()
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, {"code": NOT_APPROVED, "email": email,
                            "message": f"{email} has been disabled. Contact an administrator."})
    now = utcnow()
    if not user.last_login_at or (now - user.last_login_at).total_seconds() > 3600:
        user.last_login_at = now
        db.commit()
    return user


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    user = decode_token(token, db) if token else None
    if not user:
        auth = request.headers.get("authorization", "")
        if auth.lower().startswith("bearer esk_"):
            user = _user_from_api_key(auth.split(" ", 1)[1].strip(), db)
        elif auth.lower().startswith("bearer ") and get_settings().firebase_project_id:
            user = _user_from_firebase(auth.split(" ", 1)[1].strip(), db)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    return user


def require_role(min_role: str):
    def dep(user: User = Depends(current_user)) -> User:
        if ROLE_RANK.get(user.role, 0) < ROLE_RANK[min_role]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"Requires {min_role} role")
        return user
    return dep
