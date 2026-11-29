import hashlib
import hmac
import json
from datetime import datetime, timezone


def sign(secret: str, body_dict: dict) -> tuple:
    body = json.dumps(body_dict).encode()
    signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return body, signature


def bind_device(client, admin_token, device_id, employee_id="ST-01", facility_id="HOSP-A",
                 shift_id="HOSP-A-DAY", device_class="simulated"):
    resp = client.post(
        f"/v1/devices/{device_id}/bind",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"employee_id": employee_id, "facility_id": facility_id, "shift_id": shift_id, "device_class": device_class},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["hmac_secret"]


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def make_reading(device_id, employee_id, facility_id, shift_id, seq, data_source="simulated",
                  dose_rate=190.0, fault_code=None, device_timestamp_utc=None, timestamp_utc=None):
    ts = timestamp_utc or now_iso()
    dts = device_timestamp_utc or ts
    return {
        "schema_version": "1.2", "device_id": device_id, "employee_id": employee_id,
        "facility_id": facility_id, "shift_id": shift_id, "sequence_number": seq,
        "timestamp_utc": ts, "device_timestamp_utc": dts, "data_source": data_source,
        "readings": {
            "dose_rate_uSv_h": dose_rate, "cumulative_dose_mSv": 0.0, "raw_counts": None,
            "heart_rate_bpm": None, "respiratory_rate_bpm": None, "location": None,
        },
        "sensor_status": {"calibration_status": "calibrated", "calibration_due_date": None, "fault_code": fault_code},
        "device_status": {"battery_pct": 80, "firmware_version": "test", "signal_quality": "good", "connectivity_state": "online"},
    }


def post_reading(client, facility_id, secret, payload):
    body, sig = sign(secret, payload)
    return client.post(f"/v1/facilities/{facility_id}/readings", content=body,
                        headers={"Content-Type": "application/json", "X-Device-Signature": sig})


def device_request(client, method, path, secret, body_dict):
    body, sig = sign(secret, body_dict)
    return client.request(method, path, content=body,
                           headers={"Content-Type": "application/json", "X-Device-Signature": sig})


def get_readings(client, admin_token, facility_id, **params):
    """Phase 4 §4: GET /readings now requires admin/rso auth — this wraps
    that so test call sites read the same as before, just with a token."""
    return client.get(f"/v1/facilities/{facility_id}/readings", params=params,
                       headers={"Authorization": f"Bearer {admin_token}"})
