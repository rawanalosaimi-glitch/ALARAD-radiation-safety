"""
ALARAD Hardware Backend — Phase 2 local prototype.

NOT deployed anywhere. Runs locally against a local PostgreSQL instance
only. See hardware/backend/README.md for how to run it, and the Phase 2
Google Drive documents for the full design rationale and known
limitations/decisions pending approval.

Swagger UI is available automatically at /docs (FastAPI default) — this is
the "توفير Swagger UI" requirement; nothing extra needed to enable it.
"""
from fastapi import FastAPI

from .db import Base, engine
from .routers import devices, readings, alerts

app = FastAPI(
    title="ALARAD Hardware Ingestion API — Phase 2 local prototype",
    version="1.1.0",
    description=(
        "Local-only prototype implementing the Phase 1 OpenAPI 3.1 contract "
        "(hardware/api/openapi.yaml). No clinical thresholds or prediction "
        "logic are active here — see Scientific and Clinical Caution Notice "
        "in Google Drive, folder الاختراع."
    ),
)

app.include_router(devices.router)
app.include_router(readings.router)
app.include_router(alerts.router)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok"}
