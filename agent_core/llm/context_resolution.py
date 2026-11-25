"""Phase 83B — deterministic, regex-based classification of whether a
user's message contains a customer-pronoun reference ("its", "that
customer", ...) and/or mentions a "latest/last/previous" document.

Pure and stateless — no business data, no tool call, no Claude call. This
is the SAME philosophy next-app/lib/voice/command-matcher.ts already
applies on the frontend for fixed voice phrases (classify deterministically
first; only fall through to the LLM's own judgment for anything this
narrow, explicit check doesn't recognize) — applied here, server-side, to
BOTH text and voice, since both already share ask_business_question().

This module never resolves WHO the pronoun refers to — only WHETHER one is
present. Resolution itself stays with agent_core.llm.conversation_context
(the structured, authoritative store) and, for picking which TOOL to call
with that resolved identity, Claude's own existing reasoning — this is not
a second entity-resolution engine, just the trigger that decides whether
the existing one's output is even relevant to this turn.
"""
from __future__ import annotations

import re

# Customer-referring pronoun/phrase forms (Phase 83B Section 4). Deliberately
# includes the bare pronouns "its"/"his"/"her" exactly as specified — a
# known, accepted trade-off: a message using one of these words for an
# unrelated reason (e.g. "what's its reorder point" about a product named
# in the same breath) will also be classified as a customer reference. See
# this module's own test file for the explicit list this was verified
# against; see PHASE83B_FINAL_REPORT's "Remaining gaps" section for why a
# narrower, NER-based classifier was intentionally not built this phase.
_CUSTOMER_PRONOUN_PATTERNS: tuple[str, ...] = (
    r"\bits\b",
    r"\bit's\b",
    r"\bhis\b",
    r"\bher\b",
    r"\bthis customer\b",
    r"\bthat customer\b",
    r"\bthe same customer\b",
    r"\bthis client\b",
    r"\bthat client\b",
    r"\bthe same client\b",
)

# "latest/last/previous invoice|quotation" — informational only (used to
# hint the system prompt toward the right NEW tool), never used to gate the
# "no active customer" short-circuit on its own, since this phrasing very
# often names the customer explicitly in the SAME sentence
# ("ABC Engineers' latest invoice") rather than referring back to context.
_LATEST_INVOICE_PATTERN = re.compile(r"\b(?:latest|last|previous)\s+invoice\b")
_LATEST_QUOTATION_PATTERN = re.compile(r"\b(?:latest|last|previous)\s+quot(?:e|ation)\b")

_CUSTOMER_PRONOUN_RE = re.compile("|".join(_CUSTOMER_PRONOUN_PATTERNS))


def classify_reference(message: str) -> dict[str, object]:
    """Returns {"has_customer_pronoun": bool, "mentions_latest_document":
    "invoice" | "quotation" | None}. Never raises — a malformed/empty
    message simply classifies as no reference at all."""
    text = (message or "").lower()
    has_customer_pronoun = bool(_CUSTOMER_PRONOUN_RE.search(text))

    mentions_latest_document: str | None = None
    if _LATEST_INVOICE_PATTERN.search(text):
        mentions_latest_document = "invoice"
    elif _LATEST_QUOTATION_PATTERN.search(text):
        mentions_latest_document = "quotation"

    return {"has_customer_pronoun": has_customer_pronoun, "mentions_latest_document": mentions_latest_document}
