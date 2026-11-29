#!/usr/bin/env python3
"""
Create (or reset the password of) an admin/RSO account. Run this once per
account you need — there is no self-service signup, deliberately.

Usage:
  python3 scripts/create_admin_user.py <username> <password> <admin|rso>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal, Base, engine
from app.models import AdminUser
from app import security


def main():
    if len(sys.argv) != 4 or sys.argv[3] not in ("admin", "rso"):
        print(__doc__)
        sys.exit(1)
    username, password, role = sys.argv[1], sys.argv[2], sys.argv[3]

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.get(AdminUser, username)
        password_hash = security.hash_password(password)
        if existing:
            existing.password_hash = password_hash
            existing.role = role
            print(f"Updated existing user '{username}' (role={role}).")
        else:
            db.add(AdminUser(username=username, password_hash=password_hash, role=role))
            print(f"Created user '{username}' (role={role}).")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
