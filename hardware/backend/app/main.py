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
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .db import Base, engine
from .routers import devices, readings, alerts, status
from . import auth
from .heartbeat_sweep import periodic_heartbeat_sweep

logging.basicConfig(level=logging.INFO)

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
    allow_origins=[
        "http://localhost:8080", "http://127.0.0.1:8080",
        "http://localhost:18080", "http://127.0.0.1:18080",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(devices.router)
app.include_router(readings.router)
app.include_router(alerts.router)
app.include_router(status.router)

_sweep_task = None


@app.on_event("startup")
async def on_startup():
    global _sweep_task
    Base.metadata.create_all(bind=engine)
    _sweep_task = asyncio.create_task(periodic_heartbeat_sweep())


@app.on_event("shutdown")
async def on_shutdown():
    if _sweep_task:
        _sweep_task.cancel()


@app.get("/health")
def health():
    return {"status": "ok"}
