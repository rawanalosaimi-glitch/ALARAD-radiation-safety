import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql+psycopg2://alarad_app:alarad_local_dev_only@localhost:5432/alarad_hardware",
)
ADMIN_API_KEY = os.environ.get("ADMIN_API_KEY", "local-dev-admin-key-change-me")
DELAYED_THRESHOLD_SECONDS = int(os.environ.get("DELAYED_THRESHOLD_SECONDS", "60"))
