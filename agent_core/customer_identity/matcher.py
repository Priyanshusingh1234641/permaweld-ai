"""Tiered customer matching — Phase 28 (identity registry).

Four tiers, exactly as specified. Tier 4 NEVER merges — it can only ever
produce MATCH_REVIEW_REQUIRED or CONFLICT, both handed to a human via
review.py. Tier 3 is defined but is an honest, documented no-op: this
project has no field (GST/phone/email/ledger code) that is consistently
populated across sources (Phase 13 audit finding, re-confirmed unchanged
this phase — see PHASE13_CUSTOMER_IDENTITY_AUDIT.md and the Phase 28
discovery step of this implementation) — inventing a "strong evidence"
signal without such a field would be exactly the fabricated matching this
project has repeatedly refused to build. If a genuine secondary identifier
(e.g. GST) becomes reliably available in the future, Tier 3 is where that
logic belongs.

CONFLICT (added this pass): a stricter case of Tier 4 — when the TOP TWO
candidates are both plausible (both >= FUZZY_REVIEW_THRESHOLD) and close
enough to each other that picking "the best one" would itself be a guess.
A plain MATCH_REVIEW_REQUIRED already never auto-merges; CONFLICT exists
so a human reviewer sees "this could be EITHER X or Y" rather than being
shown only the single highest-scoring guess when a second, comparably
likely candidate exists.
"""
from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from agent_core.customer_history.keys import normalize_customer_name
from agent_core.customer_identity.models import CanonicalCustomerRecord
from agent_core.customer_identity.store import CustomerIdentityStore

EXACT = "VERIFIED"
REVIEW_REQUIRED = "MATCH_REVIEW_REQUIRED"
CONFLICT = "CONFLICT"
UNMATCHED = "UNMATCHED"

TIER_EXACT = 1
TIER_ALIAS = 2
TIER_STRONG_EVIDENCE = 3  # defined, currently always a no-op — see module docstring
TIER_FUZZY = 4

# Below this similarity ratio, two names are not even offered for human
# review — they are simply unrelated. This is a REVIEW threshold, not a
# merge threshold: nothing at or above it is ever merged automatically.
FUZZY_REVIEW_THRESHOLD = 0.90

# If the second-best candidate's score is within this margin of the best
# candidate's score (and itself still >= FUZZY_REVIEW_THRESHOLD), the two
# are considered too close to call automatically — CONFLICT, not a single
# best-guess MATCH_REVIEW_REQUIRED.
CONFLICT_MARGIN = 0.03


@dataclass
class MatchResult:
    status: str  # VERIFIED | MATCH_REVIEW_REQUIRED | CONFLICT | UNMATCHED
    canonical_customer_id: str | None
    tier: int | None
    confidence: float
    reason: str
    candidate_canonical_id: str | None = None  # set for MATCH_REVIEW_REQUIRED and CONFLICT (the top candidate)
    conflicting_candidate_id: str | None = None  # set only for CONFLICT (the second, comparably-likely candidate)


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def match_customer(raw_name: str, store: CustomerIdentityStore) -> MatchResult:
    """Never merges. Returns exactly one of VERIFIED (tier 1 or 2, an
    existing canonical customer), MATCH_REVIEW_REQUIRED (tier 4, a possible
    candidate that a human must decide on), or UNMATCHED (no existing
    canonical customer resembles this name at all — safe to treat as
    genuinely new)."""
    normalized = normalize_customer_name(raw_name)
    if not normalized:
        return MatchResult(UNMATCHED, None, None, 0.0, "blank/invalid name — no identity can be derived")

    # Tier 1 + Tier 2 — one lookup, since both are exact-string equality
    # against either the canonical name or a human-verified alias.
    existing = store.find_by_normalized_name_or_alias(normalized)
    if existing is not None:
        tier = TIER_EXACT if existing.normalized_customer_name == normalized else TIER_ALIAS
        return MatchResult(EXACT, existing.canonical_customer_id, tier, 1.0, "exact normalized match" if tier == TIER_EXACT else "verified alias match")

    # Tier 3 — see module docstring: no qualifying field exists in this
    # project today, so this tier never produces a match. Left as an
    # explicit, documented step (not silently skipped) so a future
    # engineer sees exactly why, rather than wondering if it was forgotten.
    # (No code executes here because there is nothing safe to check.)

    # Tier 4 — fuzzy candidate detection ONLY, never a merge. Tracks the
    # top TWO candidates (not just the best) so a genuine tie/near-tie can
    # be reported as CONFLICT rather than silently picking one.
    best_candidate: CanonicalCustomerRecord | None = None
    best_score = 0.0
    second_candidate: CanonicalCustomerRecord | None = None
    second_score = 0.0
    for record in store.list_all_canonical():
        score = _similarity(normalized, record.normalized_customer_name)
        if score > best_score:
            second_candidate, second_score = best_candidate, best_score
            best_candidate, best_score = record, score
        elif score > second_score:
            second_candidate, second_score = record, score

    if best_candidate is not None and best_score >= FUZZY_REVIEW_THRESHOLD:
        if (
            second_candidate is not None
            and second_score >= FUZZY_REVIEW_THRESHOLD
            and (best_score - second_score) < CONFLICT_MARGIN
        ):
            return MatchResult(
                CONFLICT,
                None,
                TIER_FUZZY,
                best_score,
                (
                    f"ambiguous between canonical customers {best_candidate.canonical_customer_id!r} "
                    f"({best_candidate.display_name!r}, similarity {best_score:.2f}) and "
                    f"{second_candidate.canonical_customer_id!r} ({second_candidate.display_name!r}, "
                    f"similarity {second_score:.2f}) — too close to pick automatically, human review required"
                ),
                candidate_canonical_id=best_candidate.canonical_customer_id,
                conflicting_candidate_id=second_candidate.canonical_customer_id,
            )
        return MatchResult(
            REVIEW_REQUIRED,
            None,
            TIER_FUZZY,
            best_score,
            f"possible match to canonical customer {best_candidate.canonical_customer_id!r} ({best_candidate.display_name!r}) at similarity {best_score:.2f} — human review required, not auto-merged",
            candidate_canonical_id=best_candidate.canonical_customer_id,
        )

    return MatchResult(UNMATCHED, None, None, 0.0, "no existing canonical customer resembles this name — safe to treat as genuinely new")
