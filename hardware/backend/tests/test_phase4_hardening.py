"""
Phase 4 — cloud-deployment-readiness hardening tests.

Covers: structured shift_id registry (§1), production secret fail-fast
(§2), RBAC facility isolation (§4), login rate-limiting/lockout (§5),
heartbeat state surviving a server restart (§6), and dose-accounting
safety when a device resends readings buffered during an outage (§7).
"""
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from helpers import bind_device, make_reading, post_reading, now_iso, get_readings, device_request


# --- §1: structured shift_id registry ---

def test_create_and_list_shift_requires_admin(client, admin_token, rso_token):
    resp = client.post("/v1/facilities/HOSP-A/shifts",
                        headers={"Authorization": f"Bearer {admin_token}"},
                        json={"shift_id": "HOSP-A-NIGHT", "label": "Night",
                              "start_time_local": "23:00:00", "end_time_local": "07:00:00",
                              "timezone_name": "Asia/Riyadh"})
    assert resp.status_code == 201, resp.text

    # RSO may list shifts (read) but not create them
    forbidden = client.post("/v1/facilities/HOSP-A/shifts",
                             headers={"Authorization": f"Bearer {rso_token}"},
                             json={"shift_id": "HOSP-A-SWING", "label": "Swing",
                                   "start_time_local": "15:00:00", "end_time_local": "23:00:00",
                                   "timezone_name": "Asia/Riyadh"})
    assert forbidden.status_code == 403

    listing = client.get("/v1/facilities/HOSP-A/shifts", headers={"Authorization": f"Bearer {rso_token}"})
    assert listing.status_code == 200
    ids = {s["shift_id"] for s in listing.json()}
    assert {"HOSP-A-DAY", "HOSP-A-NIGHT"} <= ids


def test_bind_with_unregistered_shift_id_rejected(client, admin_token):
    resp = client.post(
        "/v1/devices/ALARAD-DSM-5001/bind",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift_id": "NO-SUCH-SHIFT", "device_class": "simulated"},
    )
    assert resp.status_code == 400
    assert "not a registered shift" in resp.json()["detail"]


def test_bind_with_shift_id_from_a_different_facility_rejected(client, admin_token):
    client.post("/v1/facilities/HOSP-B/shifts", headers={"Authorization": f"Bearer {admin_token}"},
                json={"shift_id": "HOSP-B-DAY", "label": "Day", "start_time_local": "07:00:00",
                      "end_time_local": "15:00:00", "timezone_name": "Asia/Riyadh"})
    resp = client.post(
        "/v1/devices/ALARAD-DSM-5002/bind",
        headers={"Authorization": f"Bearer {admin_token}"},
        # facility_id says HOSP-A but shift_id belongs to HOSP-B
        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift_id": "HOSP-B-DAY", "device_class": "simulated"},
    )
    assert resp.status_code == 400


def test_old_free_text_shift_field_no_longer_accepted(client, admin_token):
    """The wire payload's shift field must now be a registered ID — a
    device still sending the old free-text format is rejected outright by
    the formal schema, not silently coerced."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-5003")
    payload = make_reading("ALARAD-DSM-5003", "ST-01", "HOSP-A", "HOSP-A-DAY", 1)
    payload["shift_id"] = "Day — 07:00-15:00"  # old free-text style — fails the new pattern
    resp = post_reading(client, "HOSP-A", secret, payload)
    assert resp.status_code == 400


# --- §4: RBAC facility isolation ---

def test_facility_scoped_admin_cannot_bind_a_device_outside_their_facility(client, hospb_admin_token):
    resp = client.post(
        "/v1/devices/ALARAD-DSM-5010/bind",
        headers={"Authorization": f"Bearer {hospb_admin_token}"},
        json={"employee_id": "ST-01", "facility_id": "HOSP-A", "shift_id": "HOSP-A-DAY", "device_class": "simulated"},
    )
    assert resp.status_code == 403


def test_facility_scoped_admin_cannot_read_another_facilitys_device_status(client, admin_token, hospb_admin_token):
    bind_device(client, admin_token, "ALARAD-DSM-5011")  # bound to HOSP-A by the unrestricted super-admin
    resp = client.get("/v1/facilities/HOSP-A/devices/status", headers={"Authorization": f"Bearer {hospb_admin_token}"})
    assert resp.status_code == 403


def test_facility_scoped_admin_can_access_their_own_facility(client, admin_token, hospb_admin_token):
    client.post("/v1/facilities/HOSP-B/shifts", headers={"Authorization": f"Bearer {admin_token}"},
                json={"shift_id": "HOSP-B-DAY", "label": "Day", "start_time_local": "07:00:00",
                      "end_time_local": "15:00:00", "timezone_name": "Asia/Riyadh"})
    resp = client.post(
        "/v1/devices/ALARAD-DSM-5012/bind",
        headers={"Authorization": f"Bearer {hospb_admin_token}"},
        json={"employee_id": "ST-01", "facility_id": "HOSP-B", "shift_id": "HOSP-B-DAY", "device_class": "simulated"},
    )
    assert resp.status_code == 200
    status = client.get("/v1/facilities/HOSP-B/devices/status", headers={"Authorization": f"Bearer {hospb_admin_token}"})
    assert status.status_code == 200


def test_readings_query_endpoint_now_requires_auth_and_facility_scope(client, admin_token, hospb_admin_token):
    """This endpoint had NO authentication at all through Phase 3 — closed
    here (Phase 4 §4 finding)."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-5013")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-5013", "ST-01", "HOSP-A", "HOSP-A-DAY", 1))

    no_auth = client.get("/v1/facilities/HOSP-A/readings", params={"deviceId": "ALARAD-DSM-5013", "dataSource": "simulated"})
    assert no_auth.status_code == 401

    wrong_facility = get_readings(client, hospb_admin_token, "HOSP-A", deviceId="ALARAD-DSM-5013", dataSource="simulated")
    assert wrong_facility.status_code == 403

    ok = get_readings(client, admin_token, "HOSP-A", deviceId="ALARAD-DSM-5013", dataSource="simulated")
    assert ok.status_code == 200


# --- §5: login rate limiting / lockout ---

def test_login_locks_out_after_repeated_failed_attempts(client):
    for _ in range(5):  # LOGIN_MAX_FAILED_ATTEMPTS (conftest default = app default = 5)
        resp = client.post("/v1/auth/login", json={"username": "test-admin", "password": "wrong"})
        assert resp.status_code == 401
    locked = client.post("/v1/auth/login", json={"username": "test-admin", "password": "test-pass"})  # even the RIGHT password
    assert locked.status_code == 423


def test_successful_login_resets_the_failed_attempt_counter(client):
    for _ in range(3):
        client.post("/v1/auth/login", json={"username": "test-rso", "password": "wrong"})
    ok = client.post("/v1/auth/login", json={"username": "test-rso", "password": "test-pass"})
    assert ok.status_code == 200
    # the counter should be back at zero, not still accumulating toward lockout
    for _ in range(3):
        resp = client.post("/v1/auth/login", json={"username": "test-rso", "password": "wrong"})
        assert resp.status_code == 401  # not yet 423 — proves the earlier success cleared the count


# --- §6: heartbeat/device-status state survives a server restart ---

def test_device_status_depends_only_on_persisted_state_not_process_memory(client, admin_token):
    """Phase 4 §6. device_status.py / heartbeat_sweep.py are pure functions
    of (device row, latest reading, now) read fresh from the database —
    nothing about connectivity status lives in a Python-process-local
    variable. A real server restart therefore loses nothing this logic
    needs. Simulated here with a BRAND NEW SessionLocal() standing in for
    a freshly restarted process, reading state written by a session that
    is then closed and discarded — exactly like process memory after a
    restart."""
    from app.db import SessionLocal
    from app.models import Device
    from app.device_status import compute_full_status
    from app.heartbeat_sweep import run_sweep_once

    secret = bind_device(client, admin_token, "ALARAD-DSM-5020")
    post_reading(client, "HOSP-A", secret, make_reading("ALARAD-DSM-5020", "ST-01", "HOSP-A", "HOSP-A-DAY", 1))

    db1 = SessionLocal()
    device = db1.get(Device, "ALARAD-DSM-5020")
    device.last_reading_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    device.last_heartbeat_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db1.commit()
    db1.close()  # this session, and anything it held in memory, is now gone

    db2 = SessionLocal()  # a brand-new session — nothing carried over from db1
    device2 = db2.get(Device, "ALARAD-DSM-5020")
    status = compute_full_status(device2, None, datetime.now(timezone.utc))
    assert status["connectivity_status"] == "offline"

    offline = run_sweep_once(db2)
    assert "ALARAD-DSM-5020" in offline
    db2.close()


# --- §7: dose-accounting safety on reconnect / buffered-reading resend ---

def test_dose_never_double_counted_when_buffered_readings_resent_after_an_outage(client, admin_token):
    """Phase 4 §7 finding, deliberately NOT silently resolved — see Phase 4
    doc '04 - Known Limitations and Open Decisions'. Simulates a device
    that buffered several REAL readings while offline, then sends them all
    in a fast burst right after reconnecting (their device_timestamp_utc
    values are therefore all in the past relative to server_received_at).
    Verifies the two SAFETY properties that must hold regardless: (1) no
    crash, no duplicate rows, exactly one row per sequence_number; (2) the
    server's own delayed-detection — which never trusts the device's clock
    alone — correctly flags every stale-timestamped buffered reading and
    EXCLUDES it from the official cumulative dose rather than fabricating a
    value for it. This also means real exposure during a true outage is
    NOT retroactively credited to the official total once delivered late:
    a genuine trade-off, flagged here for the user's decision rather than
    changed unilaterally."""
    secret = bind_device(client, admin_token, "ALARAD-DSM-5021", employee_id="ST-21", device_class="real")
    buffered_time_1 = (datetime.now(timezone.utc) - timedelta(seconds=300)).strftime("%Y-%m-%dT%H:%M:%SZ")
    buffered_time_2 = (datetime.now(timezone.utc) - timedelta(seconds=200)).strftime("%Y-%m-%dT%H:%M:%SZ")
    delivery_time = now_iso()

    p1 = make_reading("ALARAD-DSM-5021", "ST-21", "HOSP-A", "HOSP-A-DAY", 1, data_source="real", dose_rate=200.0,
                       device_timestamp_utc=buffered_time_1, timestamp_utc=delivery_time)
    p2 = make_reading("ALARAD-DSM-5021", "ST-21", "HOSP-A", "HOSP-A-DAY", 2, data_source="real", dose_rate=200.0,
                       device_timestamp_utc=buffered_time_2, timestamp_utc=delivery_time)
    p3 = make_reading("ALARAD-DSM-5021", "ST-21", "HOSP-A", "HOSP-A-DAY", 3, data_source="real", dose_rate=200.0,
                       device_timestamp_utc=delivery_time, timestamp_utc=delivery_time)

    r1 = post_reading(client, "HOSP-A", secret, p1)
    r2 = post_reading(client, "HOSP-A", secret, p2)
    r3 = post_reading(client, "HOSP-A", secret, p3)
    assert r1.status_code == 202 and r2.status_code == 202 and r3.status_code == 202

    assert r1.json()["fault_code"] == "delayed" and r1.json()["counted_toward_official_dose"] is False
    assert r2.json()["fault_code"] == "delayed" and r2.json()["counted_toward_official_dose"] is False
    assert r3.json()["fault_code"] is None and r3.json()["counted_toward_official_dose"] is True

    view = get_readings(client, admin_token, "HOSP-A", deviceId="ALARAD-DSM-5021", dataSource="real")
    items = view.json()["items"]
    assert len(items) == 3  # every buffered reading stored and auditable — nothing silently dropped

    from app.db import SessionLocal
    from app.models import Device
    db = SessionLocal()
    device = db.get(Device, "ALARAD-DSM-5021")
    # the only counted reading was the first ever counted for this device,
    # so it only establishes the dose-accumulation anchor (0 increment) —
    # never double-counted, never negative, never fabricated.
    assert device.server_cumulative_dose_mSv == 0.0
    db.close()


# --- §2: fail-fast on insecure/missing production secrets ---

def test_app_refuses_to_start_in_production_with_default_secrets(tmp_path):
    """Phase 4 §2. Spawns the app in a SEPARATE process with
    ENVIRONMENT=production and the secrets left at their known local-dev
    defaults — must exit non-zero rather than ever start serving. Run out
    of process (not via TestClient/ASGI lifespan in this same pytest
    process) so a failed startup can't affect any other test's app state."""
    env = os.environ.copy()
    env["ENVIRONMENT"] = "production"
    env.pop("JWT_SECRET_KEY", None)
    env.pop("HMAC_SECRET_ENCRYPTION_KEY", None)
    backend_dir = Path(__file__).resolve().parents[1]
    script = (
        "import sys; sys.path.insert(0, %r)\n"
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "with TestClient(app):\n"
        "    pass\n"
    ) % str(backend_dir)
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert "insecure secret" in (result.stdout + result.stderr)


# --- §3: HMAC encryption-key rotation ---

def test_hmac_key_rotation_script_preserves_the_plaintext_secret(client, admin_token):
    """Phase 4 §3. Runs scripts/rotate_hmac_encryption_key.py for real
    against the test database, then confirms the device's secret decrypts
    to the SAME plaintext under the NEW key — i.e. the device never needs
    to be re-bound, only the app's HMAC_SECRET_ENCRYPTION_KEY env var
    needs to change."""
    from cryptography.fernet import Fernet
    from app.db import SessionLocal
    from app.models import Device
    from app import config as app_config

    secret = bind_device(client, admin_token, "ALARAD-DSM-5030")
    old_key = app_config.HMAC_SECRET_ENCRYPTION_KEY
    new_key = Fernet.generate_key().decode()

    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, str(backend_dir / "scripts" / "rotate_hmac_encryption_key.py"), old_key, new_key],
        env=os.environ, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Rotated" in result.stdout

    db = SessionLocal()
    row = db.get(Device, "ALARAD-DSM-5030")
    new_fernet = Fernet(new_key.encode())
    decrypted = new_fernet.decrypt(row.hmac_secret_encrypted.encode()).decode()
    db.close()
    assert decrypted == secret


def test_app_starts_fine_in_production_with_real_secrets_set(tmp_path):
    env = os.environ.copy()
    env["ENVIRONMENT"] = "production"
    env["JWT_SECRET_KEY"] = "a-real-random-production-secret-value"
    env["HMAC_SECRET_ENCRYPTION_KEY"] = "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz="
    backend_dir = Path(__file__).resolve().parents[1]
    script = (
        "import sys; sys.path.insert(0, %r)\n"
        "from fastapi.testclient import TestClient\n"
        "from app.main import app\n"
        "with TestClient(app):\n"
        "    pass\n"
        "print('STARTED_OK')\n"
    ) % str(backend_dir)
    result = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "STARTED_OK" in result.stdout
