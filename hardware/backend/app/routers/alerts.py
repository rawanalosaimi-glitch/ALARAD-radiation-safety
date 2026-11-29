import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Header
from sqlalchemy.orm import Session
from sqlalchemy import select

from .. import security
from ..auth import require_role, check_facility_access, log_action
from ..db import get_db
from ..models import Device, Alert
from ..pydantic_schemas import AlertCreateRequest, AlertAckRequest, EmployeeAckRequest, AlertOut

router = APIRouter(prefix="/v1/devices", tags=["alerts"])


def _get_device_and_verify_hmac(device_id: str, raw_body: bytes, signature: str, db: Session) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=401, detail="Unknown device")
    plaintext_secret = security.decrypt_secret(device.hmac_secret_encrypted)
    if not security.verify_signature(plaintext_secret, raw_body, signature):
        raise HTTPException(status_code=401, detail="Invalid device signature")
    return device


@router.post("/{device_id}/alerts", response_model=AlertOut, status_code=201)
def create_alert(device_id: str, body: AlertCreateRequest, db: Session = Depends(get_db),
                  claims: dict = Depends(require_role("admin", "rso"))):
    """Phase 2.1 §6: restricted to admin/RSO roles and audit-logged — this
    is the dashboard (or a human operator) addressing a specific device,
    not the device creating its own alert (a design correction from Phase
    2, where this was mistakenly device-HMAC-signed instead)."""
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status_code=404, detail="Unknown device")
    check_facility_access(claims, device.facility_id)  # Phase 4 §4: can't alert a device outside your facility scope
    alert = Alert(
        alert_id=f"al-{uuid.uuid4().hex[:12]}",
        device_id=device_id,
        level=body.level,
        vibration_pattern=body.vibration_pattern,
        message_short=body.message_short,
        created_by=claims["sub"],
    )
    db.add(alert)
    db.commit()
    log_action(db, actor=claims["sub"], action="create_alert", target=device_id,
               detail=f"alert_id={alert.alert_id} level={body.level}")
    return AlertOut(alert_id=alert.alert_id, level=alert.level,
                     vibration_pattern=alert.vibration_pattern, message_short=alert.message_short)


@router.get("/{device_id}/alerts", response_model=list[AlertOut])
async def poll_alerts(device_id: str, request: Request,
                       x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    raw_body = await request.body()
    _get_device_and_verify_hmac(device_id, raw_body, x_device_signature, db)
    rows = db.execute(
        select(Alert).where(Alert.device_id == device_id, Alert.acked_at.is_(None))
    ).scalars().all()
    return [AlertOut(alert_id=a.alert_id, level=a.level, vibration_pattern=a.vibration_pattern,
                      message_short=a.message_short) for a in rows]


@router.post("/{device_id}/alerts/{alert_id}/ack", status_code=204)
async def ack_alert(device_id: str, alert_id: str, body: AlertAckRequest, request: Request,
                     x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    """Device/watch confirms it received the alert and vibrated — this is
    delivery acknowledgement, NOT the employee acknowledging they saw it.
    See /employee-ack below for the distinct human-side event."""
    raw_body = await request.body()
    _get_device_and_verify_hmac(device_id, raw_body, x_device_signature, db)
    alert = db.get(Alert, alert_id)
    if alert is None or alert.device_id != device_id:
        raise HTTPException(status_code=404, detail="Unknown alert for this device")
    alert.acked_at = datetime.now(timezone.utc)
    db.commit()
    return None


@router.post("/{device_id}/alerts/{alert_id}/employee-ack", status_code=204)
async def employee_ack_alert(device_id: str, alert_id: str, body: EmployeeAckRequest, request: Request,
                              x_device_signature: str = Header(default=""), db: Session = Depends(get_db)):
    """The human pressed 'acknowledge' on the watch/app UI (Phase 3 §11) —
    distinct from, and may arrive well after, the device's own delivery
    ack above. A device still signs this request (it is the one relaying
    the button press), but it is recorded separately."""
    raw_body = await request.body()
    _get_device_and_verify_hmac(device_id, raw_body, x_device_signature, db)
    alert = db.get(Alert, alert_id)
    if alert is None or alert.device_id != device_id:
        raise HTTPException(status_code=404, detail="Unknown alert for this device")
    alert.employee_acked_at = datetime.now(timezone.utc)
    db.commit()
    return None
