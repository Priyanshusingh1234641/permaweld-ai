"""Outbound PII masking — owner request, 2026-11-25.

Applied right before any text leaves this app for an external LLM API
(Anthropic Claude today), and reversed on the structured fields Claude
returns, so no real customer/supplier/person name, email, phone, GSTIN,
PAN, IFSC, or bank account number is ever actually transmitted.

First caller: agent_core/quotation/rfq_agent.py::extract_rfq_text() (the
RFQ-text-extraction call). Deliberately written as a standalone, reusable
module — not wired into the chat assistant (agent_core/llm/client.py's
run_chat()) yet, which is a separate, larger integration (streaming,
system-prompt context injection, ~29 tool-result shapes) left for its own
pass.

Three independent masking mechanisms, applied in order (most-specific
first, so an earlier replacement removes that substring from
consideration by a later, broader pattern):

1. Customer-name masking (find_customer_name_spans): matches against the
   REAL canonical customer identity store
   (agent_core.customer_identity.store) — reuses the EXISTING
   canonical_customer_id as the token's own identity, so the same real
   customer always gets the same token. Deliberately NOT the same
   conservative tiers agent_core.customer_identity.matcher.match_customer()
   uses for identity MERGES (which must never auto-merge on a fuzzy
   guess) — a masking false positive just costs a token in the outgoing
   text, so this matches more aggressively (any "significant" word from a
   customer's real normalized name, e.g. "reliance" from "Reliance
   Industries Ltd" matches a casual reference like "reliance wala") and
   NEVER writes anything back to the identity store itself.

2. Regex-based PII masking (mask_regex_pii): emails, phone numbers,
   GSTIN, PAN, IFSC codes. Each category gets its own per-call token
   counter (EMAIL_001, PHONE_001, ...) — these have no stable identity to
   reuse across calls, unlike a customer's canonical_customer_id.

3. Best-effort bank account number masking: a long digit run is ONLY
   masked when it appears near an account-related keyword ("a/c",
   "account", "acct", "bank") — a bare long digit run alone is
   indistinguishable from a quantity/PO number/phone variant, so this
   is deliberately conservative rather than mass-masking ordinary
   business numbers.

HONEST LIMITATION (stated here, not hidden): this module does NOT detect
a standalone human name with no other signal (e.g. "contact Mr. Verma")
— there is no NER model or similar dependency anywhere in this codebase
(confirmed by the 2026-11-25 audit) to do that reliably, and a
regex/keyword heuristic for arbitrary human names would produce far more
false positives than it's worth. Customer/company names ARE covered via
mechanism 1 above. A future pass could add a small, explicit
known-contacts list if that becomes a real, named requirement.

Fail-safe (assert_fully_masked): re-scans the ABOUT-TO-BE-SENT masked
text for any of the same regex-shaped PII patterns that is NOT already
inside a token — if one is found, raises MaskingGuardError rather than
letting the call proceed. The caller must treat this as "block the API
call, do not send," never retry silently.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any

# Owner request: a config flag, default ON. Read directly from the
# environment rather than requiring a .env entry — this app's own
# "never touch .env without being asked" constraint means this flag
# works correctly with NO .env change at all; a real deployment can add
# MASKING_ENABLED=false to .env later if it ever wants to turn this off.
def is_masking_enabled() -> bool:
    return os.getenv("MASKING_ENABLED", "true").strip().lower() != "false"


class MaskingGuardError(Exception):
    """Raised by assert_fully_masked() when a sensitive-shaped pattern
    survives masking. The caller must block the API call on this, never
    catch-and-send-anyway."""


# ---------------------------------------------------------------------------
# Regex PII detectors — ordered most-specific first (GSTIN embeds a
# PAN-shaped substring, so GSTIN must be matched and replaced BEFORE the
# PAN pattern ever gets a chance to match inside it).
# ---------------------------------------------------------------------------

GSTIN_RE = re.compile(r"\b\d{2}[A-Za-z]{5}\d{4}[A-Za-z]{1}[A-Za-z\d]{1}Z[A-Za-z\d]{1}\b")
PAN_RE = re.compile(r"\b[A-Za-z]{5}\d{4}[A-Za-z]\b")
IFSC_RE = re.compile(r"\b[A-Za-z]{4}0[A-Za-z0-9]{6}\b")
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
# Indian mobile numbers: optional +91/0 prefix, then a 10-digit number
# starting 6-9. Allows a space/hyphen after a +91 prefix (common in
# free-typed RFQ text) but not a spaced-out domestic number (too easy to
# collide with an ordinary quantity run).
PHONE_RE = re.compile(r"\b(?:\+91[-\s]?|0)?[6-9]\d{9}\b")
_ACCOUNT_KEYWORD_RE = re.compile(r"\b(?:a/c|acct|account|bank)\b", re.IGNORECASE)
_LONG_DIGIT_RUN_RE = re.compile(r"\b\d{9,18}\b")
_ACCOUNT_CONTEXT_WINDOW = 25  # chars after a keyword a digit run can appear within

_REGEX_CATEGORIES: list[tuple[str, re.Pattern]] = [
    ("GSTIN", GSTIN_RE),
    ("PAN", PAN_RE),
    ("IFSC", IFSC_RE),
    ("EMAIL", EMAIL_RE),
    ("PHONE", PHONE_RE),
]


# ---------------------------------------------------------------------------
# Customer-name masking
# ---------------------------------------------------------------------------

# Corporate-suffix / generic words excluded from "significant tokens" —
# matching on these alone would mask nearly every company's name against
# nearly every OTHER company's reference (e.g. "limited" appears in
# hundreds of real customer names) and defeats the whole point of a
# stable, customer-specific token.
_GENERIC_NAME_WORDS = {
    "ltd", "limited", "pvt", "private", "inc", "incorporated", "corp",
    "corporation", "co", "company", "llp", "llc", "industries",
    "enterprises", "group", "india", "the", "and", "of", "pvt.", "ltd.",
}


def _significant_tokens(normalized_name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", normalized_name.lower())
    return {w for w in words if len(w) >= 4 and w not in _GENERIC_NAME_WORDS}


@dataclass
class CustomerCandidate:
    canonical_customer_id: str
    display_name: str
    tokens: set[str]


def _load_customer_candidates(store: Any) -> list[CustomerCandidate]:
    candidates: list[CustomerCandidate] = []
    for record in store.list_all_canonical():
        tokens = _significant_tokens(record.normalized_customer_name)
        for alias in record.aliases:
            tokens |= _significant_tokens(alias)
        if tokens:
            candidates.append(CustomerCandidate(record.canonical_customer_id, record.display_name, tokens))
    return candidates


def find_customer_name_spans(text: str, store: Any) -> list[tuple[int, int, str, str]]:
    """Returns (start, end, canonical_customer_id, display_name) for every
    whole-word match of any real customer's "significant" name token in
    `text` — deliberately looser than the identity system's own merge-
    safety tiers (see module docstring). Spans never overlap: the
    longest, earliest match wins at each position. Never touches the
    identity store — read-only, masking-only."""
    candidates = _load_customer_candidates(store)
    if not candidates:
        return []

    raw_spans: list[tuple[int, int, str, str]] = []
    for candidate in candidates:
        for token in candidate.tokens:
            for match in re.finditer(rf"\b{re.escape(token)}\b", text, re.IGNORECASE):
                raw_spans.append((match.start(), match.end(), candidate.canonical_customer_id, candidate.display_name))

    if not raw_spans:
        return []

    # Resolve overlaps: sort by (start, -length) so the earliest, longest
    # match at each position wins; skip anything overlapping an already-
    # accepted span.
    raw_spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    accepted: list[tuple[int, int, str, str]] = []
    last_end = -1
    for start, end, canonical_id, display_name in raw_spans:
        if start >= last_end:
            accepted.append((start, end, canonical_id, display_name))
            last_end = end
    return accepted


def _customer_token(canonical_customer_id: str) -> str:
    """Stable across calls — derived from the real canonical_customer_id,
    never a fresh counter, so the SAME real customer always maps to the
    SAME token in every call."""
    import hashlib

    digest = hashlib.sha256(canonical_customer_id.encode("utf-8")).hexdigest()[:6].upper()
    return f"CUST_{digest}"


# ---------------------------------------------------------------------------
# Top-level mask / unmask
# ---------------------------------------------------------------------------


@dataclass
class MaskingResult:
    masked_text: str
    token_map: dict[str, str] = field(default_factory=dict)  # token -> real value


def mask_text(text: str, store: Any = None) -> MaskingResult:
    """The one function a caller runs before building an outgoing prompt.
    `store` is injectable (tests pass an isolated temp store); defaults
    to the real singleton."""
    if store is None:
        from agent_core.customer_identity.store import get_customer_identity_store

        store = get_customer_identity_store()

    token_map: dict[str, str] = {}
    result = text

    # 1. Customer names — longest/earliest spans first so a replacement
    # doesn't shift the positions of an edit still to come.
    spans = find_customer_name_spans(result, store)
    for start, end, canonical_id, display_name in sorted(spans, key=lambda s: s[0], reverse=True):
        token = _customer_token(canonical_id)
        token_map[token] = display_name
        result = result[:start] + token + result[end:]

    # 2. Regex PII, most specific first — each category gets its own
    # per-call counter (no stable identity to reuse, unlike a customer).
    for category, pattern in _REGEX_CATEGORIES:
        counter = 0

        def _replace(match: re.Match) -> str:
            nonlocal counter
            counter += 1
            token = f"{category}_{counter:03d}"
            token_map[token] = match.group(0)
            return token

        result = pattern.sub(_replace, result)

    # 3. Best-effort bank account number — only near an account keyword.
    result = _mask_bank_accounts_near_keywords(result, token_map)

    return MaskingResult(masked_text=result, token_map=token_map)


def _mask_bank_accounts_near_keywords(text: str, token_map: dict[str, str]) -> str:
    keyword_positions = [m.end() for m in _ACCOUNT_KEYWORD_RE.finditer(text)]
    if not keyword_positions:
        return text

    counter = 0

    def _maybe_replace(match: re.Match) -> str:
        nonlocal counter
        near_keyword = any(0 <= match.start() - kw_end <= _ACCOUNT_CONTEXT_WINDOW for kw_end in keyword_positions)
        if not near_keyword:
            return match.group(0)
        counter += 1
        token = f"BANKACCT_{counter:03d}"
        token_map[token] = match.group(0)
        return token

    return _LONG_DIGIT_RUN_RE.sub(_maybe_replace, text)


def unmask_text(text: str | None, token_map: dict[str, str]) -> str | None:
    """Reverses mask_text() on a value Claude returned. None passes
    through unchanged (several extract_rfq_text() fields are
    legitimately None when nothing was stated)."""
    if text is None:
        return None
    result = text
    for token, real_value in token_map.items():
        result = result.replace(token, real_value)
    return result


# ---------------------------------------------------------------------------
# Fail-safe outbound guard
# ---------------------------------------------------------------------------


def assert_fully_masked(masked_text: str, token_map: dict[str, str]) -> None:
    """Re-scans text that is ABOUT TO BE SENT for any sensitive-shaped
    pattern not already accounted for by a token. Raises
    MaskingGuardError if one is found — the caller must block the send,
    never catch this and send anyway. A token's OWN text (e.g.
    "CUST_4F2A1B") never matches these patterns, so a real token is
    never mistaken for a leak."""
    for category, pattern in _REGEX_CATEGORIES:
        match = pattern.search(masked_text)
        if match:
            raise MaskingGuardError(f"Unmasked {category}-shaped pattern survived masking: {match.group(0)!r}")
    # A bank-account-shaped run near a keyword that somehow survived.
    for match in _LONG_DIGIT_RUN_RE.finditer(masked_text):
        keyword_positions = [m.end() for m in _ACCOUNT_KEYWORD_RE.finditer(masked_text)]
        if any(0 <= match.start() - kw_end <= _ACCOUNT_CONTEXT_WINDOW for kw_end in keyword_positions):
            raise MaskingGuardError(f"Unmasked bank-account-shaped number survived masking: {match.group(0)!r}")
