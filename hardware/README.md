# ALARAD Hardware Integration — Phases 1 → 3

**Branch:** `hardware/alarad-prototype-v1` (independent of `main`, `claude/research-demo-archive`,
and the separate `alarad-med` research repository).

## Scope of this directory

- **Phase 1 (Software Foundation):** a formal, machine-validatable JSON
  Schema for the hardware → ALARAD data contract; an OpenAPI 3.1 contract;
  a **virtual hardware emulator**; offline tests for schema/data-rule logic.
- **Phase 2 (Local Backend Implementation):** `backend/` — a real local
  FastAPI + PostgreSQL implementation of that contract. Not deployed.
- **Phase 2.1 (Security & Reliability Hardening):** encrypted device
  secrets, real admin/RSO accounts (JWT + bcrypt, replacing a static key),
  a real heartbeat-monitoring background sweep, device-identity
  cross-checks against the registry, and concurrency-safe ingestion.
- **Phase 3 (Live Dashboard Integration):** `emulator/alert_listener.py`
  (the device side of the alert round-trip) and, at the repo root,
  `src/infrastructure/apiRepository.js` + `src/application/liveHardwareService.js`
  + `src/presentation/views/liveHardwareView.js` — a new, additive "Live
  Hardware" section of the existing dashboard, wired to the real backend.
  Every other dashboard section is completely unchanged and still runs on
  mock data. `hardware/tests/test_acceptance_e2e.py` is the automated,
  screenshotted proof of the full chain: Virtual Hardware Emulator →
  Backend → Database → Dashboard → Alert → Virtual Hardware Emulator →
  Acknowledgment.
- **Phase 4 (Cloud Deployment Preparation & Remote Integration):**
  production-readiness hardening only — nothing in this phase is actually
  deployed or publicly reachable. Structured `shift_id` registry
  (replaces Phase 2.1's fragile free-text shift), a hard fail-fast on
  insecure/missing production secrets, HMAC key rotation, RBAC facility
  isolation, login rate-limiting/lockout, confirmation that
  heartbeat/device-status state survives a server restart, a documented
  (not silently resolved) dose-accounting trade-off for connectivity
  outages, Alembic database migrations, backup/restore scripts, structured
  logging, a hosting-options comparison, and deployment files
  (`render.yaml`, `.env.example`) kept unused pending your approval of a
  specific hosting provider. See `hardware/backend/README.md`'s "Known
  limitations and open decisions" and the Phase 4 Google Drive folder.

## What this phase explicitly does NOT do

- **No paid service is deployed.** No backend is running anywhere. No cloud
  account, database, or hosting plan has been provisioned.
- **No change to the prediction/forecast engine** (`src/domain/riskEngine.js`,
  `src/domain/knowledgeEngine.js`) or to any other file outside `hardware/`.
- **No real employee or patient data is used anywhere in this directory.**
  The emulator only ever produces `data_source: "simulated"` payloads.
- **No change to the research version.** The frozen research prototype
  (`ALARAD_Prototype_Research_Demo_v1.2.3.html`) does not exist in this
  repository at all — it lives in the separate `alarad-med` repository on
  branch `research/icaire-v123-validation`, which this branch never reads
  from or writes to.

## Companion documents (Google Drive)

Full design rationale, decisions pending approval, cost estimates, and the
scientific/clinical caution notice live in Drive, folder
"الاختراع" → "Phase 1 - Software Foundation" — not duplicated here in full.
This README and the files in this directory are the authoritative, versioned
technical artifacts; the Drive documents explain and index them.
