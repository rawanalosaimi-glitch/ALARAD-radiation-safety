import os

# Phase 4: "development" (default, used by every test and this sandbox's
# local verification run) or "production". main.py refuses to start in
# production if the secrets below are missing or still at their known
# local-dev fallback values — see _validate_production_secrets() there.
ENVIRONMENT = os.environ.get("ENVIRONMENT", "development")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg2://alarad_app:alarad_local_dev_only@localhost:5432/alarad_hardware",
)
DELAYED_THRESHOLD_SECONDS = int(os.environ.get("DELAYED_THRESHOLD_SECONDS", "60"))

# --- Phase 2.1 security hardening ---
# Both of these MUST be set via environment variable in any real use; the
# fallback values here are clearly-marked local-dev-only defaults, exactly
# like DATABASE_URL's own "alarad_local_dev_only" password above. Neither
# belongs in the database, and neither is committed to the repo (.env is
# gitignored; .env.example only holds the placeholder).
JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "local-dev-jwt-secret-change-me")
JWT_EXPIRY_SECONDS = int(os.environ.get("JWT_EXPIRY_SECONDS", "3600"))

# Fernet key for encrypting device HMAC secrets at rest. Generate your own
# with `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
# This fallback is a fixed, publicly-known local-dev value — fine for this
# local prototype with zero real data, NOT fine for anything beyond that.
HMAC_SECRET_ENCRYPTION_KEY = os.environ.get(
    "HMAC_SECRET_ENCRYPTION_KEY", "i9wKyGJjPS4O7vuYRHJe-afkAClBAxESCQve92tlskw="
)

# Device status thresholds (seconds). Kept short so local tests don't need
# to sleep for minutes; see Phase 2.1 docs for the production-scale values
# to pick once real hardware heartbeat timing is known.
HEARTBEAT_STALE_SECONDS = int(os.environ.get("HEARTBEAT_STALE_SECONDS", "45"))
HEARTBEAT_OFFLINE_SECONDS = int(os.environ.get("HEARTBEAT_OFFLINE_SECONDS", "90"))
HEARTBEAT_SWEEP_INTERVAL_SECONDS = int(os.environ.get("HEARTBEAT_SWEEP_INTERVAL_SECONDS", "15"))

# --- Phase 4 security hardening ---

# CORS: comma-separated list of allowed origins. Never wildcarded — see
# main.py. The local-dev defaults below are the dashboard served from
# python3 -m http.server on these ports; a real deployment overrides this
# with its actual dashboard origin(s) (e.g. a Render static site URL).
CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:8080,http://127.0.0.1:8080,http://localhost:18080,http://127.0.0.1:18080",
).split(",")

# Login: both a per-IP request-rate limit (anti-flood) and a per-username
# failed-attempt lockout (anti-brute-force) — see app/rate_limit.py.
# KNOWN LIMITATION: in-memory only, not shared across multiple backend
# processes; fine for this single-process prototype, needs a shared store
# (e.g. Redis) before any real horizontal scaling. Documented, not hidden.
RATE_LIMIT_LOGIN_MAX = int(os.environ.get("RATE_LIMIT_LOGIN_MAX", "10"))
RATE_LIMIT_LOGIN_WINDOW_SECONDS = int(os.environ.get("RATE_LIMIT_LOGIN_WINDOW_SECONDS", "60"))
LOGIN_MAX_FAILED_ATTEMPTS = int(os.environ.get("LOGIN_MAX_FAILED_ATTEMPTS", "5"))
LOGIN_LOCKOUT_SECONDS = int(os.environ.get("LOGIN_LOCKOUT_SECONDS", "300"))

# Ingestion: per-device rate limit — a single wearable has no legitimate
# reason to send more than a couple of readings per second.
RATE_LIMIT_INGEST_MAX = int(os.environ.get("RATE_LIMIT_INGEST_MAX", "120"))
RATE_LIMIT_INGEST_WINDOW_SECONDS = int(os.environ.get("RATE_LIMIT_INGEST_WINDOW_SECONDS", "60"))
