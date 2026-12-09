"""Encryption at rest for user-supplied third-party keys (Fernet: AES-128-CBC + HMAC-SHA256).

The Fernet key is derived from ESHVYN_SECRET_KEY. Changing that key makes stored keys unreadable; users then
re-enter them (decrypt returns None instead of failing)."""
import base64
import hashlib
import json
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


def _box() -> Fernet:
    raw = hashlib.sha256(b"eshvyn:ad-library-keys:" + get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


def seal(data: dict) -> str:
    return _box().encrypt(json.dumps(data).encode()).decode()


def unseal(token: str) -> Optional[dict]:
    try:
        return json.loads(_box().decrypt(token.encode()))
    except (InvalidToken, ValueError):
        return None


def hint(value: str) -> str:
    v = value.strip()
    return "…" + v[-4:] if len(v) >= 8 else "…"
