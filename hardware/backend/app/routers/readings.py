import json
from datetime import datetime, timezone
from typing import Optional, Literal

import jsonschema
from fastapi import APIRouter, Depends, HTTPException, Request, Header, Query
from sqlalchemy.orm import Session
from sqlalchemy import select

from .. import security, rules, rate_limit
from .. import config
from ..auth import require_role, check_facility_access
from ..db import get_db
from ..models import Device, Reading, RejectedEvent

router = APIRouter(prefix="/v1/facilities", tags=["readings"])

_SCHEMA = json.loads(rules.SCHEMA_PATH.read_text())
_VALIDATOR = jsonschema.Draft202012Validator(_SCHEMA)


def _parse_dt(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _log_rejected(db: Session, device_id: str, reason: str, detail: str, payload: dict):
    db.add(RejectedEvent(device_id=device_id, reason=reason, detail=detail, payload_json=payload))
    db.commit()


@router.post("/{facility_id}/readings", status_code=202)
async def ingest_reading(facility_id: str, request: Request, db: Session = Depends(get_db),
                          x_device_signature: str = Header(default="")):
    raw_body = await request.body()
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Body is not valid JSON")

    # --- 1. Formal JSON Schema validation (Phase 1's schema file, unmodified) ---
    schema_errors = sorted(_VALIDATOR.iter_errors(payload), key=lambda e: e.path)
    if schema_errors:
        _log_rejected(db, payload.get("device_id", "unknown"), "schema_validation_error",
                      "; ".join(e.message for e in schema_errors), payload)
        raise HTTPException(status_code=400, detail=[e.message for e in schema_errors])

    device_id = payload["device_id"]

    # --- Phase 4 §5: per-device ingestion rate limit (anti-flood) ---
    if not rate_limit.check_rate_limit(f"ingest:{device_id}",
                                        config.RATE_LIMIT_INGEST_MAX, config.RATE_LIMIT_INGEST_WINDOW_SECONDS):
        raise HTTPException(status_code=429, detail="Too many readings from this device, slow down")

    # Phase 2.1 §7: row-level lock for the duration of this request, so two
    # concurrent requests for the SAME device can never both read a stale
    # last_sequence_number/server_cumulative_dose_mSv and race each other —
    # the second request blocks here until the first commits (or rolls back
    # on rejection) and releases the lock. See test_concurrency.py.
    device = db.execute(
        select(Device).where(Device.device_id == device_id).with_for_update()
    ).scalars().first()
    if device is None:
        raise HTTPException(status_code=401, detail="Unknown device")

    # --- 2. HMAC signature verification (secret decrypted in-memory only) ---
    plaintext_secret = security.decrypt_secret(device.hmac_secret_encrypted)
    if not security.verify_signature(plaintext_secret, raw_body, x_device_signature):
        raise HTTPException(status_code=401, detail="Invalid device signature")

    # --- 3. facility_id in the path must match the payload (no cross-facility injection) ---
    if payload["facility_id"] != facility_id:
        raise HTTPException(status_code=400, detail="facility_id in path does not match payload")

    # --- 4. Device registry is authoritative for real-vs-simulated, never the client's own claim alone ---
    if payload["data_source"] != device.device_class:
        _log_rejected(db, device_id, "device_class_mismatch",
                      f"payload data_source={payload['data_source']!r} but device registered as {device.device_class!r}",
                      payload)
        raise HTTPException(status_code=400,
                             detail=f"data_source '{payload['data_source']}' does not match this device's registered class '{device.device_class}'")

    # --- 4b. Phase 2.1 §8: the payload's claimed identity must match the device
    # registry exactly — a device cannot impersonate a different employee,
    # facility, or shift than the one it was actually bound to. ---
    if (payload["employee_id"] != device.employee_id
            or payload["facility_id"] != device.facility_id
            or payload["shift_id"] != device.shift_id):
        _log_rejected(db, device_id, "identity_mismatch",
                      f"payload claims employee_id={payload['employee_id']!r} facility_id={payload['facility_id']!r} "
                      f"shift_id={payload['shift_id']!r} but device is registered as employee_id={device.employee_id!r} "
                      f"facility_id={device.facility_id!r} shift_id={device.shift_id!r}",
                      payload)
        raise HTTPException(status_code=400, detail="payload identity does not match this device's registry entry")

    # --- 5. Server stamps its OWN receipt time; never trusts the client's timestamp_utc for authority ---
    server_received_at = datetime.now(timezone.utc)
    device_ts = _parse_dt(payload["device_timestamp_utc"])
    client_ts = _parse_dt(payload["timestamp_utc"])

    # --- 6. Sequence / duplicate / reboot classification (Phase 1 rules, reused unchanged) ---
    classification = rules.classify_sequence(device.last_sequence_number, payload["sequence_number"])

    if classification == "exact_duplicate_candidate":
        # NOTE: more than one historical row can share (device_id, sequence_number) —
        # e.g. the device rebooted and its counter legitimately restarted from a low
        # value more than once. We only need the most recent one to compare content
        # against; scalar_one_or_none() would wrongly raise on >1 match here.
        previous = db.execute(
            select(Reading).where(Reading.device_id == device_id,
                                   Reading.sequence_number == payload["sequence_number"])
            .order_by(Reading.server_received_at.desc())
            .limit(1)
        ).scalars().first()
        if previous is not None:
            # Reconstructed to the EXACT same shape as an incoming payload (including
            # sensor_status/device_status) — classify_duplicate() does a full dict
            # comparison, so any shape mismatch here would make every resend look
            # like a conflict even when the content is truly identical.
            previous_payload = {
                "schema_version": "1.2", "device_id": previous.device_id, "employee_id": previous.employee_id,
                "facility_id": previous.facility_id, "shift_id": previous.shift_id,
                "sequence_number": previous.sequence_number,
                "timestamp_utc": previous.client_timestamp_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "device_timestamp_utc": previous.device_timestamp_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "data_source": previous.data_source,
                "readings": {
                    "dose_rate_uSv_h": previous.dose_rate_uSv_h,
                    "cumulative_dose_mSv": previous.cumulative_dose_mSv_device_reported,
                    "raw_counts": previous.raw_counts,
                    "heart_rate_bpm": previous.heart_rate_bpm,
                    "respiratory_rate_bpm": previous.respiratory_rate_bpm,
                    "location": {"room": previous.location_room, "method": previous.location_method} if previous.location_room else None,
                },
                "sensor_status": {
                    "calibration_status": previous.calibration_status,
                    "calibration_due_date": previous.calibration_due_date,
                    # NOTE: this compares against the ORIGINALLY SUBMITTED fault_code, but we
                    # only ever stored the server's final decision (which may have overridden
                    # a null to "delayed"/"frozen"). This is a known, documented simplification
                    # for Phase 2 — see the completion report's "Issues found" section.
                    "fault_code": previous.fault_code,
                },
                "device_status": {
                    "battery_pct": previous.battery_pct,
                    "firmware_version": previous.firmware_version,
                    "signal_quality": previous.signal_quality,
                    "connectivity_state": previous.connectivity_state,
                },
            }
            dup_kind = rules.classify_duplicate(previous_payload, {**payload, "timestamp_utc": previous_payload["timestamp_utc"]})
        else:
            dup_kind = "true_duplicate"  # no prior row found is unexpected but treat conservatively as a no-op
        if dup_kind == "true_duplicate":
            return {"status": "duplicate_ignored"}
        _log_rejected(db, device_id, "integrity_conflict",
                      "same sequence_number with different content", payload)
        raise HTTPException(status_code=400, detail="sequence_number reused with different content — integrity conflict")

    if classification == "replay_rejected":
        _log_rejected(db, device_id, "replay_rejected", "sequence_number moved backward within tolerance", payload)
        raise HTTPException(status_code=400, detail="sequence_number replay rejected")

    if classification == "reboot_detected":
        # NOTE: deliberately NOT committed here (unlike the reject-and-stop
        # paths above) — processing continues below within the SAME
        # transaction, so the row-level lock acquired at the top of this
        # function stays held until the final commit. Committing early here
        # would expire the ORM object and silently drop the lock mid-request.
        db.add(RejectedEvent(device_id=device_id, reason="reboot_detected",
                              detail="device sequence_number reset — accepted, not an attack", payload_json=payload))
        # fall through — this reading IS still stored normally below

    # --- 7. Server-side fault detection, independent of what the device itself claimed ---
    fault_code = payload["sensor_status"]["fault_code"]
    effective_for_delay = {"timestamp_utc": server_received_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "device_timestamp_utc": payload["device_timestamp_utc"]}
    if fault_code is None and rules.is_delayed(effective_for_delay):
        fault_code = "delayed"

    recent = list(device.recent_dose_rates or [])
    dose_rate = payload["readings"]["dose_rate_uSv_h"]
    if dose_rate is not None:
        recent = (recent + [dose_rate])[-rules.FROZEN_REPEAT_COUNT:]
    if fault_code is None and rules.is_frozen(recent):
        fault_code = "frozen"

    # --- 8. Never treat an invalid/saturated/faulted reading as a safe zero ---
    stored_dose_rate = dose_rate  # store exactly what was sent, however extreme — never coerced to 0
    reading_payload_for_counting = {**payload, "sensor_status": {**payload["sensor_status"], "fault_code": fault_code}}
    counts = rules.should_count_toward_official_dose(reading_payload_for_counting)

    reading = Reading(
        device_id=device_id,
        employee_id=payload["employee_id"],
        facility_id=payload["facility_id"],
        shift_id=payload["shift_id"],
        sequence_number=payload["sequence_number"],
        device_timestamp_utc=device_ts,
        client_timestamp_utc=client_ts,
        server_received_at=server_received_at,
        data_source=payload["data_source"],
        dose_rate_uSv_h=stored_dose_rate,
        cumulative_dose_mSv_device_reported=payload["readings"]["cumulative_dose_mSv"],
        raw_counts=payload["readings"]["raw_counts"],
        heart_rate_bpm=payload["readings"]["heart_rate_bpm"],
        respiratory_rate_bpm=payload["readings"]["respiratory_rate_bpm"],
        location_room=(payload["readings"]["location"] or {}).get("room") if payload["readings"]["location"] else None,
        location_method=(payload["readings"]["location"] or {}).get("method") if payload["readings"]["location"] else None,
        calibration_status=payload["sensor_status"]["calibration_status"],
        calibration_due_date=payload["sensor_status"]["calibration_due_date"],
        fault_code=fault_code,
        battery_pct=payload["device_status"]["battery_pct"],
        firmware_version=payload["device_status"]["firmware_version"],
        signal_quality=payload["device_status"]["signal_quality"],
        connectivity_state=payload["device_status"]["connectivity_state"],
        counted_toward_official_dose=counts,
    )
    db.add(reading)

    # --- 9. Server-recomputed authoritative cumulative dose (never trusts the device's own running total) ---
    if counts and stored_dose_rate is not None:
        if device.last_accepted_dose_at is not None:
            elapsed_hours = max(0.0, (server_received_at - device.last_accepted_dose_at).total_seconds() / 3600.0)
        else:
            elapsed_hours = 0.0  # first accepted reading contributes no increment, only establishes the anchor
        increment_mSv = (stored_dose_rate * elapsed_hours) / 1000.0
        device.server_cumulative_dose_mSv = (device.server_cumulative_dose_mSv or 0.0) + increment_mSv
        device.last_accepted_dose_at = server_received_at

    device.last_sequence_number = payload["sequence_number"]
    device.recent_dose_rates = recent
    device.last_reading_at = server_received_at  # feeds device_status.py / heartbeat_sweep.py
    db.commit()

    return {"status": "accepted", "fault_code": fault_code, "counted_toward_official_dose": counts}


@router.get("/{facility_id}/readings")
def list_readings(facility_id: str, employeeId: Optional[str] = None, deviceId: Optional[str] = None,
                   since: Optional[str] = None, until: Optional[str] = None,
                   dataSource: Literal["real", "simulated"] = Query(default="real"),
                   limit: int = Query(default=100, le=1000),
                   db: Session = Depends(get_db),
                   claims: dict = Depends(require_role("admin", "rso"))):
    """Phase 4 §4: this endpoint had NO authentication at all through Phase
    3 — a real gap for anything touching dose/health-adjacent data, closed
    here. RBAC + facility isolation now match every other facility-scoped
    endpoint."""
    check_facility_access(claims, facility_id)
    q = select(Reading).where(Reading.facility_id == facility_id, Reading.data_source == dataSource)
    if employeeId:
        q = q.where(Reading.employee_id == employeeId)
    if deviceId:
        q = q.where(Reading.device_id == deviceId)
    if since:
        q = q.where(Reading.server_received_at >= _parse_dt(since))
    if until:
        q = q.where(Reading.server_received_at <= _parse_dt(until))
    q = q.order_by(Reading.server_received_at.desc()).limit(limit)
    rows = db.execute(q).scalars().all()
    items = []
    for r in rows:
        items.append({
            "device_id": r.device_id, "employee_id": r.employee_id, "facility_id": r.facility_id,
            "shift_id": r.shift_id, "sequence_number": r.sequence_number,
            "server_received_at": r.server_received_at.isoformat(),
            "device_timestamp_utc": r.device_timestamp_utc.isoformat(),
            "data_source": r.data_source,
            "dose_rate_uSv_h": r.dose_rate_uSv_h,
            "cumulative_dose_mSv_device_reported": r.cumulative_dose_mSv_device_reported,
            "fault_code": r.fault_code,
            "counted_toward_official_dose": r.counted_toward_official_dose,
            "battery_pct": r.battery_pct,
        })
    return {"items": items, "next_page_token": None}
