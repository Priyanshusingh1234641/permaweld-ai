"""Shared, safe, read-only customer name -> VERIFIED canonical record
lookup — Phase 40.

Extracted from agent_core.action_center.service._resolve_verified_customer
(Phase 38) so agent_core.business_intelligence's new stable-identity layer
(Phase 40) can reuse the EXACT same safety-critical lookup instead of a
second, possibly-diverging copy of it — "Do NOT create a second identity
system for customers."

Returns a real CanonicalCustomerRecord only for an EXACT normalized-name or
human-verified-alias match (CustomerIdentityStore.find_by_normalized_name_or_alias,
Tier 1/2 only) — never fuzzy, never auto-created. None for anything else,
including a name that only matches a pending MATCH_REVIEW_REQUIRED/CONFLICT
review candidate, or a genuinely UNMATCHED name.
"""
from __future__ import annotations

from typing import Any


def resolve_verified_customer_by_name(raw_name: str | None, store: Any = None) -> Any:
    if not raw_name:
        return None

    from agent_core.customer_history.keys import normalize_customer_name
    from agent_core.customer_identity.store import get_customer_identity_store

    store = store or get_customer_identity_store()
    normalized = normalize_customer_name(raw_name)
    if not normalized:
        return None
    return store.find_by_normalized_name_or_alias(normalized)
