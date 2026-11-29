"""
Phase 2.1 §3 — actual, automatic heartbeat monitoring. Started as a
background asyncio task at app startup (see main.py); also directly
callable (and tested) as a single pass without needing to wait for the
real interval to elapse.
"""
import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from . import config
from .db import SessionLocal
from .models import Device, AuditLog
from .device_status import compute_connectivity_status

logger = logging.getLogger("alarad.heartbeat_sweep")


def run_sweep_once(db, now: datetime = None) -> list:
    """Returns the list of device_ids found offline this pass. Logs an
    AuditLog 'device_offline_detected' entry the FIRST time a device is seen
    offline (not on every subsequent sweep, to avoid log spam) — detected by
    checking whether the most recent such entry for this device is itself
    already within the offline window."""
    now = now or datetime.now(timezone.utc)
    newly_or_still_offline = []

    devices = db.execute(select(Device)).scalars().all()
    for device in devices:
        last_seen_at = max(
            [t for t in (device.last_heartbeat_at, device.last_reading_at) if t is not None],
            default=None,
        )
        status = compute_connectivity_status(last_seen_at, now)
        if status != "offline":
            continue
        newly_or_still_offline.append(device.device_id)

        most_recent = db.execute(
            select(AuditLog)
            .where(AuditLog.actor == f"device:{device.device_id}", AuditLog.action == "device_offline_detected")
            .order_by(AuditLog.created_at.desc())
            .limit(1)
        ).scalars().first()
        already_logged_recently = (
            most_recent is not None
            and (now - most_recent.created_at).total_seconds() < config.HEARTBEAT_OFFLINE_SECONDS
        )
        if not already_logged_recently:
            db.add(AuditLog(
                actor=f"device:{device.device_id}",
                action="device_offline_detected",
                target=device.device_id,
                detail=f"last_seen_at={last_seen_at.isoformat() if last_seen_at else 'never'}",
            ))
    db.commit()
    return newly_or_still_offline


async def periodic_heartbeat_sweep():
    while True:
        try:
            db = SessionLocal()
            try:
                offline = run_sweep_once(db)
                if offline:
                    logger.info("heartbeat sweep: offline devices=%s", offline)
            finally:
                db.close()
        except Exception:
            logger.exception("heartbeat sweep pass failed")
        await asyncio.sleep(config.HEARTBEAT_SWEEP_INTERVAL_SECONDS)
