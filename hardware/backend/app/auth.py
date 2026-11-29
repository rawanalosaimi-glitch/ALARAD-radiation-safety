"""
Phase 2.1 RBAC. Two roles: "admin" (full access) and "rso" (can create
alerts and view everything an admin can view, cannot provision devices).
Replaces the Phase 2 static X-Admin-Key entirely — there is no code path
left that accepts it.
"""
import jwt
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from sqlalchemy import select

from . import security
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


def log_action(db: Session, actor: str, action: str, target: str = None, detail: str = None):
    db.add(AuditLog(actor=actor, action=action, target=target, detail=detail))
    db.commit()


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.get(AdminUser, body.username)
    if user is None or not security.verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token_info = security.issue_jwt(user.username, user.role)
    log_action(db, actor=user.username, action="login")
    return LoginResponse(**token_info)
