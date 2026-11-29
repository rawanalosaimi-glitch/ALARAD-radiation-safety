"""
End-to-end integration tests against the real FastAPI app + a real local
PostgreSQL test database (alarad_hardware_test) — no mocks of the DB layer.
"""
import time
from helpers import bind_device, make_reading, post_reading, now_iso


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_swagger_ui_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_bind_requires_admin_key(client):
    resp = client.post("/v1/devices/ALARAD-DSM-0001/bind",
                        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift": "Day"})
    assert resp.status_code == 401


def test_bind_then_heartbeat(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-0002")
    import hmac, hashlib, json
    body = json.dumps({"timestamp_utc": now_iso(), "battery_pct": 80, "connectivity_state": "online"}).encode()
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    resp = client.post("/v1/devices/ALARAD-DSM-0002/heartbeat", content=body,
                        headers={"Content-Type": "application/json", "X-Device-Signature": sig})
    assert resp.status_code == 204


def test_full_ingest_and_retrieve_cycle(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-0003", device_class="simulated")
    for seq in range(1, 4):
        payload = make_reading("ALARAD-DSM-0003", "ST-01", "HOSP-A", "Day", seq)
        resp = post_reading(client, "HOSP-A", secret, payload)
        assert resp.status_code == 202, resp.text
        assert resp.json()["status"] == "accepted"

    # default query is dataSource=real — must be empty, strict separation
    real_view = client.get("/v1/facilities/HOSP-A/readings", params={"deviceId": "ALARAD-DSM-0003"})
    assert real_view.json()["items"] == []

    sim_view = client.get("/v1/facilities/HOSP-A/readings",
                           params={"deviceId": "ALARAD-DSM-0003", "dataSource": "simulated"})
    items = sim_view.json()["items"]
    assert len(items) == 3
    assert all(i["data_source"] == "simulated" for i in items)
    assert all(i["counted_toward_official_dose"] is False for i in items)  # simulated never counts


def test_real_device_official_dose_accumulates(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-0004", device_class="real")
    for seq in range(1, 4):
        payload = make_reading("ALARAD-DSM-0004", "ST-02", "HOSP-A", "Day", seq,
                                data_source="real", dose_rate=200.0)
        resp = post_reading(client, "HOSP-A", secret, payload)
        assert resp.json()["counted_toward_official_dose"] is True
        time.sleep(0.2)

    view = client.get("/v1/facilities/HOSP-A/readings",
                       params={"deviceId": "ALARAD-DSM-0004", "dataSource": "real"})
    items = view.json()["items"]
    assert len(items) == 3
    assert all(i["counted_toward_official_dose"] for i in items)


def test_alert_create_poll_ack_cycle(client):
    secret = bind_device(client, "test-admin-key", "ALARAD-DSM-0005")
    import hmac, hashlib, json
    body = json.dumps({"level": "critical", "vibration_pattern": "triple_long", "message_short": "test"}).encode()
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    created = client.post("/v1/devices/ALARAD-DSM-0005/alerts", content=body,
                           headers={"Content-Type": "application/json", "X-Device-Signature": sig})
    assert created.status_code == 201
    alert_id = created.json()["alert_id"]

    poll_body = b""
    poll_sig = hmac.new(secret.encode(), poll_body, hashlib.sha256).hexdigest()
    pending = client.request("GET", "/v1/devices/ALARAD-DSM-0005/alerts", content=poll_body,
                              headers={"X-Device-Signature": poll_sig})
    assert len(pending.json()) == 1

    ack_body = json.dumps({"ack_timestamp_utc": now_iso()}).encode()
    ack_sig = hmac.new(secret.encode(), ack_body, hashlib.sha256).hexdigest()
    ack = client.post(f"/v1/devices/ALARAD-DSM-0005/alerts/{alert_id}/ack", content=ack_body,
                       headers={"Content-Type": "application/json", "X-Device-Signature": ack_sig})
    assert ack.status_code == 204

    pending2 = client.request("GET", "/v1/devices/ALARAD-DSM-0005/alerts", content=poll_body,
                               headers={"X-Device-Signature": poll_sig})
    assert pending2.json() == []
