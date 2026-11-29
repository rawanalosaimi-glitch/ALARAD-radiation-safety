from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, JSON
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone

from .db import Base


def utcnow():
    return datetime.now(timezone.utc)


class Device(Base):
    """A registered device. device_class is decided at bind time by whoever
    calls the admin-protected /bind endpoint — it is NEVER inferred from a
    reading payload's own data_source claim. This is the server-side device
    registry described in Phase 1 doc "06 - Test vs Real Environment
    Separation Design"."""
    __tablename__ = "devices"

    device_id = Column(String, primary_key=True)
    employee_id = Column(String, nullable=False)
    facility_id = Column(String, nullable=False)
    shift = Column(String, nullable=False)
    device_class = Column(String, nullable=False, default="simulated")  # "real" | "simulated" — same vocabulary as Reading.data_source, deliberately
    hmac_secret = Column(String, nullable=False)  # prototype limitation — see README "Known limitations"
    bound_at = Column(DateTime(timezone=True), default=utcnow)

    last_sequence_number = Column(Integer, nullable=True)
    last_accepted_dose_at = Column(DateTime(timezone=True), nullable=True)
    server_cumulative_dose_mSv = Column(Float, nullable=False, default=0.0)
    recent_dose_rates = Column(JSON, nullable=False, default=list)  # last few values, for frozen-reading detection


class Reading(Base):
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String, ForeignKey("devices.device_id"), nullable=False, index=True)
    employee_id = Column(String, nullable=False)
    facility_id = Column(String, nullable=False, index=True)
    shift = Column(String, nullable=False)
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
    reason = Column(String, nullable=False)  # e.g. "replay_rejected", "integrity_conflict", "reboot_detected", "schema_validation_error", "device_class_mismatch"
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
    created_at = Column(DateTime(timezone=True), default=utcnow)
    acked_at = Column(DateTime(timezone=True), nullable=True)
