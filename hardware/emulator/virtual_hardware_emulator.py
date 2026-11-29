#!/usr/bin/env python3
"""
ALARAD Virtual Hardware Emulator — Phase 1: Software Foundation.

Generates synthetic watch/sensor readings over the exact same JSON contract
(hardware/schema/alarad-reading.schema.json) a real device would use, so the
rest of the pipeline can be built and tested before real sensor hardware
exists.

SAFETY RULES ENFORCED IN CODE, NOT JUST DOCUMENTATION:
  - `data_source` is hardcoded to "simulated" and cannot be overridden by any
    CLI flag. There is no code path in this file that can produce a "real"
    payload.
  - By default this script only prints payloads to stdout or writes them to
    a local file. It never calls a network endpoint unless you explicitly
    pass --target with a URL, and even then it is your responsibility to
    never point it at a production endpoint holding real employee data.
  - Values are modeled on the illustrative figures already hardcoded in
    src/infrastructure/mockRepository.js::getSensorReadings() in this repo
    (~201 uSv/h, ~88 bpm, ~16 breaths/min) with small random jitter — this
    is not a claim of realism, only continuity with the existing mock data
    so downstream code sees familiar numbers.

Usage:
  python3 virtual_hardware_emulator.py --count 20
  python3 virtual_hardware_emulator.py --count 20 --fault delayed
  python3 virtual_hardware_emulator.py --count 20 --out readings.jsonl
  python3 virtual_hardware_emulator.py --count 5 --target http://localhost:8000/v1/facilities/HOSP-A/readings
"""
import argparse
import hashlib
import hmac
import json
import random
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema" / "alarad-reading.schema.json"

FAULT_CHOICES = ["none", "missing", "invalid", "frozen", "delayed", "saturated", "sensor_disconnected"]


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_reading(seq: int, device_id: str, employee_id: str, facility_id: str,
                   shift_id: str, cumulative_mSv: float, fault: str, frozen_value: float) -> dict:
    now = datetime.now(timezone.utc)
    device_time = now
    dose_rate = round(190 + random.uniform(-15, 15), 1)
    fault_code = None

    if fault == "missing":
        return None  # signals "skip this reading entirely" to the caller
    if fault == "invalid":
        dose_rate = -50.0  # physically impossible; schema/server must reject
        fault_code = "invalid"
    elif fault == "frozen":
        dose_rate = frozen_value
        fault_code = "frozen"
    elif fault == "delayed":
        device_time = now - timedelta(seconds=120)  # beyond the 60s staleness threshold
        fault_code = "delayed"
    elif fault == "saturated":
        dose_rate = 999999.0
        fault_code = "saturated"
    elif fault == "sensor_disconnected":
        fault_code = "sensor_disconnected"
        dose_rate = None  # the one case where a null dose_rate in "real"-shaped data would be legitimate — still flagged simulated here

    if fault_code not in ("invalid", "saturated") and dose_rate is not None:
        cumulative_mSv += dose_rate / 1000.0 / 240.0  # rough per-15s increment for demo purposes only

    return {
        "schema_version": "1.2",
        "device_id": device_id,
        "employee_id": employee_id,
        "facility_id": facility_id,
        "shift_id": shift_id,
        "sequence_number": seq,
        "timestamp_utc": iso(now),
        "device_timestamp_utc": iso(device_time),
        "data_source": "simulated",
        "readings": {
            "dose_rate_uSv_h": dose_rate,
            "cumulative_dose_mSv": round(cumulative_mSv, 4) if dose_rate is not None else None,
            "raw_counts": None,
            "heart_rate_bpm": None,
            "respiratory_rate_bpm": None,
            "location": None,
        },
        "sensor_status": {
            "calibration_status": "unknown",
            "calibration_due_date": None,
            "fault_code": fault_code,
        },
        "device_status": {
            "battery_pct": 74,
            "firmware_version": "emulator-0.1",
            "signal_quality": "good",
            "connectivity_state": "online",
        },
    }, cumulative_mSv


def validate_locally(payload: dict) -> list:
    """Minimal structural check without requiring the `jsonschema` package.
    Falls back to it if installed, for a real schema validation pass."""
    errors = []
    try:
        import jsonschema  # type: ignore
        schema = json.loads(SCHEMA_PATH.read_text())
        validator = jsonschema.Draft202012Validator(schema)
        errors = [e.message for e in validator.iter_errors(payload)]
    except ImportError:
        if payload.get("data_source") != "simulated":
            errors.append("data_source must be 'simulated' in this emulator")
        if not payload.get("device_id", "").startswith("ALARAD-DSM-"):
            errors.append("device_id does not match expected pattern")
    return errors


def send(payload: dict, target: str, secret: str = None) -> tuple:
    """Returns (status_code_or_None, response_body_text_or_error)."""
    body = json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if secret:
        signature = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        headers["X-Device-Signature"] = signature
    req = urllib.request.Request(target, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            text = resp.read().decode("utf-8")
            print(f"  -> POST {target} : HTTP {resp.status} {text}", file=sys.stderr)
            return resp.status, text
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8")
        print(f"  -> POST {target} : HTTP {exc.code} {text}", file=sys.stderr)
        return exc.code, text
    except Exception as exc:  # local dev convenience only
        print(f"  -> POST {target} FAILED: {exc}", file=sys.stderr)
        return None, str(exc)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--device-id", default="ALARAD-DSM-9001")
    parser.add_argument("--employee-id", default="ST-TEST-01")
    parser.add_argument("--facility-id", default="HOSP-A")
    parser.add_argument("--shift-id", dest="shift_id", default="HOSP-A-DAY",
                         help="Must already be registered for --facility-id via "
                              "POST /v1/facilities/{facility_id}/shifts (Phase 4 §1) "
                              "— this emulator has no free-text shift field any more.")
    parser.add_argument("--fault", choices=FAULT_CHOICES, default="none",
                         help="Inject this fault into every generated reading, for fault-handling tests.")
    parser.add_argument("--interval", type=float, default=0.0, help="Seconds to sleep between readings (0 = as fast as possible).")
    parser.add_argument("--out", type=str, default=None, help="Append JSON Lines to this file instead of / in addition to stdout.")
    parser.add_argument("--target", type=str, default=None,
                         help="If set, POST each reading here. NEVER point this at a production endpoint with real employee data.")
    parser.add_argument("--secret", type=str, default=None,
                         help="Device HMAC secret (from the /bind response) to sign each POST with X-Device-Signature. Required by the Phase 2 backend.")
    args = parser.parse_args()

    if args.target:
        print(f"WARNING: sending to {args.target} — confirm this is NOT a production endpoint.", file=sys.stderr)

    cumulative = 0.0
    frozen_value = 185.0
    out_fh = open(args.out, "a") if args.out else None

    for seq in range(1, args.count + 1):
        result = build_reading(seq, args.device_id, args.employee_id, args.facility_id,
                                args.shift_id, cumulative, args.fault, frozen_value)
        if result is None:  # "missing" fault — simulate a dropped reading
            print(f"[{seq}] (missing — no payload sent)", file=sys.stderr)
            if args.interval:
                time.sleep(args.interval)
            continue
        payload, cumulative = result

        errors = validate_locally(payload)
        line = json.dumps(payload)
        if out_fh:
            out_fh.write(line + "\n")
        else:
            print(line)
        if errors:
            print(f"  !! schema validation errors (expected for fault={args.fault}): {errors}", file=sys.stderr)
        if args.target:
            send(payload, args.target, args.secret)
        if args.interval:
            time.sleep(args.interval)

    if out_fh:
        out_fh.close()


if __name__ == "__main__":
    main()
