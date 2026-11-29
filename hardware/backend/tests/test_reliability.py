"""
Phase 2.1 §3/§4/§5/§6 — heartbeat monitoring, device status states, audit
logging. The background sweep's single-pass logic (run_sweep_once) is
tested directly rather than by sleeping for real wall-clock time.
"""
from datetime import datetime, timedelta, timezone
from helpers import bind_device, make_reading, post_reading, device_request, now_iso


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_device_status_is_online_right_after_a_reading(client, admin_token):
    secret = bind_device(client, admin_token, "ALARAD-DSM-3001")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-3001", "ST-01", "HOSP-A", "HOSP-A-DAY", 1))
    resp = client.get("/v1/facilities/HOSP-A/devices/status", headers=_auth(admin_token))
    row = next(d for d in resp.json() if d["device_id"] == "ALARAD-DSM-3001")
    assert row["connectivity_status"] == "online"
    assert row["last_reading_at"] is not None


def test_device_status_requires_admin_or_rso_role(client):
    resp = client.get("/v1/facilities/HOSP-A/devices/status")
    assert resp.status_code == 401


def test_device_status_reports_sensor_fault_even_while_online(client, admin_token):
    """A device can be perfectly connected (just sent a reading) and still
    have a faulted sensor — Phase 2.1 §4/§5 requires both be visible, and a
    fault must never be hidden behind a healthy connectivity status."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-3002")
    post_reading(client, "HOSP-A", secret,
                 make_reading("ALARAD-DSM-3002", "ST-01", "HOSP-A", "HOSP-A-DAY", 1,
                               dose_rate=999999.0, fault_code="saturated"))
    resp = client.get("/v1/facilities/HOSP-A/devices/status", headers=_auth(admin_token))
    row = next(d for d in resp.json() if d["device_id"] == "ALARAD-DSM-3002")
    assert row["connectivity_status"] == "saturated"
    assert row["last_fault_code"] == "saturated"


def test_device_status_goes_offline_after_the_configured_timeout(client, admin_token):
    """Uses the test environment's short thresholds (2s stale / 4s offline,
    set in conftest.py) and directly backdates the device's last-seen
    timestamps rather than sleeping in the test."""
    from app.db import SessionLocal
    from app.models import Device

    secret = bind_device(client, admin_token, "ALARAD-DSM-3003")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-3003", "ST-01", "HOSP-A", "HOSP-A-DAY", 1))

    db = SessionLocal()
    device = db.get(Device, "ALARAD-DSM-3003")
    device.last_reading_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    device.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()
    db.close()

    resp = client.get("/v1/facilities/HOSP-A/devices/status", headers=_auth(admin_token))
    row = next(d for d in resp.json() if d["device_id"] == "ALARAD-DSM-3003")
    assert row["connectivity_status"] == "offline"


def test_device_status_is_stale_between_the_two_thresholds(client, admin_token):
    from app.db import SessionLocal
    from app.models import Device

    secret = bind_device(client, admin_token, "ALARAD-DSM-3004")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-3004", "ST-01", "HOSP-A", "HOSP-A-DAY", 1))

    db = SessionLocal()
    device = db.get(Device, "ALARAD-DSM-3004")
    device.last_reading_at = datetime.now(timezone.utc) - timedelta(seconds=3)  # between 2s stale and 4s offline
    device.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=3)
    db.commit()
    db.close()

    resp = client.get("/v1/facilities/HOSP-A/devices/status", headers=_auth(admin_token))
    row = next(d for d in resp.json() if d["device_id"] == "ALARAD-DSM-3004")
    assert row["connectivity_status"] == "stale"


def test_heartbeat_sweep_detects_offline_device_and_logs_it_once(client, admin_token):
    """Runs the ACTUAL sweep function (not the dashboard's on-demand status
    check) and confirms it logs exactly one audit entry even if we call it
    twice in a row — no log spam on every pass."""
    from app.db import SessionLocal
    from app.models import Device, AuditLog
    from app.heartbeat_sweep import run_sweep_once

    secret = bind_device(client, admin_token, "ALARAD-DSM-3005")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-3005", "ST-01", "HOSP-A", "HOSP-A-DAY", 1))

    db = SessionLocal()
    device = db.get(Device, "ALARAD-DSM-3005")
    device.last_reading_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    device.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()

    offline_1 = run_sweep_once(db)
    offline_2 = run_sweep_once(db)
    assert "ALARAD-DSM-3005" in offline_1
    assert "ALARAD-DSM-3005" in offline_2

    entries = db.query(AuditLog).filter(
        AuditLog.actor == "device:ALARAD-DSM-3005", AuditLog.action == "device_offline_detected"
    ).all()
    assert len(entries) == 1  # not duplicated on the second pass
    db.close()


def test_bind_and_alert_creation_are_audit_logged(client, admin_token, rso_token):
    from app.db import SessionLocal
    from app.models import AuditLog

    bind_device(client, admin_token, "ALARAD-DSM-3006")
    client.post("/v1/devices/ALARAD-DSM-3006/alerts", headers=_auth(rso_token),
                json={"level": "info", "vibration_pattern": "short", "message_short": "x"})

    db = SessionLocal()
    actions = {a.action for a in db.query(AuditLog).all()}
    db.close()
    assert "bind_device" in actions
    assert "create_alert" in actions
    assert "login" in actions
