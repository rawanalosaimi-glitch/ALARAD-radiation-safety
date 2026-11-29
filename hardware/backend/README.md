# ALARAD Hardware Backend — local prototype (Phase 2 → 2.1 → 3 → 4)

Implements `hardware/api/openapi.yaml` against a local PostgreSQL database.
**Not deployed anywhere. No paid service of any kind.**

## Known limitations and open decisions (documented deliberately, not hidden)

- **Device secrets are encrypted at rest** (Fernet, Phase 2.1) but the
  encryption key itself (`HMAC_SECRET_ENCRYPTION_KEY`) and the JWT signing
  key (`JWT_SECRET_KEY`) fall back to fixed local-dev values if not set via
  environment variable — **Phase 4 §2 now makes this a hard fail-fast**:
  with `ENVIRONMENT=production`, the app refuses to start at all if either
  is missing or still equal to the committed default (see
  `app/main.py::_validate_production_secrets()`). `scripts/rotate_hmac_encryption_key.py`
  (Phase 4 §3) re-encrypts every device's secret under a new key without
  re-binding any device — see Phase 4 Drive doc "02 - Secrets Management
  and Key Rotation".
- **Admin/RSO accounts are real (bcrypt + JWT, Phase 2.1)**, replacing the
  Phase 2 static admin key, but there is no self-service signup or
  password reset — only `scripts/create_admin_user.py`. **Phase 4 §4**
  adds an optional `facility_scope` per account for RBAC facility
  isolation (every facility-scoped endpoint now rejects an account for
  any other facility_id, server-side) — omit it only for a true
  super-admin.
- **Login now has rate limiting and a failed-attempt lockout** (Phase 4
  §5, `app/rate_limit.py`) — **in-memory only**, so it does not coordinate
  across multiple backend processes; fine for this single-process
  prototype, would need a shared store (e.g. Redis) before any real
  horizontal scaling.
- **JWT key rotation is a hard cutover, not a graceful rollover**: there is
  no refresh-token mechanism, so changing `JWT_SECRET_KEY` immediately
  invalidates every outstanding token and every admin/RSO must log in
  again. Acceptable for this small a user base; reconsider if the roster
  grows.
- **Cumulative dose integration is a simple rate × elapsed-time model**
  between consecutive *accepted* readings for a device — a reasonable
  prototype approximation, not a clinically validated dosimetry algorithm.
  See the Scientific and Clinical Caution Notice (Drive).
- **Dose accounting during a connectivity outage is a genuine, undecided
  trade-off (Phase 4 §7)**: readings a device buffers while offline and
  resends in a burst after reconnecting are stored and fully visible/
  auditable, but the server's own delayed-detection (which never trusts
  the device's clock alone) correctly flags each one `fault_code=delayed`
  and excludes it from the official cumulative dose — so real exposure
  incurred during a true outage is NOT retroactively credited once
  delivered late. This is the safe-by-construction choice (never
  fabricate a dose value from a stale timestamp) but it also means an
  outage can under-count true exposure. See
  `tests/test_phase4_hardening.py::test_dose_never_double_counted_when_buffered_readings_resent_after_an_outage`
  and Phase 4 Drive doc "03 - Known Limitations and Open Decisions" —
  deliberately left for your decision, not silently resolved.
- **The duplicate/conflict comparison compares against the *server's
  final* `fault_code`**, not necessarily the one the device originally
  submitted. Noted, not fixed, since it only affects well-behaved retries.
- **The device registry's shift field is now a structured, registered
  `shift_id`** (Phase 4 §1 — see `POST /v1/facilities/{facility_id}/shifts`,
  `app/models.py::ShiftDefinition`), replacing the Phase 2.1 free-text
  `shift` string that testing found fragile under exact-string comparison.
  The impersonation check (Phase 2.1 §8) still compares exact IDs, but IDs
  now come from a controlled per-facility registry instead of arbitrary
  device-supplied text — closing the specific fragility found earlier,
  though exact-ID comparison itself is unchanged.
- **The heartbeat sweep (Phase 2.1 §3) and the on-demand status endpoint
  both rely on `last_heartbeat_at`/`last_reading_at`**; a device that has
  literally never sent anything (never bound a connection) just shows
  `offline` immediately — there is no separate "never seen since bind"
  state, by design (it would add a state with no distinct action for it).
  **Phase 4 §6 confirms this state is fully database-derived** (nothing
  about connectivity status lives in a Python-process-local variable), so
  a real server restart loses nothing this logic needs — see
  `test_device_status_depends_only_on_persisted_state_not_process_memory`.
- **The Live Hardware dashboard view is intentionally a separate,
  additive screen**, not a toggle woven into the existing mock-data views
  (Dashboard, Staff Monitor, etc.) — see Phase 3 doc "05 - Simulation vs
  Live Hardware Mode Design Decision" for why.
- **The existing dashboard shell's sidebar navigation is not phone-
  responsive** (found during a Phase 4 multi-device check — causes
  horizontal overflow at a ~390px phone viewport width; tablet/laptop
  widths are fine). This is a pre-existing gap in the shared shell, not
  something Phase 3/4 introduced, and fixing it means touching shared
  CSS/layout — left for your approval rather than redesigned silently.
  See Phase 4 Drive doc "05 - Deployment Plan".

## How this was actually run and verified in the build session

The Docker daemon could not be started inside the sandboxed container this
was built in (nested-container permission restrictions). So:

- **`docker-compose.yml` is the real, intended way to run Postgres** on a
  normal development machine with Docker available — use it there.
- **In this build/verification session**, a plain local PostgreSQL 16
  install (`apt install postgresql`, already present) was used instead.
  Every test below was actually run against this real local Postgres —
  nothing was mocked.
- Likewise, no standalone background web server was left running across
  tool calls in this sandbox (a harness restriction encountered while
  building this, not a project limitation) — the Phase 3 acceptance test
  (`hardware/tests/test_acceptance_e2e.py`) serves the dashboard from a
  bounded in-process thread for the duration of one script run and tears
  it down before exiting, rather than leaving a persistent server.
- **Phase 4 re-attempted starting the Docker daemon and it is still
  blocked** by the same sandbox restriction as Phase 2 (not a project
  limitation) — `docker-compose.yml` therefore remains unverified by
  direct execution in this session; everything else in this phase (the
  Alembic migration, `scripts/backup_db.sh` / `restore_db.sh`,
  `scripts/rotate_hmac_encryption_key.py`, the full acceptance E2E chain)
  WAS actually run against the real local PostgreSQL install and
  confirmed working, not just reasoned about from the code.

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

Swagger UI: http://localhost:8000/docs · Health check: http://localhost:8000/health

## Running it without Docker (what was actually used to verify this build)

```bash
sudo apt install -y postgresql
sudo service postgresql start
sudo -u postgres psql -c "CREATE ROLE alarad_app LOGIN PASSWORD 'alarad_local_dev_only';"
sudo -u postgres psql -c "CREATE DATABASE alarad_hardware OWNER alarad_app;"
cd hardware/backend
pip install -r requirements.txt
export DATABASE_URL="postgresql+psycopg2://alarad_app:alarad_local_dev_only@localhost:5432/alarad_hardware"
uvicorn app.main:app --port 8000
```

## Creating an admin/RSO account (replaces the old static admin key)

```bash
python3 scripts/create_admin_user.py alice '<password>' admin        # super-admin, all facilities
python3 scripts/create_admin_user.py bob '<password>' rso HOSP-A     # RSO restricted to facility HOSP-A (Phase 4 §4)
```

## Applying database migrations (Phase 4 §8 — replaces create_all for real use)

```bash
cd hardware/backend
python3 -m alembic upgrade head
```

`app/main.py`'s own `Base.metadata.create_all()` call is kept ONLY for the
test suite's throwaway, drop-and-recreate-per-test database — a real run
(local or deployed) should always apply migrations explicitly first. Any
future schema change gets its own migration:
`python3 -m alembic revision --autogenerate -m "<description>"`.

## Running the backend test suite

```bash
sudo -u postgres psql -c "CREATE DATABASE alarad_hardware_test OWNER alarad_app;"
cd hardware/backend
python3 -m pytest tests/ -v
```

53/53 pass (21 original Phase 2 + 17 Phase 2.1 security/reliability/
concurrency + 15 new Phase 4 cloud-deployment-readiness tests). Phase 1's
separate 21 offline unit tests (`hardware/tests/`, run with
`python3 -m unittest discover -s hardware/tests`) still pass unchanged —
**74 automated tests in total**, plus the full Phase 3/4 acceptance E2E
script below.

## Running the Phase 3 acceptance test (full chain, with screenshots)

With the backend already running and at least one admin account created:

```bash
cd /path/to/repo
ACCEPT_ADMIN_USER=alice ACCEPT_ADMIN_PASS='<password>' \
  python3 hardware/tests/test_acceptance_e2e.py
```

Verifies, with real HTTP calls and a real headless-browser dashboard load
(no mocks): Virtual Hardware Emulator → Backend → Database → Dashboard →
Alert → Virtual Hardware Emulator → Acknowledgment. Screenshots land in
`hardware/tests/screenshots/`.

## Pointing the Virtual Hardware Emulator at this backend manually

```bash
# 1. Log in, register a structured shift (Phase 4 §1 — once per facility), then bind a device
TOKEN=$(curl -s -X POST http://localhost:8000/v1/auth/login \
  -H "Content-Type: application/json" -d '{"username":"alice","password":"<password>"}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -X POST http://localhost:8000/v1/facilities/HOSP-A/shifts \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"shift_id":"HOSP-A-DAY","label":"Day","start_time_local":"07:00:00","end_time_local":"15:00:00","timezone_name":"Asia/Riyadh"}'

curl -X POST http://localhost:8000/v1/devices/ALARAD-DSM-9001/bind \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"employee_id":"ST-TEST-01","facility_id":"HOSP-A","shift_id":"HOSP-A-DAY","device_class":"simulated"}'
# -> copy the returned hmac_secret

# 2. Send readings
python3 ../emulator/virtual_hardware_emulator.py --count 20 \
  --device-id ALARAD-DSM-9001 --employee-id ST-TEST-01 --facility-id HOSP-A --shift-id HOSP-A-DAY \
  --target http://localhost:8000/v1/facilities/HOSP-A/readings --secret <the secret>

# 3. Send an alert (as the RSO/dashboard would) and receive+ack it as the device
curl -X POST http://localhost:8000/v1/devices/ALARAD-DSM-9001/alerts \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"level":"critical","vibration_pattern":"triple_long","message_short":"test"}'
python3 ../emulator/alert_listener.py --device-id ALARAD-DSM-9001 --secret <the secret> --max-cycles 3
```

## Running the dashboard against this backend

The dashboard (`index.html` at the repo root) must be served over HTTP, not
opened as a `file://` URL (ES modules require it), and from an origin the
backend's CORS allowlist includes (`app/main.py`: `localhost:8080` or
`localhost:18080` by default):

```bash
cd /path/to/repo
python3 -m http.server 8080
# open http://localhost:8080/index.html, go to "Live Hardware" in the nav,
# log in with an admin/RSO account created above
```
