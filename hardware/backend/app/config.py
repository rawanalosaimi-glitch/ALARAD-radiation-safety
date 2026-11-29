import os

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
