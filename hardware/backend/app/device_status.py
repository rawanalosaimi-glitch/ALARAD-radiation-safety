"""
Pure, dependency-free device status computation — Phase 2.1 §4/§5.

Deliberately a pure function of (device row, latest reading, now) so it can
be unit-tested without timing/sleep, and so the background heartbeat sweep
and the on-demand status endpoint can never disagree (one function, two
callers).

Precedence, most to least severe:
  saturated > sensor_fault > offline > stale > online
A saturated or faulted sensor is reported as such even if the device is
still heartbeating normally — connectivity being fine does not mean the
reading is safe (Phase 2.1 §4/§5: never present a stale or faulted reading
as if it were a safe, current one).
"""
from datetime import datetime, timezone

from . import config


def seconds_since(t: datetime, now: datetime) -> float:
    if t is None:
        return None
    return (now - t).total_seconds()


def compute_connectivity_status(last_seen_at, now: datetime) -> str:
    age = seconds_since(last_seen_at, now)
    if age is None:
        return "offline"  # never seen at all
    if age > config.HEARTBEAT_OFFLINE_SECONDS:
        return "offline"
    if age > config.HEARTBEAT_STALE_SECONDS:
        return "stale"
    return "online"


def compute_full_status(device, latest_reading, now: datetime = None) -> dict:
    now = now or datetime.now(timezone.utc)
    last_seen_at = max(
        [t for t in (device.last_heartbeat_at, device.last_reading_at) if t is not None],
        default=None,
    )
    connectivity_status = compute_connectivity_status(last_seen_at, now)

    last_fault_code = latest_reading.fault_code if latest_reading else None
    # Sensor-level problems are reported even over an otherwise-fine connection.
    if last_fault_code == "saturated":
        reported_status = "saturated"
    elif last_fault_code is not None:
        reported_status = "sensor_fault"
    else:
        reported_status = connectivity_status

    return {
        "connectivity_status": reported_status,
        "last_fault_code": last_fault_code,
        "last_dose_rate_uSv_h": latest_reading.dose_rate_uSv_h if latest_reading else None,
        "last_reading_at": device.last_reading_at.isoformat() if device.last_reading_at else None,
        "last_heartbeat_at": device.last_heartbeat_at.isoformat() if device.last_heartbeat_at else None,
        "seconds_since_last_seen": seconds_since(last_seen_at, now),
        "battery_pct": latest_reading.battery_pct if latest_reading else device.device_reported_battery_pct,
        "calibration_status": latest_reading.calibration_status if latest_reading else None,
    }
