"""Pattern Intelligence — top-level entry points (Phase 32).

Thin orchestration only; all real computation lives in
agent_core.pattern_intelligence.customer_patterns and .business_patterns.
Mirrors the role-gating convention of agent_core.outstanding_intelligence /
agent_core.stock_intelligence: enforced again here (defense in depth) even
though the Express layer already gates md-only access.
"""
from __future__ import annotations

from typing import Any

from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store
from agent_core.pattern_intelligence.business_patterns import generate_business_patterns
from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns

ALLOWED_ROLES = ("md",)


class UnauthorizedPatternIntelligenceError(Exception):
    pass


def _check_role(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedPatternIntelligenceError(f"role {role!r} is not permitted to access Pattern Intelligence (md only)")


def get_business_pattern_intelligence(role: str = "md", store: CustomerIdentityStore | None = None) -> dict[str, Any]:
    _check_role(role)
    return generate_business_patterns(store)


def get_customer_pattern_intelligence(canonical_customer_id: str, role: str = "md", store: CustomerIdentityStore | None = None) -> dict[str, Any]:
    _check_role(role)
    store = store or get_customer_identity_store()
    return generate_customer_patterns(canonical_customer_id, store)
