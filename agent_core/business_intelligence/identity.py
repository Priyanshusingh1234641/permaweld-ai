"""Stable Business Insight Identity — Phase 40.

Fixes the inherited Phase 37 limitation: insight_id was a per-category
POSITIONAL counter (f"{category}:{seq}", seq reset every call), so the same
underlying business issue could receive a different id purely because
insight ordering changed between two calls (a new higher-severity insight
appearing before it, a count shifting a sort order, etc.).

This module answers "WHAT business issue is this?" — never "what did the
system say about it, or where did it rank, at this exact moment?" The
canonical key is built ONLY from stable semantic fields the caller already
knows at insight-construction time (category, a fixed issue_type constant
for that finding, and — only for a genuinely customer-scoped finding — a
safely-resolved VERIFIED canonical_customer_id). It deliberately excludes:
generated_at, current rank/position, summary text, dynamic counts, and any
other transient metadata — none of those are hashed, ever.

Customer identity safety (Requirement D): the customer component of a
canonical key is only ever a real canonical_customer_id from
agent_core.customer_identity.lookup.resolve_verified_customer_by_name — an
EXACT match (Tier 1/2), never fuzzy, never auto-created. A
MATCH_REVIEW_REQUIRED, CONFLICT, or UNMATCHED name never contributes a
customer component; such an insight's identity is business-wide-scoped
only (category + issue_type + a bounded discriminator), which is exactly
the safe behavior this codebase already had — this module does not weaken
it, it only makes the resulting id stable instead of positional.
"""
from __future__ import annotations

import hashlib

_ID_PREFIX = "iss_"


def canonical_issue_key(
    category: str,
    issue_type: str,
    customer_ref: str | None = None,
    product_ref: str | None = None,
    discriminator: str | None = None,
) -> str:
    """Builds the human-readable canonical key — stable field ordering,
    normalized (stripped, lowercased where the value is not itself an
    opaque id like a canonical_customer_id), no volatile data. Two calls
    with the same real-world issue always produce the same string; two
    calls describing genuinely different issues (different category,
    different issue_type, different customer, different discriminator)
    always produce different strings."""
    parts = [f"category={category.strip().upper()}", f"issue_type={issue_type.strip().upper()}"]
    if customer_ref:
        parts.append(f"customer={customer_ref.strip()}")
    if product_ref:
        parts.append(f"product={product_ref.strip().lower()}")
    if discriminator:
        parts.append(f"discriminator={discriminator.strip().lower()}")
    return "|".join(parts)


def stable_insight_id(issue_key: str) -> str:
    """Deterministic hash of the canonical issue key. Same issue_key ->
    same id, forever, regardless of response ordering, call count, or
    timestamp — never a random UUID, never a positional counter."""
    return _ID_PREFIX + hashlib.sha256(issue_key.encode("utf-8")).hexdigest()[:16]
