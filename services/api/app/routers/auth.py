from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import ApiKey, AuditLog, FeatureFlag, Organization, User, utcnow
from app.security import (COOKIE, create_token, current_user, decode_token, hash_password, new_api_key,
                          require_role, verify_password)

router = APIRouter(prefix="/api/auth", tags=["auth"])
log = logging.getLogger("eshvyn.auth")

# naive in-process login throttle (per email+ip); Redis-backed in docker deployments
_failures: dict = {}


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(default="", max_length=200)
    organization: str = Field(default="Eshvyn Games", max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str
    org_id: int
    org_name: str


def _out(u: User) -> UserOut:
    return UserOut(id=u.id, email=u.email, name=u.name, role=u.role, org_id=u.org_id, org_name=u.org.name)


def _set_cookie(resp: Response, token: str) -> None:
    s = get_settings()
    resp.set_cookie(COOKIE, token, httponly=True, samesite="lax", secure=s.cookie_secure,
                    max_age=s.access_token_minutes * 60, path="/")


@router.post("/register", response_model=UserOut)
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if not get_settings().password_login:
        raise HTTPException(403, "Password sign-in is turned off here; use Firebase sign-in")
    flag = db.get(FeatureFlag, "public_signup")
    user_count = db.scalar(select(func.count(User.id))) or 0
    if user_count and flag is not None and not flag.enabled:
        raise HTTPException(403, "Registration is invite-only")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    if user_count == 0:
        org = Organization(name=body.organization)
        db.add(org)
        db.flush()
        role = "owner"  # first account owns the internal Eshvyn Games workspace
    else:
        org = db.scalar(select(Organization).order_by(Organization.id))
        role = "member"
    user = User(org_id=org.id, email=body.email.lower(), name=body.name, password_hash=hash_password(body.password),
                role=role)
    db.add(user)
    db.flush()
    db.add(AuditLog(org_id=org.id, user_id=user.id, action="user.register", target=user.email))
    db.commit()
    db.refresh(user)
    _set_cookie(response, create_token(user))
    return _out(user)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if not get_settings().password_login:
        raise HTTPException(403, "Password sign-in is turned off here; use Firebase sign-in")
    key = (body.email.lower(), request.client.host if request.client else "?")
    if _failures.get(key, 0) >= 10:
        raise HTTPException(429, "Too many failed attempts; try again later")
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if not user or not user.is_active or not verify_password(body.password, user.password_hash):
        _failures[key] = _failures.get(key, 0) + 1
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    _failures.pop(key, None)
    user.last_login_at = utcnow()
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="user.login", target=user.email))
    db.commit()
    _set_cookie(response, create_token(user))
    return _out(user)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return _out(user)


class ResetRequestIn(BaseModel):
    email: EmailStr


@router.post("/password-reset/request")
def password_reset_request(body: ResetRequestIn, db: Session = Depends(get_db)):
    if not get_settings().password_login:
        raise HTTPException(403, "Password sign-in is turned off here; reset your password from the Firebase sign-in page")
    user = db.scalar(select(User).where(func.lower(User.email) == body.email.lower()))
    if user:
        token = create_token(user, purpose="reset", minutes=30)
        # No SMTP configured yet: the link is written to the server log for the operator (internal deployment).
        log.warning("Password reset link for %s: http://localhost:5173/reset-password?token=%s", user.email, token)
        db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="user.password_reset_requested"))
        db.commit()
    return {"ok": True, "message": "If the account exists, a reset link has been issued."}


class ResetConfirmIn(BaseModel):
    token: str
    password: str = Field(min_length=10, max_length=200)


@router.post("/password-reset/confirm")
def password_reset_confirm(body: ResetConfirmIn, db: Session = Depends(get_db)):
    if not get_settings().password_login:
        raise HTTPException(403, "Password sign-in is turned off here; reset your password from the Firebase sign-in page")
    user = decode_token(body.token, db, purpose="reset")
    if not user:
        raise HTTPException(400, "Invalid or expired token")
    user.password_hash = hash_password(body.password)
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="user.password_reset"))
    db.commit()
    return {"ok": True}


# ---------------- team & API keys
class InviteIn(BaseModel):
    email: EmailStr
    name: str = ""
    role: str = Field(default="member", pattern="^(viewer|member|analyst|admin)$")
    temporary_password: str = Field(min_length=10)


@router.post("/team", response_model=UserOut)
def invite(body: InviteIn, admin: User = Depends(require_role("admin")), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    u = User(org_id=admin.org_id, email=body.email.lower(), name=body.name, role=body.role,
             password_hash=hash_password(body.temporary_password))
    db.add(u)
    db.add(AuditLog(org_id=admin.org_id, user_id=admin.id, action="team.invite", target=body.email))
    db.commit()
    db.refresh(u)
    return _out(u)


@router.get("/team", response_model=List[UserOut])
def team(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [_out(u) for u in db.scalars(select(User).where(User.org_id == user.org_id).order_by(User.id))]


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.get("/api-keys")
def list_keys(user: User = Depends(current_user), db: Session = Depends(get_db)):
    keys = db.scalars(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.id.desc()))
    return [{"id": k.id, "name": k.name, "prefix": k.prefix, "created_at": k.created_at,
             "last_used_at": k.last_used_at, "revoked": k.revoked_at is not None} for k in keys]


@router.post("/api-keys")
def create_key(body: KeyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    raw, prefix, h = new_api_key()
    db.add(ApiKey(user_id=user.id, name=body.name, prefix=prefix, key_hash=h))
    db.add(AuditLog(org_id=user.org_id, user_id=user.id, action="api_key.create", target=prefix))
    db.commit()
    return {"key": raw, "prefix": prefix, "note": "Shown once. Store it securely."}


@router.delete("/api-keys/{key_id}")
def revoke_key(key_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    k = db.get(ApiKey, key_id)
    if not k or k.user_id != user.id:
        raise HTTPException(404, "Not found")
    k.revoked_at = utcnow()
    db.commit()
    return {"ok": True}
