#!/usr/bin/env python3
"""
Phase 4 §3 — rotate the Fernet key used to encrypt device HMAC secrets at
rest (HMAC_SECRET_ENCRYPTION_KEY). Does NOT change the device secrets
themselves — only re-encrypts the existing ciphertext under a new key, so
no device needs to be re-bound.

Usage:
  python3 scripts/rotate_hmac_encryption_key.py <old_key> <new_key>

Generate a new key with:
  python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

After this succeeds, set HMAC_SECRET_ENCRYPTION_KEY=<new_key> in the
deployment's environment/secret store and restart the app. Keep the old
key only long enough to confirm the new one works; do not leave two keys
around longer than necessary.

JWT_SECRET_KEY rotation needs no script: there is nothing stored under
it to re-encrypt. Simply set a new value and restart — every JWT issued
under the old key stops verifying immediately (JWT_EXPIRY_SECONDS already
bounds how long any token is valid anyway), and every logged-in user/RSO
must log in again. There is no refresh-token mechanism in this prototype,
so this is a hard cutover, not a graceful rollover — acceptable for this
small a user base, worth reconsidering if the admin/RSO roster grows.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cryptography.fernet import Fernet, InvalidToken

from app.db import SessionLocal
from app.models import Device


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    old_key, new_key = sys.argv[1], sys.argv[2]
    old_fernet = Fernet(old_key.encode())
    new_fernet = Fernet(new_key.encode())

    db = SessionLocal()
    try:
        devices = db.query(Device).all()
        rotated, failed = 0, []
        for device in devices:
            try:
                plaintext = old_fernet.decrypt(device.hmac_secret_encrypted.encode()).decode()
            except InvalidToken:
                failed.append(device.device_id)
                continue
            device.hmac_secret_encrypted = new_fernet.encrypt(plaintext.encode()).decode()
            rotated += 1
        if failed:
            print(f"ABORTING — {len(failed)} device(s) could not be decrypted with the OLD key "
                  f"(wrong old_key, or already rotated?): {failed}", file=sys.stderr)
            db.rollback()
            sys.exit(1)
        db.commit()
        print(f"Rotated {rotated} device secret(s) to the new encryption key.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
