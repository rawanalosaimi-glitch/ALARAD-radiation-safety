"""
End-to-end integration tests against the real FastAPI app + a real local
PostgreSQL test database (alarad_hardware_test) — no mocks of the DB layer.
"""
import time
from helpers import bind_device, make_reading, post_reading, now_iso, device_request


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_swagger_ui_available(client):
    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_bind_requires_a_valid_admin_token(client):
    resp = client.post("/v1/devices/ALARAD-DSM-0001/bind",
                        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift": "Day"})
    assert resp.status_code == 401


def test_bind_then_heartbeat(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-0002")
    resp = device_request(client, "POST", "/v1/devices/ALARAD-DSM-0002/heartbeat", secret,
                           {"timestamp_utc": now_iso(), "battery_pct": 80, "connectivity_state": "online"})
    assert resp.status_code == 204


def test_full_ingest_and_retrieve_cycle(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-0003", device_class="simulated")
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


def test_real_device_official_dose_accumulates(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-0004", employee_id="ST-02", device_class="real")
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


def test_alert_create_poll_ack_and_employee_ack_are_distinct(client, admin_token, rso_token):
    """Phase 2.1 §6: alert creation is RBAC (RSO here), not device-signed.
    Phase 3 §11: device delivery-ack and employee acknowledgement are two
    separate, independently-timestamped events — proven here by doing the
    employee-ack FIRST (as if the employee glanced at the watch screen
    immediately) while the alert is still outstanding on the poll queue,
    then the device's own delivery-ack afterward."""
    from app.db import SessionLocal
    from app.models import Alert

    secret = bind_device(client, admin_token, "ALARAD-DSM-0005")

    created = client.post("/v1/devices/ALARAD-DSM-0005/alerts",
                           headers={"Authorization": f"Bearer {rso_token}"},
                           json={"level": "critical", "vibration_pattern": "triple_long", "message_short": "test"})
    assert created.status_code == 201
    alert_id = created.json()["alert_id"]

    pending = device_request(client, "GET", "/v1/devices/ALARAD-DSM-0005/alerts", secret, {})
    assert len(pending.json()) == 1

    emp_ack = device_request(client, "POST", f"/v1/devices/ALARAD-DSM-0005/alerts/{alert_id}/employee-ack", secret,
                              {"ack_timestamp_utc": now_iso()})
    assert emp_ack.status_code == 204

    # employee-ack alone does not remove it from the device's pending queue —
    # that queue tracks DELIVERY, a distinct concern
    still_pending = device_request(client, "GET", "/v1/devices/ALARAD-DSM-0005/alerts", secret, {})
    assert len(still_pending.json()) == 1

    ack = device_request(client, "POST", f"/v1/devices/ALARAD-DSM-0005/alerts/{alert_id}/ack", secret,
                          {"ack_timestamp_utc": now_iso()})
    assert ack.status_code == 204

    emptied = device_request(client, "GET", "/v1/devices/ALARAD-DSM-0005/alerts", secret, {})
    assert emptied.json() == []

    db = SessionLocal()
    row = db.get(Alert, alert_id)
    assert row.acked_at is not None
    assert row.employee_acked_at is not None
    assert row.employee_acked_at < row.acked_at  # proves they were set independently, in the order we actually called them
    db.close()


def test_alert_creation_requires_admin_or_rso_role(client, admin_token):
    bind_device(client, admin_token, "ALARAD-DSM-0006")
    resp = client.post("/v1/devices/ALARAD-DSM-0006/alerts",
                        json={"level": "info", "vibration_pattern": "short", "message_short": "x"})
    assert resp.status_code == 401  # no Authorization header at all
