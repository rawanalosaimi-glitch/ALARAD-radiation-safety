"""
HMAC device authentication.

PROTOTYPE LIMITATION, documented deliberately rather than hidden: device
secrets are stored in plain text in the local Postgres database. There is no
KMS/vault available in this zero-budget local phase. This is acceptable for
an isolated local prototype with zero real employee data, but MUST be
hardened (encryption at rest, a real secrets manager, secret rotation)
before any production or real-patient-data use. Flagged in the Phase 2
completion report as a decision to revisit, not something decided silently.
"""
import hmac
import hashlib
import secrets


def generate_device_secret() -> str:
    return secrets.token_hex(32)


def compute_signature(secret: str, raw_body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def verify_signature(secret: str, raw_body: bytes, provided_signature: str) -> bool:
    expected = compute_signature(secret, raw_body)
    return hmac.compare_digest(expected, provided_signature or "")
