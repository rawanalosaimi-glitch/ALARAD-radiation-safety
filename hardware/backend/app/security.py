"""
Phase 2.1 security hardening.

Two independent concerns live here:
1. Device HMAC signing/verification (unchanged from Phase 2) — but the
   secret is now encrypted at rest; callers must decrypt before using it.
2. Admin/RSO authentication via JWT + bcrypt password hashing, replacing
   the Phase 2 static X-Admin-Key.

PROTOTYPE LIMITATION, still documented rather than hidden: both
HMAC_SECRET_ENCRYPTION_KEY and JWT_SECRET_KEY are read from environment
variables with a fixed local-dev fallback (see config.py). Real deployment
requires a real secret store (e.g. a cloud KMS) issuing these per
environment — not implemented in this local, zero-budget phase.
"""
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone

import bcrypt
import jwt
from cryptography.fernet import Fernet

from . import config

_fernet = Fernet(config.HMAC_SECRET_ENCRYPTION_KEY.encode() if isinstance(config.HMAC_SECRET_ENCRYPTION_KEY, str) else config.HMAC_SECRET_ENCRYPTION_KEY)


# --- Device HMAC secrets ---

def generate_device_secret() -> str:
    return secrets.token_hex(32)


def encrypt_secret(plaintext_secret: str) -> str:
    return _fernet.encrypt(plaintext_secret.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext_secret: str) -> str:
    return _fernet.decrypt(ciphertext_secret.encode("utf-8")).decode("utf-8")


def compute_signature(secret: str, raw_body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, raw_body: bytes, provided_signature: str) -> bool:
    expected = compute_signature(secret, raw_body)
    return hmac.compare_digest(expected, provided_signature or "")


# --- Admin/RSO auth (replaces the Phase 2 static admin key) ---

def hash_password(plaintext: str) -> str:
    return bcrypt.hashpw(plaintext.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plaintext: str, password_hash: str) -> bool:
    return bcrypt.checkpw(plaintext.encode("utf-8"), password_hash.encode("utf-8"))


def issue_jwt(username: str, role: str, facility_scope: str = None) -> dict:
    """facility_scope is carried as a JWT claim (Phase 4 §4) so every
    request can be checked against it server-side without a DB round trip
    per request; it is still the AdminUser row, not the token, that is the
    source of truth — a token only ever reflects what the row said at
    login time, and expires within JWT_EXPIRY_SECONDS regardless."""
    now = int(time.time())
    payload = {"sub": username, "role": role, "facility_scope": facility_scope,
               "iat": now, "exp": now + config.JWT_EXPIRY_SECONDS}
    token = jwt.encode(payload, config.JWT_SECRET_KEY, algorithm="HS256")
    return {"access_token": token, "role": role, "expires_at": datetime.fromtimestamp(payload["exp"], tz=timezone.utc).isoformat()}


def decode_jwt(token: str) -> dict:
    """Raises jwt.PyJWTError on any invalid/expired/tampered token — callers
    must catch this and turn it into a 401, never let it propagate as a 500."""
    return jwt.decode(token, config.JWT_SECRET_KEY, algorithms=["HS256"])
