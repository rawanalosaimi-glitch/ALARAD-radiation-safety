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
    shift: str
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
    ack_timestamp_utc: str


class AlertOut(BaseModel):
    alert_id: str
    level: str
    vibration_pattern: str
    message_short: str
