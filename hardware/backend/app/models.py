from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, JSON
)
from datetime import datetime, timezone

from .db import Base


def utcnow():
    return datetime.now(timezone.utc)


class ShiftDefinition(Base):
    """Phase 4 §1 — structured replacement for the free-text `shift` field.
    Phase 2.1 testing found that a free-text shift compared by exact string
    equality is fragile (binding with "Day" and a device sending
    "Day — 07:00-15:00" both mean the same shift to a human but are
    rejected as identity_mismatch). A shift is now a registered code per
    facility with an explicit local start/end time and IANA timezone,
    created once via POST /v1/facilities/{facility_id}/shifts and then
    referenced everywhere by its shift_id — never free text again."""
    __tablename__ = "shift_definitions"

    shift_id = Column(String, primary_key=True)  # e.g. "HOSP-A-DAY"
    facility_id = Column(String, nullable=False, index=True)
    label = Column(String, nullable=False)  # human-readable, e.g. "Day"
    start_time_local = Column(String, nullable=False)  # "HH:MM:SS", local to timezone_name
    end_time_local = Column(String, nullable=False)
    timezone_name = Column(String, nullable=False)  # IANA, e.g. "Asia/Riyadh"
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Device(Base):
    """A registered device. device_class is decided at bind time by whoever
    calls the RBAC-protected /bind endpoint — it is NEVER inferred from a
    reading payload's own data_source claim. This is the server-side device
    registry described in Phase 1 doc "06 - Test vs Real Environment
    Separation Design". employee_id/facility_id/shift here are likewise the
    registry's own record — a reading whose payload disagrees with these is
    rejected (Phase 2.1 §8: impersonation defense)."""
    __tablename__ = "devices"

    device_id = Column(String, primary_key=True)
    employee_id = Column(String, nullable=False)
    facility_id = Column(String, nullable=False)
    shift_id = Column(String, ForeignKey("shift_definitions.shift_id"), nullable=False)
    device_class = Column(String, nullable=False, default="simulated")  # "real" | "simulated" — same vocabulary as Reading.data_source, deliberately
    hmac_secret_encrypted = Column(String, nullable=False)  # Fernet ciphertext — see security.py; never the plaintext secret
    bound_at = Column(DateTime(timezone=True), default=utcnow)

    last_sequence_number = Column(Integer, nullable=True)
    last_accepted_dose_at = Column(DateTime(timezone=True), nullable=True)
    server_cumulative_dose_mSv = Column(Float, nullable=False, default=0.0)
    recent_dose_rates = Column(JSON, nullable=False, default=list)  # last few values, for frozen-reading detection

    # Phase 2.1: heartbeat monitoring
    last_heartbeat_at = Column(DateTime(timezone=True), nullable=True)
    last_reading_at = Column(DateTime(timezone=True), nullable=True)
    device_reported_battery_pct = Column(Integer, nullable=True)


class Reading(Base):
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String, ForeignKey("devices.device_id"), nullable=False, index=True)
    employee_id = Column(String, nullable=False)
    facility_id = Column(String, nullable=False, index=True)
    shift_id = Column(String, nullable=False)
    sequence_number = Column(Integer, nullable=False)
    device_timestamp_utc = Column(DateTime(timezone=True), nullable=False)
    client_timestamp_utc = Column(DateTime(timezone=True), nullable=False)  # as claimed in the payload
    server_received_at = Column(DateTime(timezone=True), nullable=False)   # stamped by this server, never client-supplied
    data_source = Column(String, nullable=False)  # "real" | "simulated"

    dose_rate_uSv_h = Column(Float, nullable=True)
    cumulative_dose_mSv_device_reported = Column(Float, nullable=True)
    raw_counts = Column(Integer, nullable=True)
    heart_rate_bpm = Column(Float, nullable=True)
    respiratory_rate_bpm = Column(Float, nullable=True)
    location_room = Column(String, nullable=True)
    location_method = Column(String, nullable=True)

    calibration_status = Column(String, nullable=False)
    calibration_due_date = Column(String, nullable=True)
    fault_code = Column(String, nullable=True)  # server's FINAL decision, may differ from device's own claim

    battery_pct = Column(Integer, nullable=True)
    firmware_version = Column(String, nullable=True)
    signal_quality = Column(String, nullable=True)
    connectivity_state = Column(String, nullable=True)

    counted_toward_official_dose = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class RejectedEvent(Base):
    """Audit trail for anything the ingestion endpoint did NOT accept as a
    normal reading, or accepted but flagged (e.g. a detected reboot). Never
    silently dropped — every one of these is visible here."""
    __tablename__ = "rejected_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String, nullable=False, index=True)
    reason = Column(String, nullable=False)  # e.g. "replay_rejected", "integrity_conflict", "reboot_detected", "schema_validation_error", "device_class_mismatch", "identity_mismatch", "device_offline_detected"
    detail = Column(Text, nullable=True)
    payload_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"

    alert_id = Column(String, primary_key=True)
    device_id = Column(String, ForeignKey("devices.device_id"), nullable=False, index=True)
    level = Column(String, nullable=False)  # critical | warning | info
    vibration_pattern = Column(String, nullable=False)
    message_short = Column(String, nullable=False)
    created_by = Column(String, nullable=True)  # admin/RSO username who created it (Phase 2.1)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    # Two DISTINCT acknowledgements (Phase 3 §11) — never conflated:
    acked_at = Column(DateTime(timezone=True), nullable=True)           # device confirms it received + vibrated
    employee_acked_at = Column(DateTime(timezone=True), nullable=True)  # the human pressed "acknowledge" on the watch/app


class AdminUser(Base):
    """Phase 2.1 — replaces the static admin key with real accounts.
    Phase 4 §4: facility_scope added for RBAC facility isolation — None
    means "every facility" (reserved for a small number of true super
    admins only; see Phase 4 doc "01 - RBAC Facility Isolation"), a
    non-null value restricts every endpoint this user can reach to that
    one facility_id, server-side, never trusting a client-supplied
    facility_id alone."""
    __tablename__ = "admin_users"

    username = Column(String, primary_key=True)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)  # "admin" | "rso"
    facility_scope = Column(String, nullable=True)  # None = all facilities (super admin); else restricted to this facility_id
    created_at = Column(DateTime(timezone=True), default=utcnow)


class AuditLog(Base):
    """Every privileged action (bind, alert creation, login) — never
    silently unlogged."""
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor = Column(String, nullable=False)  # admin username, or "device:<id>" for device-originated actions
    action = Column(String, nullable=False)
    target = Column(String, nullable=True)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
