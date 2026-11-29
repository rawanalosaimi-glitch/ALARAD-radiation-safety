"""
ALARAD Phase 1 — server-side data rules.

These are pure, dependency-free functions implementing the rules described
in the "Data Rules" document (Drive, الاختراع → Phase 1 - Software
Foundation). They are not wired into any running backend (none exists yet);
they exist so the rules can be unit-tested and reused unchanged whenever the
real backend is built, instead of being redesigned from a prose description
at that point.
"""
from datetime import datetime, timezone

DELAYED_THRESHOLD_SECONDS = 60
HEARTBEAT_TIMEOUT_SECONDS = 60
FROZEN_REPEAT_COUNT = 5


def _parse(ts: str) -> datetime:
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def is_delayed(payload: dict, threshold_seconds: int = DELAYED_THRESHOLD_SECONDS) -> bool:
    """A reading is 'delayed' if the server-observed timestamp and the
    device's own claimed timestamp differ by more than the threshold.
    This check happens here — server-side — deliberately, because the
    companion research project found that trusting the device/orchestrator's
    own notion of 'is this reading stale' was an unresolved, confirmed defect
    in the simulation. The server must never rely solely on the device."""
    server_t = _parse(payload["timestamp_utc"])
    device_t = _parse(payload["device_timestamp_utc"])
    return abs((server_t - device_t).total_seconds()) > threshold_seconds


def classify_sequence(last_seen_seq: int | None, incoming_seq: int) -> str:
    """Decide what an incoming sequence_number means relative to the last
    one seen for this device.

    Returns one of:
      "ok"             — strictly greater than last seen, normal case.
      "exact_duplicate_candidate" — equal to last seen; caller must also
                          compare payload content (see classify_duplicate).
      "replay_rejected" — lower than last seen AND not a plausible reboot
                          (i.e. within a small backward window — could be an
                          out-of-order network delivery of at most a few
                          readings, which is tolerated) — reject as a replay
                          attack.
      "reboot_detected" — much lower than last seen (device appears to have
                          restarted and lost its persisted counter). This is
                          NOT rejected — it is accepted and logged as a
                          device-reset event, because a device reboot is a
                          legitimate, expected occurrence, not an attack.
    """
    if last_seen_seq is None:
        return "ok"
    if incoming_seq > last_seen_seq:
        return "ok"
    if incoming_seq == last_seen_seq:
        return "exact_duplicate_candidate"
    # incoming_seq < last_seen_seq
    small_backward_tolerance = 3  # a few out-of-order deliveries are normal over BLE/HTTP retries
    if last_seen_seq - incoming_seq <= small_backward_tolerance:
        return "replay_rejected"
    return "reboot_detected"


def classify_duplicate(previous_payload: dict, incoming_payload: dict) -> str:
    """Only called when classify_sequence() returned 'exact_duplicate_candidate'.

    Returns "true_duplicate" if the payloads are identical (safe to ignore —
    a network retry), or "integrity_conflict" if the same sequence_number
    carries different content (should never happen; must be rejected and
    flagged for investigation, never silently accepted)."""
    comparable = lambda p: {k: v for k, v in p.items() if k not in ("timestamp_utc",)}
    return "true_duplicate" if comparable(previous_payload) == comparable(incoming_payload) else "integrity_conflict"


def is_frozen(recent_dose_rates: list) -> bool:
    """True if the last FROZEN_REPEAT_COUNT dose-rate readings are exactly
    identical. Caller passes the most recent readings, oldest first."""
    if len(recent_dose_rates) < FROZEN_REPEAT_COUNT:
        return False
    last_n = recent_dose_rates[-FROZEN_REPEAT_COUNT:]
    return len(set(last_n)) == 1


def should_count_toward_official_dose(payload: dict) -> bool:
    """A reading only contributes to the server-recomputed, authoritative
    cumulative dose if it carries no fault and is a real (not simulated)
    reading. The device's own on-device cumulative_dose_mSv is for local
    display only and is never trusted as the source of truth."""
    if payload.get("data_source") != "real":
        return False
    fault = payload.get("sensor_status", {}).get("fault_code")
    return fault is None
