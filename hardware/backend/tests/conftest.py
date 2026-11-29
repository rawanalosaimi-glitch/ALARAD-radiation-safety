import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg2://alarad_app:alarad_local_dev_only@localhost:5432/alarad_hardware_test",
)
# Phase 2.1: no more ADMIN_API_KEY — JWT_SECRET_KEY and HMAC_SECRET_ENCRYPTION_KEY
# fall back to config.py's fixed local-dev values, which is fine for tests.
os.environ.setdefault("HEARTBEAT_STALE_SECONDS", "2")
os.environ.setdefault("HEARTBEAT_OFFLINE_SECONDS", "4")

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import Base, engine, SessionLocal
from app.models import AdminUser, ShiftDefinition
from app import security, rate_limit


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rate_limit.reset_all()  # Phase 4 §5: don't let one test's failed logins/rate hits bleed into the next
    db = SessionLocal()
    # Super-admin/RSO (facility_scope=None) — unrestricted, matches every
    # pre-Phase-4 test's assumption of full access to facility "HOSP-A".
    db.add(AdminUser(username="test-admin", password_hash=security.hash_password("test-pass"), role="admin"))
    db.add(AdminUser(username="test-rso", password_hash=security.hash_password("test-pass"), role="rso"))
    # Phase 4 §4: a facility-scoped admin, restricted to HOSP-B only — used
    # by the new RBAC facility-isolation tests in test_security.py.
    db.add(AdminUser(username="test-admin-hospb", password_hash=security.hash_password("test-pass"),
                      role="admin", facility_scope="HOSP-B"))
    # Phase 4 §1: the default structured shift every test binds devices
    # into, replacing the old free-text "Day" string.
    db.add(ShiftDefinition(shift_id="HOSP-A-DAY", facility_id="HOSP-A", label="Day",
                            start_time_local="07:00:00", end_time_local="15:00:00",
                            timezone_name="Asia/Riyadh"))
    db.commit()
    db.close()
    yield
    SessionLocal().close()


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def admin_token(client):
    resp = client.post("/v1/auth/login", json={"username": "test-admin", "password": "test-pass"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def rso_token(client):
    resp = client.post("/v1/auth/login", json={"username": "test-rso", "password": "test-pass"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


@pytest.fixture
def hospb_admin_token(client):
    resp = client.post("/v1/auth/login", json={"username": "test-admin-hospb", "password": "test-pass"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]
