# ALARAD Hardware Integration — Phase 1: Software Foundation

**Branch:** `hardware/alarad-prototype-v1` (independent of `main`, `claude/research-demo-archive`,
and the separate `alarad-med` research repository).

## Scope of this directory

This directory contains **design artifacts and local, offline tooling only**:

- A formal, machine-validatable JSON Schema for the hardware → ALARAD data contract.
- An OpenAPI 3.1 contract for the (not-yet-built) ingestion API.
- A **virtual hardware emulator** — a local script that generates synthetic
  readings over the same JSON contract a real watch would use, for testing
  the pipeline before real sensor hardware exists.
- Local, offline tests for schema validation and data-rule logic (duplicate
  detection, delayed-reading detection, reboot/sequence handling).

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
