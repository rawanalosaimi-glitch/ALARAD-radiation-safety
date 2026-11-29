"""
ALARAD Hardware Backend — Phase 2.1/3 local prototype.

NOT deployed anywhere. Runs locally against a local PostgreSQL instance
only. See hardware/backend/README.md for how to run it, and the Phase 2/
Phase 2.1/Phase 3 Google Drive documents for the full design rationale and
known limitations/decisions pending approval.

Swagger UI is available automatically at /docs (FastAPI default).

CORS is enabled for localhost origins only — the dashboard (a static HTML
page served locally, see Phase 3 docs) needs to call this API from a
different local port. Never widen this beyond localhost without a reason
documented and approved, since this API is not meant to be reachable from
the open internet in this phase.
"""
import asyncio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import config
from .db import Base, engine
from .routers import devices, readings, alerts, status, shifts
from . import auth
from .heartbeat_sweep import periodic_heartbeat_sweep
from .logging_config import configure_logging, install_unhandled_exception_logging

configure_logging()

app = FastAPI(
    title="ALARAD Hardware Ingestion API — local prototype",
    version="2.1.0",
    description=(
        "Local-only prototype implementing the Phase 1 OpenAPI 3.1 contract "
        "(hardware/api/openapi.yaml), hardened in Phase 2.1 and wired to the "
        "dashboard in Phase 3. No clinical thresholds or prediction logic "
        "are active here — see Scientific and Clinical Caution Notice in "
        "Google Drive, folder الاختراع."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ALLOWED_ORIGINS,  # Phase 4 §5: env-configurable, still never a wildcard — see config.py
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(readings.router)
app.include_router(alerts.router)
app.include_router(status.router)
app.include_router(shifts.router)
install_unhandled_exception_logging(app)  # Phase 4 §9: log full tracebacks server-side, never to the client

_sweep_task = None

# Phase 4 §2: the exact known local-dev fallback values from config.py.
# Equality with either of these in production means the real secret was
# never set — refuse to start rather than run with a publicly-known key.
_INSECURE_DEFAULTS = {
    "JWT_SECRET_KEY": "local-dev-jwt-secret-change-me",
    "HMAC_SECRET_ENCRYPTION_KEY": "i9wKyGJjPS4O7vuYRHJe-afkAClBAxESCQve92tlskw=",
}


def _validate_production_secrets():
    """Phase 4 §2: in production, refuse to start at all if a safety- and
    privacy-critical secret is missing or still equal to the committed
    local-dev fallback. Raising here aborts the FastAPI startup event,
    which stops uvicorn from ever serving a request — this is a hard
    fail-fast, not a warning log a deployer could miss."""
    problems = []
    if not config.JWT_SECRET_KEY or config.JWT_SECRET_KEY == _INSECURE_DEFAULTS["JWT_SECRET_KEY"]:
        problems.append("JWT_SECRET_KEY is missing or still the local-dev default")
    if not config.HMAC_SECRET_ENCRYPTION_KEY or config.HMAC_SECRET_ENCRYPTION_KEY == _INSECURE_DEFAULTS["HMAC_SECRET_ENCRYPTION_KEY"]:
        problems.append("HMAC_SECRET_ENCRYPTION_KEY is missing or still the local-dev default")
    if problems:
        raise RuntimeError(
            "Refusing to start with ENVIRONMENT=production and insecure secret(s): "
            + "; ".join(problems)
            + ". Set real values via environment variables (see hardware/backend/README.md"
              " and Phase 4 doc '02 - Secrets Management and Key Rotation')."
        )


@app.on_event("startup")
async def on_startup():
    global _sweep_task
    if config.ENVIRONMENT == "production":
        _validate_production_secrets()
    # Phase 4 §8: schema changes are managed by Alembic migrations from
    # this phase on (see hardware/backend/alembic/) — `alembic upgrade
    # head` is a required deploy step, run before the app starts. This
    # create_all call is kept ONLY for the test suite's throwaway database
    # (tests/conftest.py drops+recreates it per test for isolation, which
    # would be absurdly slow to do through real migrations every test) —
    # it is a no-op once Alembic has already created every table.
    Base.metadata.create_all(bind=engine)
    _sweep_task = asyncio.create_task(periodic_heartbeat_sweep())


@app.on_event("shutdown")
async def on_shutdown():
    if _sweep_task:
        _sweep_task.cancel()


@app.get("/health")
def health():
    return {"status": "ok"}
