import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session
from sqlalchemy import select

from .. import security
from ..db import get_db
from ..models import Device, Alert
from ..pydantic_schemas import AlertCreateRequest, AlertAckRequest, AlertOut

router = APIRouter(prefix="/v1/devices", tags=["alerts"])


def _get_device_and_verify(device_id: str, raw_body: bytes, signature: str, db: Session) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=401, detail="Unknown device")
    if not security.verify_signature(device.hmac_secret, raw_body, signature):
        raise HTTPException(status_code=401, detail="Invalid device signature")
    return device


@router.post("/{device_id}/alerts", response_model=AlertOut, status_code=201)
async def create_alert(device_id: str, body: AlertCreateRequest, request: Request,
                        x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    """Manual/test-only alert injection — see note in pydantic_schemas.py.
    Signed the same way as a device would sign a reading, standing in for
    "the backend decided to send this" since no prediction engine exists
    yet in this phase."""
    raw_body = await request.body()
    _get_device_and_verify(device_id, raw_body, x_device_signature, db)
    alert = Alert(
        alert_id=f"al-{uuid.uuid4().hex[:12]}",
        device_id=device_id,
        level=body.level,
        vibration_pattern=body.vibration_pattern,
        message_short=body.message_short,
    )
    db.add(alert)
    db.commit()
    return AlertOut(alert_id=alert.alert_id, level=alert.level,
                     vibration_pattern=alert.vibration_pattern, message_short=alert.message_short)


@router.get("/{device_id}/alerts", response_model=list[AlertOut])
async def poll_alerts(device_id: str, request: Request,
                       x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    raw_body = await request.body()
    _get_device_and_verify(device_id, raw_body, x_device_signature, db)
    rows = db.execute(
        select(Alert).where(Alert.device_id == device_id, Alert.acked_at.is_(None))
    ).scalars().all()
    return [AlertOut(alert_id=a.alert_id, level=a.level, vibration_pattern=a.vibration_pattern,
                      message_short=a.message_short) for a in rows]


@router.post("/{device_id}/alerts/{alert_id}/ack", status_code=204)
async def ack_alert(device_id: str, alert_id: str, body: AlertAckRequest, request: Request,
                     x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    raw_body = await request.body()
    _get_device_and_verify(device_id, raw_body, x_device_signature, db)
    alert = db.get(Alert, alert_id)
    if alert is None or alert.device_id != device_id:
        raise HTTPException(status_code=404, detail="Unknown alert for this device")
    alert.acked_at = datetime.now(timezone.utc)
    db.commit()
    return None
