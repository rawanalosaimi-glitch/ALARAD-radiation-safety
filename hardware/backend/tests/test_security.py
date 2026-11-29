import json
from helpers import bind_device, make_reading, post_reading


def test_wrong_hmac_signature_rejected(client, admin_token):
    bind_device(client, admin_token, "ALARAD-DSM-1001")
    payload = make_reading("ALARAD-DSM-1001", "ST-01", "HOSP-A", "HOSP-A-DAY", 1)
    resp = post_reading(client, "HOSP-A", "completely-wrong-secret", payload)
    assert resp.status_code == 401


def test_unknown_device_rejected(client):
    payload = make_reading("ALARAD-DSM-9999", "ST-01", "HOSP-A", "HOSP-A-DAY", 1)
    resp = post_reading(client, "HOSP-A", "any-secret", payload)
    assert resp.status_code == 401


def test_device_class_mismatch_rejected(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-1002", device_class="simulated")
    payload = make_reading("ALARAD-DSM-1002", "ST-01", "HOSP-A", "HOSP-A-DAY", 1, data_source="real")
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 400
    assert "does not match" in resp.json()["detail"]


def test_facility_id_path_body_mismatch_rejected(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-1003")
    payload = make_reading("ALARAD-DSM-1003", "ST-01", "HOSP-B", "HOSP-A-DAY", 1)  # body says HOSP-B
    resp = post_reading(client, "HOSP-A", secret, payload)  # path says HOSP-A
    assert resp.status_code == 400


# --- Phase 2.1 new security tests ---

def test_bind_without_token_rejected(client):
    resp = client.post("/v1/devices/ALARAD-DSM-1004/bind",
                        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift_id": "HOSP-A-DAY"})
    assert resp.status_code == 401


def test_bind_with_garbage_token_rejected(client):
    resp = client.post("/v1/devices/ALARAD-DSM-1004/bind",
                        headers={"Authorization": "Bearer not-a-real-token"},
                        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift_id": "HOSP-A-DAY"})
    assert resp.status_code == 401


def test_bind_with_rso_token_rejected_not_admin(client, rso_token):
    """RSO can create alerts but may NOT provision devices."""
    resp = client.post("/v1/devices/ALARAD-DSM-1005/bind",
                        headers={"Authorization": f"Bearer {rso_token}"},
                        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift_id": "HOSP-A-DAY"})
    assert resp.status_code == 403


def test_wrong_password_rejected(client):
    resp = client.post("/v1/auth/login", json={"username": "test-admin", "password": "wrong"})
    assert resp.status_code == 401


def test_device_secret_is_encrypted_at_rest(client, admin_token):
    """Phase 2.1 §1: the plaintext secret must never appear in the database
    column, only its Fernet ciphertext."""
    from app.db import SessionLocal
    from app.models import Device

    plaintext_secret = bind_device(client, admin_token, "ALARAD-DSM-1006")
    db = SessionLocal()
    row = db.get(Device, "ALARAD-DSM-1006")
    stored = row.hmac_secret_encrypted
    db.close()

    assert stored != plaintext_secret
    assert plaintext_secret not in stored


def test_alert_creation_requires_admin_or_rso_not_any_authenticated_device(client, admin_token):
    """A device's own HMAC signature must not be accepted in place of an
    admin/RSO JWT for alert creation (Phase 2.1 §6)."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-1007")
    import hmac, hashlib
    body = b'{"level": "info", "vibration_pattern": "short", "message_short": "x"}'
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    resp = client.post("/v1/devices/ALARAD-DSM-1007/alerts", content=body,
                        headers={"Content-Type": "application/json", "X-Device-Signature": sig})
    assert resp.status_code == 401  # no Authorization header — device signature is simply not checked here


def test_impersonation_of_employee_id_rejected(client, admin_token):
    """Phase 2.1 §8: a device bound to ST-01 cannot submit readings claiming
    to be a different employee, even with a perfectly valid signature."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-1008", employee_id="ST-01")
    payload = make_reading("ALARAD-DSM-1008", "ST-99-IMPOSTOR", "HOSP-A", "HOSP-A-DAY", 1)
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 400
    assert "does not match" in resp.json()["detail"]


def test_impersonation_of_shift_rejected(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-1009", shift_id="HOSP-A-DAY")
    payload = make_reading("ALARAD-DSM-1009", "ST-01", "HOSP-A", "HOSP-A-NIGHT", 1)  # registered as Day
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 400
