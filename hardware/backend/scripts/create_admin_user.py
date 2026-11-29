#!/usr/bin/env python3
"""
Create (or reset the password of) an admin/RSO account. Run this once per
account you need — there is no self-service signup, deliberately.

Usage:
  python3 scripts/create_admin_user.py <username> <password> <admin|rso> [facility_scope]

facility_scope is optional. Omit it (or pass the literal word "all") for a
super-admin with access to every facility — reserve that for a small
number of true super admins. Pass a facility_id (e.g. "HOSP-A") to
restrict this account to only that facility (Phase 4 §4: RBAC facility
isolation) — every facility-scoped endpoint then rejects this account for
any other facility_id, server-side, regardless of what a client request
claims.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal, Base, engine
from app.models import AdminUser
from app import security


def main():
    if len(sys.argv) not in (4, 5) or sys.argv[3] not in ("admin", "rso"):
        print(__doc__)
        sys.exit(1)
    username, password, role = sys.argv[1], sys.argv[2], sys.argv[3]
    facility_scope = sys.argv[4] if len(sys.argv) == 5 and sys.argv[4] != "all" else None

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.get(AdminUser, username)
        password_hash = security.hash_password(password)
        if existing:
            existing.password_hash = password_hash
            existing.role = role
            existing.facility_scope = facility_scope
            print(f"Updated existing user '{username}' (role={role}, facility_scope={facility_scope or 'ALL'}).")
        else:
            db.add(AdminUser(username=username, password_hash=password_hash, role=role, facility_scope=facility_scope))
            print(f"Created user '{username}' (role={role}, facility_scope={facility_scope or 'ALL'}).")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
