"""
Phase 2.1 RBAC. Two roles: "admin" (full access) and "rso" (can create
alerts and view everything an admin can view, cannot provision devices).
Replaces the Phase 2 static X-Admin-Key entirely — there is no code path
left that accepts it.
"""
import jwt
from fastapi import APIRouter, Depends, HTTPException, Header, Request
from sqlalchemy.orm import Session
from sqlalchemy import select

from . import config, rate_limit, security
from .db import get_db
from .models import AdminUser, AuditLog
from .pydantic_schemas import LoginRequest, LoginResponse

router = APIRouter(prefix="/v1/auth", tags=["auth"])


def get_current_claims(authorization: str = Header(default="")) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or malformed Authorization header")
    token = authorization[len("Bearer "):]
    try:
        return security.decode_jwt(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def require_role(*allowed_roles: str):
    def dependency(claims: dict = Depends(get_current_claims)) -> dict:
        if claims.get("role") not in allowed_roles:
            raise HTTPException(status_code=403, detail=f"Role '{claims.get('role')}' not permitted for this action")
        return claims
    return dependency


def check_facility_access(claims: dict, facility_id: str):
    """Phase 4 §4 — RBAC facility isolation. claims['facility_scope'] is
    None only for a true super-admin (every facility); any other value
    restricts this user to that one facility_id, enforced here on every
    endpoint that reads or writes facility-scoped data (device status,
    binding, alerts, readings). A client-supplied facility_id is NEVER
    trusted on its own — this check runs against the JWT claim, which was
    itself set from the AdminUser row at login time, not from anything the
    client can influence on this request."""
    scope = claims.get("facility_scope")
    if scope is not None and scope != facility_id:
        raise HTTPException(status_code=403,
                             detail=f"user '{claims.get('sub')}' is not permitted to access facility '{facility_id}'")


def log_action(db: Session, actor: str, action: str, target: str = None, detail: str = None):
    db.add(AuditLog(actor=actor, action=action, target=target, detail=detail))
    db.commit()


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Phase 4 §5: per-IP request-rate limiting (anti-flood) plus a
    per-username failed-attempt lockout (anti-brute-force) — neither
    existed through Phase 2.1/3, when login had no abuse protection at
    all beyond the password check itself."""
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limit.check_rate_limit(f"login_ip:{client_ip}",
                                        config.RATE_LIMIT_LOGIN_MAX, config.RATE_LIMIT_LOGIN_WINDOW_SECONDS):
        raise HTTPException(status_code=429, detail="Too many login attempts from this address, slow down")

    locked_for = rate_limit.is_login_locked(body.username)
    if locked_for > 0:
        raise HTTPException(status_code=423, detail=f"Account temporarily locked; retry in {int(locked_for) + 1}s")

    user = db.get(AdminUser, body.username)
    if user is None or not security.verify_password(body.password, user.password_hash):
        rate_limit.record_failed_login(body.username, config.LOGIN_MAX_FAILED_ATTEMPTS, config.LOGIN_LOCKOUT_SECONDS)
        raise HTTPException(status_code=401, detail="Invalid username or password")

    rate_limit.record_successful_login(body.username)
    token_info = security.issue_jwt(user.username, user.role, user.facility_scope)
    log_action(db, actor=user.username, action="login")
    return LoginResponse(**token_info)
