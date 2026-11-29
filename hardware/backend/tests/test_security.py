import json
from helpers import bind_device, make_reading, post_reading


def test_wrong_hmac_signature_rejected(client):
    bind_device(client, "test-admin-key", "ALARAD-DSM-1001")
    payload = make_reading("ALARAD-DSM-1001", "ST-01", "HOSP-A", "Day", 1)
    resp = post_reading(client, "HOSP-A", "completely-wrong-secret", payload)
    assert resp.status_code == 401


def test_unknown_device_rejected(client):
    payload = make_reading("ALARAD-DSM-9999", "ST-01", "HOSP-A", "Day", 1)
    resp = post_reading(client, "HOSP-A", "any-secret", payload)
    assert resp.status_code == 401


def test_device_class_mismatch_rejected(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-1002", device_class="simulated")
    payload = make_reading("ALARAD-DSM-1002", "ST-01", "HOSP-A", "Day", 1, data_source="real")
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 400
    assert "does not match" in resp.json()["detail"]


def test_facility_id_path_body_mismatch_rejected(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-1003")
    payload = make_reading("ALARAD-DSM-1003", "ST-01", "HOSP-B", "Day", 1)  # body says HOSP-B
    resp = post_reading(client, "HOSP-A", secret, payload)  # path says HOSP-A
    assert resp.status_code == 400


def test_admin_key_required_for_bind(client):
    resp = client.post("/v1/devices/ALARAD-DSM-1004/bind",
                        headers={"X-Admin-Key": "wrong-key"},
                        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift": "Day"})
    assert resp.status_code == 401
