"""GenoSecure backend configuration (env-overridable; no production secrets hardcoded)."""
import os

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_DIR = os.path.dirname(BACKEND_DIR)

DB_PATH = os.environ.get("GENOSECURE_DB", os.path.join(BACKEND_DIR, "genosecure.db"))
DEVICE_KEY = os.environ.get("GENOSECURE_DEVICE_KEY", "terminal-demo-key")
TOKEN_SECRET = os.environ.get("GENOSECURE_TOKEN_SECRET", "dev-only-change-in-production-genosecure")

TOKEN_TTL_SECONDS = int(os.environ.get("GENOSECURE_TOKEN_TTL", str(8 * 3600)))
ACCESS_GRANT_MINUTES = int(os.environ.get("GENOSECURE_GRANT_MINUTES", "60"))
REQUEST_TTL_MINUTES = int(os.environ.get("GENOSECURE_REQUEST_TTL_MINUTES", "30"))
EMERGENCY_MINUTES = int(os.environ.get("GENOSECURE_EMERGENCY_MINUTES", "30"))

ALLOWED_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "GENOSECURE_ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000",
    ).split(",")
    if o.strip()
]
