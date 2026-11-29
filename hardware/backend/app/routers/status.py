from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import select

from ..auth import require_role, check_facility_access
from ..db import get_db
from ..models import Device, Reading
from ..device_status import compute_full_status
from ..pydantic_schemas import DeviceStatusOut

router = APIRouter(prefix="/v1/facilities", tags=["status"])


@router.get("/{facility_id}/devices/status", response_model=list[DeviceStatusOut])
def devices_status(facility_id: str, db: Session = Depends(get_db),
                    claims: dict = Depends(require_role("admin", "rso"))):
    """Phase 2.1/3 addition — the dashboard's primary polling target.
    Computed fresh on every call from the current device + its latest
    reading; never a cached 'last known good' value. See device_status.py
    for the precedence rules (a stale connection and a faulted sensor are
    never silently presented as 'online' / 'safe'). Phase 4 §4: rejects
    any user whose facility_scope does not cover this facility_id."""
    check_facility_access(claims, facility_id)
    now = datetime.now(timezone.utc)
    devices = db.execute(select(Device)).scalars().all()
    out = []
    for device in devices:
        if device.facility_id != facility_id:
            continue
        latest = db.execute(
            select(Reading)
            .where(Reading.device_id == device.device_id)
            .order_by(Reading.server_received_at.desc())
            .limit(1)
        ).scalars().first()
        full = compute_full_status(device, latest, now)
        out.append(DeviceStatusOut(
            device_id=device.device_id, employee_id=device.employee_id,
            facility_id=device.facility_id, shift_id=device.shift_id, device_class=device.device_class,
            server_cumulative_dose_mSv=device.server_cumulative_dose_mSv or 0.0,
            **full,
        ))
    return out
