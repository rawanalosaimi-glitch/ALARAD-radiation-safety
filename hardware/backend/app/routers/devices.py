from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session

from .. import security
from ..auth import require_role, check_facility_access, log_action
from ..db import get_db
from ..models import Device, ShiftDefinition
from ..pydantic_schemas import BindRequest, BindResponse, HeartbeatRequest

router = APIRouter(prefix="/v1/devices", tags=["devices"])


def get_device_or_401(device_id: str, db: Session) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=401, detail="Unknown device")
    return device


async def verify_device_signature(device: Device, request: Request, x_device_signature: str = Header(default="")):
    raw_body = await request.body()
    plaintext_secret = security.decrypt_secret(device.hmac_secret_encrypted)
    if not security.verify_signature(plaintext_secret, raw_body, x_device_signature):
        raise HTTPException(status_code=401, detail="Invalid device signature")


@router.post("/{device_id}/bind", response_model=BindResponse)
def bind_device(device_id: str, body: BindRequest, db: Session = Depends(get_db),
                 claims: dict = Depends(require_role("admin"))):
    """Phase 2.1: provisioning now requires a real admin JWT, replacing the
    Phase 2 static X-Admin-Key entirely. Logged to the audit trail.
    Phase 4 §4: the admin's own facility_scope (if any) must cover the
    facility this device is being bound to.
    Phase 4 §1: shift_id must be a shift already registered for this
    facility via POST /v1/facilities/{facility_id}/shifts — binding to an
    unregistered or wrong-facility shift_id is rejected outright, rather
    than silently accepted as free text would have been."""
    check_facility_access(claims, body.facility_id)
    shift = db.get(ShiftDefinition, body.shift_id)
    if shift is None or shift.facility_id != body.facility_id:
        raise HTTPException(status_code=400,
                             detail=f"shift_id '{body.shift_id}' is not a registered shift for facility '{body.facility_id}'")
    existing = db.get(Device, device_id)
    secret = security.generate_device_secret()
    encrypted = security.encrypt_secret(secret)
    if existing:
        existing.employee_id = body.employee_id
        existing.facility_id = body.facility_id
        existing.shift_id = body.shift_id
        existing.device_class = body.device_class
        existing.hmac_secret_encrypted = encrypted
        existing.bound_at = datetime.now(timezone.utc)
        device = existing
    else:
        device = Device(
            device_id=device_id,
            employee_id=body.employee_id,
            facility_id=body.facility_id,
            shift_id=body.shift_id,
            device_class=body.device_class,
            hmac_secret_encrypted=encrypted,
        )
        db.add(device)
    db.commit()
    log_action(db, actor=claims["sub"], action="bind_device", target=device_id,
               detail=f"employee_id={body.employee_id} device_class={body.device_class}")
    return BindResponse(
        device_id=device.device_id,
        employee_id=device.employee_id,
        bound_at_utc=device.bound_at.isoformat(),
        device_class=device.device_class,
        hmac_secret=secret,  # plaintext returned ONCE, at bind time only — never again, never stored as plaintext
    )


@router.post("/{device_id}/heartbeat", status_code=204)
async def heartbeat(device_id: str, body: HeartbeatRequest, request: Request,
                     x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    device = get_device_or_401(device_id, db)
    await verify_device_signature(device, request, x_device_signature)
    # Phase 2.1: actually persisted now (Phase 2 left this as a no-op).
    # The device's own claimed connectivity_state/battery are recorded for
    # reference, but the AUTHORITATIVE connectivity_status (device_status.py)
    # is computed by the server from elapsed time, never trusted from the
    # device's self-report alone.
    device.last_heartbeat_at = datetime.now(timezone.utc)
    device.device_reported_battery_pct = body.battery_pct
    db.commit()
    return None
