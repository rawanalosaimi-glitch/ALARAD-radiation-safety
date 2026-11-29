import hmac as hmac_module
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session

from .. import security, config
from ..db import get_db
from ..models import Device
from ..pydantic_schemas import BindRequest, BindResponse, HeartbeatRequest

router = APIRouter(prefix="/v1/devices", tags=["devices"])


def require_admin_key(x_admin_key: str = Header(default="")):
    if not hmac_module.compare_digest(x_admin_key or "", config.ADMIN_API_KEY):
        raise HTTPException(status_code=401, detail="Invalid or missing admin key")


def get_device_or_401(device_id: str, db: Session) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=401, detail="Unknown device")
    return device


async def verify_device_signature(device: Device, request: Request, x_device_signature: str = Header(default="")):
    raw_body = await request.body()
    if not security.verify_signature(device.hmac_secret, raw_body, x_device_signature):
        raise HTTPException(status_code=401, detail="Invalid device signature")


@router.post("/{device_id}/bind", response_model=BindResponse, dependencies=[Depends(require_admin_key)])
def bind_device(device_id: str, body: BindRequest, db: Session = Depends(get_db)):
    existing = db.get(Device, device_id)
    secret = security.generate_device_secret()
    if existing:
        existing.employee_id = body.employee_id
        existing.facility_id = body.facility_id
        existing.shift = body.shift
        existing.device_class = body.device_class
        existing.hmac_secret = secret
        existing.bound_at = datetime.now(timezone.utc)
        device = existing
    else:
        device = Device(
            device_id=device_id,
            employee_id=body.employee_id,
            facility_id=body.facility_id,
            shift=body.shift,
            device_class=body.device_class,
            hmac_secret=secret,
        )
        db.add(device)
    db.commit()
    return BindResponse(
        device_id=device.device_id,
        employee_id=device.employee_id,
        bound_at_utc=device.bound_at.isoformat(),
        device_class=device.device_class,
        hmac_secret=secret,
    )


@router.post("/{device_id}/heartbeat", status_code=204)
async def heartbeat(device_id: str, body: HeartbeatRequest, request: Request,
                     x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    device = get_device_or_401(device_id, db)
    await verify_device_signature(device, request, x_device_signature)
    # Heartbeat is liveness-only in this phase; not persisted beyond the device row for simplicity.
    return None
