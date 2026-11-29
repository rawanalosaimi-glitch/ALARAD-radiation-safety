# ALARAD Hardware Backend — local prototype (Phase 2 → 2.1 → 3)

Implements `hardware/api/openapi.yaml` against a local PostgreSQL database.
**Not deployed anywhere. No paid service of any kind.**

## Known limitations (documented deliberately, not hidden)

- **Device secrets are encrypted at rest** (Fernet, Phase 2.1) but the
  encryption key itself (`HMAC_SECRET_ENCRYPTION_KEY`) and the JWT signing
  key (`JWT_SECRET_KEY`) fall back to fixed local-dev values if not set via
  environment variable — fine for this local, zero-real-data prototype;
  a real deployment needs a real secret store (cloud KMS) issuing these.
- **Admin/RSO accounts are real (bcrypt + JWT, Phase 2.1)**, replacing the
  Phase 2 static admin key, but there is no self-service signup or
  password reset — only `scripts/create_admin_user.py`.
- **Cumulative dose integration is a simple rate × elapsed-time model**
  between consecutive *accepted* readings for a device — a reasonable
  prototype approximation, not a clinically validated dosimetry algorithm.
  See the Scientific and Clinical Caution Notice (Drive).
- **The duplicate/conflict comparison compares against the *server's
  final* `fault_code`**, not necessarily the one the device originally
  submitted. Noted, not fixed, since it only affects well-behaved retries.
- **The device registry's `shift` field is a free-text string compared for
  exact equality** (Phase 2.1 §8 impersonation check) — discovered while
  testing Phase 3 that this is fragile (e.g. binding with `"Day"` and a
  device later sending `"Day — 07:00-15:00"` is correctly rejected as an
  identity mismatch, but is easy to trip by accident, not just by an
  attacker). Worth revisiting as a structured shift code in a future phase.
- **The heartbeat sweep (Phase 2.1 §3) and the on-demand status endpoint
  both rely on `last_heartbeat_at`/`last_reading_at`**; a device that has
  literally never sent anything (never bound a connection) just shows
  `offline` immediately — there is no separate "never seen since bind"
  state, by design (it would add a state with no distinct action for it).
- **The Live Hardware dashboard view is intentionally a separate,
  additive screen**, not a toggle woven into the existing mock-data views
  (Dashboard, Staff Monitor, etc.) — see Phase 3 doc "05 - Simulation vs
  Live Hardware Mode Design Decision" for why.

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
python3 scripts/create_admin_user.py alice '<password>' admin
python3 scripts/create_admin_user.py bob '<password>' rso
```

## Running the backend test suite

```bash
sudo -u postgres psql -c "CREATE DATABASE alarad_hardware_test OWNER alarad_app;"
cd hardware/backend
python3 -m pytest tests/ -v
```

38/38 pass (21 original Phase 2 + 17 new Phase 2.1 security/reliability/
concurrency tests). Phase 1's separate 21 offline unit tests
(`hardware/tests/`, run with `python3 -m unittest discover -s hardware/tests`)
still pass unchanged — 59 automated tests in total across the two suites.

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
# 1. Log in and bind a device
TOKEN=$(curl -s -X POST http://localhost:8000/v1/auth/login \
  -H "Content-Type: application/json" -d '{"username":"alice","password":"<password>"}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")

curl -X POST http://localhost:8000/v1/devices/ALARAD-DSM-9001/bind \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"employee_id":"ST-TEST-01","facility_id":"HOSP-A","shift":"Day","device_class":"simulated"}'
# -> copy the returned hmac_secret

# 2. Send readings
python3 ../emulator/virtual_hardware_emulator.py --count 20 \
  --device-id ALARAD-DSM-9001 --employee-id ST-TEST-01 --facility-id HOSP-A --shift "Day" \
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
