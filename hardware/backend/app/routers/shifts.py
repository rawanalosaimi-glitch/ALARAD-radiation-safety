"""
Phase 4 §1 — shift registry endpoints. A shift is now a structured,
registered code per facility (shift_id + local start/end time + IANA
timezone), not a free-text string a device can send in any formatting it
likes. See models.ShiftDefinition for why this replaces Phase 2.1's
free-text shift field.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import select

from ..auth import require_role, check_facility_access, log_action
from ..db import get_db
from ..models import ShiftDefinition
from ..pydantic_schemas import ShiftDefinitionCreate, ShiftDefinitionOut

router = APIRouter(prefix="/v1/facilities", tags=["shifts"])


@router.post("/{facility_id}/shifts", response_model=ShiftDefinitionOut, status_code=201)
def create_shift(facility_id: str, body: ShiftDefinitionCreate, db: Session = Depends(get_db),
                  claims: dict = Depends(require_role("admin"))):
    check_facility_access(claims, facility_id)
    existing = db.get(ShiftDefinition, body.shift_id)
    if existing is not None and existing.facility_id != facility_id:
        raise HTTPException(status_code=409, detail="shift_id already registered for a different facility")
    if existing:
        existing.label = body.label
        existing.start_time_local = body.start_time_local
        existing.end_time_local = body.end_time_local
        existing.timezone_name = body.timezone_name
        shift = existing
    else:
        shift = ShiftDefinition(
            shift_id=body.shift_id, facility_id=facility_id, label=body.label,
            start_time_local=body.start_time_local, end_time_local=body.end_time_local,
            timezone_name=body.timezone_name,
        )
        db.add(shift)
    db.commit()
    log_action(db, actor=claims["sub"], action="create_shift", target=body.shift_id,
               detail=f"facility_id={facility_id} label={body.label}")
    return ShiftDefinitionOut(shift_id=shift.shift_id, facility_id=shift.facility_id, label=shift.label,
                               start_time_local=shift.start_time_local, end_time_local=shift.end_time_local,
                               timezone_name=shift.timezone_name)


@router.get("/{facility_id}/shifts", response_model=list[ShiftDefinitionOut])
def list_shifts(facility_id: str, db: Session = Depends(get_db),
                 claims: dict = Depends(require_role("admin", "rso"))):
    check_facility_access(claims, facility_id)
    rows = db.execute(select(ShiftDefinition).where(ShiftDefinition.facility_id == facility_id)).scalars().all()
    return [ShiftDefinitionOut(shift_id=r.shift_id, facility_id=r.facility_id, label=r.label,
                                start_time_local=r.start_time_local, end_time_local=r.end_time_local,
                                timezone_name=r.timezone_name) for r in rows]
