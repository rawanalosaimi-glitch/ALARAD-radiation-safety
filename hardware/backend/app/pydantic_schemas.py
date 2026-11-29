"""
Pydantic models for the small, hand-shaped requests (bind/heartbeat/alert)
that don't have a formal JSON Schema file. The reading payload is
deliberately NOT modeled here — it is validated against
hardware/schema/alarad-reading.schema.json directly (see routers/readings.py)
so that file stays the single source of truth, per Phase 1 doc "03 -
Formal JSON Schema Documentation".
"""
from typing import Literal, Optional
from pydantic import BaseModel


class BindRequest(BaseModel):
    employee_id: str
    facility_id: str
    shift_id: str  # Phase 4 §1: must be a shift_id already registered via POST /v1/facilities/{facility_id}/shifts
    device_class: Literal["real", "simulated"] = "simulated"  # NOTE: addition beyond the v1.1 OpenAPI contract; uses the same vocabulary as data_source deliberately — see Phase 2 report


class BindResponse(BaseModel):
    device_id: str
    employee_id: str
    bound_at_utc: str
    device_class: str
    hmac_secret: str  # returned ONCE, at bind time only


class HeartbeatRequest(BaseModel):
    timestamp_utc: str
    battery_pct: int
    connectivity_state: Literal["online", "offline_buffering"]


class AlertCreateRequest(BaseModel):
    """Manual/test-only alert injection. NOT in the v1.1 OpenAPI contract —
    added in Phase 2 because no prediction engine is wired up (per the
    explicit constraint not to activate unverified clinical thresholds), so
    there is otherwise no way to exercise the alert-delivery pipeline at
    all. Flagged for your visibility, not a silent addition."""
    level: Literal["critical", "warning", "info"]
    vibration_pattern: str
    message_short: str


class AlertAckRequest(BaseModel):
    """Device-side delivery acknowledgement — 'I received this and vibrated.'
    Distinct from EmployeeAckRequest (Phase 3 §11)."""
    ack_timestamp_utc: str


class EmployeeAckRequest(BaseModel):
    """The human pressed 'acknowledge' on the watch/app — distinct from the
    device merely confirming delivery. See Phase 3 §11."""
    ack_timestamp_utc: str


class AlertOut(BaseModel):
    alert_id: str
    level: str
    vibration_pattern: str
    message_short: str


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    role: str
    expires_at: str


class ShiftDefinitionCreate(BaseModel):
    """Phase 4 §1 — register a structured shift for a facility, replacing
    the old free-text shift field. start/end are local wall-clock times
    ("HH:MM:SS") in timezone_name (an IANA name, e.g. "Asia/Riyadh")."""
    shift_id: str
    label: str
    start_time_local: str
    end_time_local: str
    timezone_name: str


class ShiftDefinitionOut(BaseModel):
    shift_id: str
    facility_id: str
    label: str
    start_time_local: str
    end_time_local: str
    timezone_name: str


class DeviceStatusOut(BaseModel):
    """Phase 2.1/3 addition, not in the v1.1 OpenAPI contract — the
    dashboard's primary data source. Computed fresh on every call; never a
    cached/stale value presented as current (Phase 2.1 §5)."""
    device_id: str
    employee_id: str
    facility_id: str
    shift_id: str
    device_class: str
    connectivity_status: Literal["online", "stale", "offline", "sensor_fault", "saturated"]
    last_fault_code: Optional[str]
    last_dose_rate_uSv_h: Optional[float]
    server_cumulative_dose_mSv: float
    last_reading_at: Optional[str]
    last_heartbeat_at: Optional[str]
    seconds_since_last_seen: Optional[float]
    battery_pct: Optional[int]
    calibration_status: Optional[str]
