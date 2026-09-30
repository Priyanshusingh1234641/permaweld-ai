from typing import Any

from fastapi import APIRouter, Response

router = APIRouter()


@router.get("/health")
def health():
    """LIVE — process is up and serving requests. Zero dependencies, never
    raises, always {"status": "ok"}. Existing behavior, unchanged (do not
    weaken what any existing monitor/load-balancer already depends on)."""
    return {"status": "ok"}


def _check(label: str, fn) -> tuple[str, str | None]:
    try:
        fn()
        return "ok", None
    except Exception as exc:  # noqa: BLE001 — a health check must never itself crash
        return "unavailable", f"{type(exc).__name__}: {exc}"


@router.get("/health/ready")
def ready(response: Response) -> dict[str, Any]:
    """READY / DEGRADED / DEPENDENCY_UNAVAILABLE — Phase 44 Section 5.

    Core deterministic services (customer identity, action center, approval,
    rate limiting) are required: if any of them cannot even be constructed,
    the app is DEPENDENCY_UNAVAILABLE. Claude is optional here by design —
    every existing caller (agent_core.llm.service.ask_business_question)
    already degrades to a safe "unavailable" answer on its own when Claude
    is unreachable, so its absence here is DEGRADED, never a reason to fail
    readiness. Tally is intentionally NOT probed here (would mean this
    endpoint makes a live outbound Tally connection on every poll, which
    both this router's existing /tally/status pattern and Phase 44's "do
    not connect live Tally" instruction argue against); its status is
    reported only from local configuration, and its live status remains
    available separately via GET /tally/status.
    """
    from core import config  # noqa: F401 — sys.path setup

    checks: dict[str, dict[str, str | None]] = {}

    def add(name: str, label: str, fn) -> None:
        status, detail = _check(label, fn)
        checks[name] = {"status": status, "detail": detail}

    def _customer_identity():
        from agent_core.customer_identity.store import get_customer_identity_store

        get_customer_identity_store()

    def _action_center():
        from agent_core.action_center.action_store import get_action_record_store

        get_action_record_store()

    def _approval():
        from agent_core.approval.approval_engine import get_approval_engine

        get_approval_engine()

    def _rate_limiter():
        from agent_core.operations.rate_limiter import get_rate_limiter_registry

        get_rate_limiter_registry()

    add("customer_identity", "Customer Identity store", _customer_identity)
    add("action_center", "Action Center record store", _action_center)
    add("approval", "Approval engine", _approval)
    add("rate_limiter", "Rate limiter registry", _rate_limiter)

    core_unavailable = any(c["status"] != "ok" for c in checks.values())

    claude_configured = False
    try:
        from agent_core.llm.config import get_llm_config

        claude_configured = bool(get_llm_config().api_key)
    except Exception:
        claude_configured = False
    checks["claude"] = {
        "status": "ok" if claude_configured else "not_configured",
        "detail": None if claude_configured else "ANTHROPIC_API_KEY not set — AI assistant degrades to a safe unavailable response; core BI is unaffected",
    }

    # Deliberately not a live probe — see docstring. "unknown" here only
    # means "this endpoint doesn't check"; GET /tally/status has the truth.
    checks["tally"] = {"status": "not_probed", "detail": "Tally connection status is reported by GET /tally/status, not this endpoint"}

    if core_unavailable:
        overall = "DEPENDENCY_UNAVAILABLE"
        # A real readiness probe (k8s, a load balancer, docker healthcheck)
        # keys off the HTTP status, not the body — 503 only when a CORE
        # dependency is down. READY and DEGRADED both mean "this instance
        # can serve traffic" (Claude-degraded still serves every
        # deterministic BI feature), so both stay 200.
        response.status_code = 503
    elif not claude_configured:
        overall = "DEGRADED"
    else:
        overall = "READY"

    return {"status": overall, "checks": checks}
