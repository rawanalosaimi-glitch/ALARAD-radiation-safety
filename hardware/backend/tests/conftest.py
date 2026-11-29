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
from app.models import AdminUser
from app import security


@pytest.fixture(autouse=True)
def clean_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    db.add(AdminUser(username="test-admin", password_hash=security.hash_password("test-pass"), role="admin"))
    db.add(AdminUser(username="test-rso", password_hash=security.hash_password("test-pass"), role="rso"))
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
