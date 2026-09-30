import os
import sys

BASE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai"
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dotenv import load_dotenv

load_dotenv(os.path.join(BASE_DIR, ".env"))

# Phase 44 — found via the production environment-security audit: this
# previously defaulted to "" when unset, silently degrading the internal
# Express<->FastAPI shared-secret check (main.py's require_shared_secret
# middleware) to comparing an absent header against an empty string —
# fail-OPEN rather than fail-safe. server/src/config/env.ts's
# `required("FASTAPI_SHARED_SECRET")` already fails fast (throws at
# startup) for the exact same variable; this now matches that same
# fail-fast convention rather than inventing a new one.
FASTAPI_SHARED_SECRET = os.getenv("FASTAPI_SHARED_SECRET") or ""
if not FASTAPI_SHARED_SECRET:
    raise RuntimeError(
        "Missing required env var: FASTAPI_SHARED_SECRET. Set it in .env "
        "(see server/src/config/env.ts, which requires the same variable) "
        "before starting fastapi_service."
    )
