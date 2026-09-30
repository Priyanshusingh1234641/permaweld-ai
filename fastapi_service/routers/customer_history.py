"""Customer History API — Phase 28. Thin, read-only HTTP layer only; all
real logic lives in agent_core/customer_history/. Role enforcement happens
at the Express layer (see server/src/routes/customerHistory.routes.ts) —
this FastAPI router is only reachable via the shared-secret-gated internal
call from Express, same as every other router in this service."""
from fastapi import APIRouter

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


@router.get("/{name}/profile")
def profile(name: str):
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.customer_history.profile import build_customer_profile

    return build_customer_profile(compute_customer_key(name))


@router.get("/{name}/timeline")
def timeline(name: str):
    from agent_core.customer_history.keys import compute_customer_key
    from agent_core.customer_history.timeline import build_customer_timeline

    key = compute_customer_key(name)
    return {"customer_key": key, "events": build_customer_timeline(key) if key else []}


@router.get("/{name}/context")
def context(name: str):
    from agent_core.customer_history.context import build_customer_context
    from agent_core.customer_history.keys import compute_customer_key

    return build_customer_context(compute_customer_key(name))
