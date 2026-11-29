# ALARAD Hardware Backend — Phase 2 local prototype

Implements `hardware/api/openapi.yaml` against a local PostgreSQL database.
**Not deployed anywhere. No paid service of any kind.**

## Known limitations (documented deliberately, not hidden)

- **Device secrets are stored in plain text** in the `devices` table. There
  is no KMS/vault in this zero-budget local phase. Acceptable for an
  isolated local prototype with zero real employee data; must be hardened
  (encryption at rest, a real secrets manager, rotation) before any
  production or real-patient-data use.
- **The admin key gating `/bind` is a single static shared secret**
  (`ADMIN_API_KEY`), not a real admin account/role system.
- **Cumulative dose integration is a simple rate × elapsed-time model**
  between consecutive *accepted* readings for a device — it is a
  reasonable prototype approximation, not a clinically validated dosimetry
  algorithm. See the Scientific and Clinical Caution Notice (Drive).
- **The duplicate/conflict comparison (`exact_duplicate_candidate` path)
  compares against the *server's final* `fault_code`**, not necessarily
  the one the device originally submitted (the server may have overridden
  a null to `"delayed"`/`"frozen"`). In the rare case a device's genuine
  retry happens to straddle that override, it could be misclassified as an
  integrity conflict rather than a true duplicate. Noted for Phase 3, not
  fixed now since it only affects well-behaved retries, not safety.
- **No scheduled job detects a fully "missing" device** (one that stops
  sending anything) — only a connected device sending a
  late/frozen/invalid/saturated reading is caught. A heartbeat-timeout
  sweep is designed in Phase 1 docs but not implemented here.

## How this was actually run and verified in the build session

The Docker daemon could not be started inside the sandboxed container this
was built in (nested-container permission restrictions — the harness
itself declined to let a privileged dockerd be force-started; this is not
a project or Docker limitation). So:

- **`docker-compose.yml` is the real, intended way to run Postgres** on a
  normal development machine with Docker available — use it there.
- **In this build/verification session**, a plain local PostgreSQL 16
  install (`apt install postgresql`, already present) was used instead,
  with a dedicated role/database created directly. Every test below was
  actually run against this real local Postgres — nothing was mocked.

## Running it on a normal machine (with Docker)

```bash
cd hardware/backend
cp .env.example .env
docker compose up -d           # starts Postgres only, on localhost:5432
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export $(cat .env | xargs)
uvicorn app.main:app --reload --port 8000
```

Swagger UI: http://localhost:8000/docs
Health check: http://localhost:8000/health

## Running it without Docker (what was actually used to verify this build)

```bash
sudo apt install -y postgresql
sudo service postgresql start
sudo -u postgres psql -c "CREATE ROLE alarad_app LOGIN PASSWORD 'alarad_local_dev_only';"
sudo -u postgres psql -c "CREATE DATABASE alarad_hardware OWNER alarad_app;"
cd hardware/backend
pip install -r requirements.txt
export DATABASE_URL="postgresql+psycopg2://alarad_app:alarad_local_dev_only@localhost:5432/alarad_hardware"
export ADMIN_API_KEY="local-dev-admin-key-change-me"
uvicorn app.main:app --port 8000
```

## Running the tests

```bash
sudo -u postgres psql -c "CREATE DATABASE alarad_hardware_test OWNER alarad_app;"
cd hardware/backend
python3 -m pytest tests/ -v
```

21/21 pass (see the Phase 2 completion report for the full run output and
the 3 real bugs this testing actually caught and fixed before this was
written up).

## Pointing the Virtual Hardware Emulator at this backend

```bash
# 1. Bind a device and capture its secret (requires ADMIN_API_KEY)
curl -X POST http://localhost:8000/v1/devices/ALARAD-DSM-9001/bind \
  -H "X-Admin-Key: local-dev-admin-key-change-me" \
  -H "Content-Type: application/json" \
  -d '{"employee_id":"ST-TEST-01","facility_id":"HOSP-A","shift":"Day","device_class":"simulated"}'
# -> copy the returned hmac_secret

# 2. Run the emulator against the live backend
python3 ../emulator/virtual_hardware_emulator.py --count 20 \
  --device-id ALARAD-DSM-9001 --employee-id ST-TEST-01 --facility-id HOSP-A \
  --target http://localhost:8000/v1/facilities/HOSP-A/readings \
  --secret <the secret from step 1>
```
