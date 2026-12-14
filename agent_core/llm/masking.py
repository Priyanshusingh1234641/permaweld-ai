"""Outbound PII masking — owner request, 2026-11-25.

Applied right before any text leaves this app for an external LLM API
(Anthropic Claude today), and reversed on the structured fields Claude
returns, so no real customer/supplier/person name, email, phone, GSTIN,
PAN, IFSC, or bank account number is ever actually transmitted.

Two callers:
  - agent_core/quotation/rfq_agent.py::extract_rfq_text() (Path B, the
    RFQ-text-extraction call) — one-shot, via mask_text()/unmask_text().
  - agent_core/llm/client.py::run_chat() + agent_core/llm/service.py::
    ask_business_question() (Path A, the chat/voice assistant — "PermaBot")
    — multi-turn, via mask_payload()/unmask_payload() and a per-
    conversation MaskingSession (so the SAME real customer/person keeps
    the SAME token across every turn of one conversation).
Path C (vision/OCR document extraction) is explicitly out of scope — a
text-masking module cannot redact a scanned image's letterhead/signature;
see the 2026-11-25 audit for why.

Four independent masking mechanisms, applied in order (most-specific
first, so an earlier replacement removes that substring from
consideration by a later, broader pattern):

1. Customer/supplier-name masking (find_customer_name_spans): matches
   against the REAL canonical identity store (agent_core.customer_
   identity.store) — this one store covers BOTH sides of a Tally ledger
   (agent_core/tally_history/ingestion.py's _attach_canonical_identity()
   resolves identity for "purchase" vouchers — supplier-side — through
   the exact same store and the exact same canonical_customer_id concept
   as "sales" — confirmed by reading that file; "customer_identity" is a
   historical name, not a customer-only boundary). Reuses the EXISTING
   canonical_customer_id as the token's own identity. Deliberately NOT
   the same conservative tiers agent_core.customer_identity.matcher.
   match_customer() uses for identity MERGES (which must never auto-merge
   on a fuzzy guess) — a masking false positive just costs a token in the
   outgoing text, so this matches more aggressively than that (a casual
   reference like "reliance wala" still masks against "Reliance
   Industries Ltd") and NEVER writes anything back to the identity store
   itself.

   False-match fix (owner request, 2026-11-26) — a single word is only
   ever matched SOLO when it is (a) not one of the explicit
   _SOLO_BLOCKED_BUSINESS_WORDS (generic business vocabulary — real
   companies legitimately use "products"/"steel"/"engineering" etc. in
   their names, but the bare word must never BE the match), (b) at least
   MIN_DISTINCTIVE_SOLO_TOKEN_LENGTH characters, and (c) distinctive —
   appears in exactly ONE real candidate's name across the whole store.
   Live reproduction found two real false matches from skipping this
   check: the common word "products" (shared by 13+ real customer names)
   matched whichever one happened first in iteration order, and the bare
   word "permaweld" — OUR OWN company name — matched a bogus
   "Permaweld Mumbai A/c" record (one of our own bank/cash ledgers,
   wrongly present in the identity store as if it were a customer).
   Permaweld is additionally excluded at the CANDIDATE level (never
   loaded as a maskable "customer" at all, regardless of wording) and at
   the WORD level (_OWN_COMPANY_WORDS) — belt and suspenders, since
   masking our own name as a customer is categorically wrong, not just
   usually-wrong-when-ambiguous like the other business words.
   A word that fails the solo check can still match as half of a
   BIGRAM — two CONSECUTIVE words lifted directly from that candidate's
   own real name/alias (never two unrelated words that merely appear
   near each other in the outgoing text) — so "metal products" or
   "reliance industries" still mask correctly even though "products" and
   "industries" alone never do.

2. Person-name masking (mask_person_names) — three sources, all producing
   PERSON_xxx tokens: (a) every real person's name from users.json's
   `people` records (the multi-person-accounts feature — md/desk1-4's own
   real people) and from any dict KEY recognized as a contact-person field
   (visit_tracker.py's own "Contact Person" column, matched by key name
   since that cell's VALUE is a bare name with no title prefix); (b) a
   title/salutation heuristic (Mr/Mrs/Ms/Shri/Smt/Dr/Attn/Attention/Kind
   attention/Contact/Contact person, followed by 1-3 capitalized words).

3. Regex-based PII masking: emails, phone numbers, GSTIN, PAN, IFSC
   codes. Each category gets its own per-conversation (or per-call, for
   Path B) token counter — these have no stable real-world identity to
   reuse across calls, unlike a customer's canonical_customer_id.

4. Best-effort bank account number masking: a long digit run is ONLY
   masked when it appears near an account-related keyword ("a/c",
   "account", "acct", "bank") — a bare long digit run alone is
   indistinguishable from a quantity/PO number/phone variant, so this
   is deliberately conservative rather than mass-masking ordinary
   business numbers.

HONEST LIMITATION (stated here, not hidden): mechanism 2(b)'s title
heuristic only catches a name that follows one of the listed
salutations/keywords. A standalone human name with NO such signal and
NOT already a known person (e.g. a brand-new contact mentioned by first
name only, mid-sentence, with nothing marking it as a name) will not be
caught — there is no NER model or similar dependency anywhere in this
codebase (confirmed by the 2026-11-25 audit) to detect that reliably,
and a broader regex/keyword heuristic would produce far more false
positives than it's worth.

Fail-safe (assert_fully_masked / scan_payload_for_leaks): re-scans the
ABOUT-TO-BE-SENT text/payload for any of the same regex-shaped PII
patterns, or any EXACT known customer/supplier/person name, not already
inside a token — if one is found, raises MaskingGuardError. Error
messages here NEVER include the actual matched value — only the
category/field path — per the explicit "never log real values" rule;
the caller must treat this as "block the API call, do not send," never
retry silently.
"""
from __future__ import annotations

import json
import os
import re
import threading
import weakref
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path as _Path
from typing import Any, Callable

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


class MaskingSecretNotConfiguredError(MaskingGuardError):
    """Owner request, 2026-11-25 (token-security fix) — raised by
    _require_token_secret() when MASKING_TOKEN_SECRET is not set.
    Deliberately a MaskingGuardError subclass: it is caught by the exact
    same whole-turn/whole-call fail-safes that already catch a masking
    leak (service.py's _apply_input_masking, rfq_agent.py's
    extract_rfq_text, mask_tool_result_or_withhold's per-result
    withhold) — a missing secret fails CLOSED (blocks the call) rather
    than silently falling back to an insecure unsalted hash. The
    message carries no real value, only the missing-config fact, so it
    is safe to surface as-is in a blocked-call reason."""


def _require_token_secret() -> bytes:
    """canonical_customer_id (agent_core/customer_identity/service.py's
    _new_canonical_id()) is itself an unsalted sha256(name) — anyone who
    can guess a candidate name can recompute the same id and, with the
    OLD plain-sha256 _customer_token() below, the same CUST_xxx token,
    confirming their guess. HMAC-SHA256 keyed by this server-only secret
    makes that infeasible without the secret, even though
    canonical_customer_id's own derivation is unchanged (migrating the
    956 existing stored records is a separate, not-yet-scoped project)."""
    secret = os.getenv("MASKING_TOKEN_SECRET")
    if not secret or not secret.strip():
        raise MaskingSecretNotConfiguredError(
            "MASKING_TOKEN_SECRET is not set — refusing to compute a masking token without it."
        )
    return secret.strip().encode("utf-8")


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
# Owner request, 2026-11-25 (token-security fix 1b) — the exact shape
# agent_core/customer_identity/service.py's _new_canonical_id() produces
# ("cust_" + 16 hex chars). A defense-in-depth backstop for
# assert_fully_masked(): even if some call site's canonical_customer_id
# ever reaches mask_value() under a key name _ID_FIELD_KEY_HINTS does not
# yet recognize, a raw id in this exact shape still gets caught here and
# blocks the send, rather than silently leaking a name-derived id.
_CANONICAL_ID_RE = re.compile(r"\bcust_[0-9a-f]{16}\b", re.IGNORECASE)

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

# Pure legal/connective words — zero identifying value even PAIRED with
# another word ("Limited Products" tells you nothing) — so these never
# contribute to a token at all, solo or as half of a bigram. Owner's own
# explicit list, plus the pre-existing set this module already carried.
_PURE_CONNECTIVE_WORDS = {
    "ltd", "limited", "pvt", "private", "inc", "incorporated", "corp",
    "corporation", "co", "company", "llp", "llc", "india", "the", "and",
    "of", "pvt.", "ltd.",
}

# Owner request, 2026-11-26 (false-match fix) — "Permaweld" is OUR OWN
# company, never a customer to mask under any circumstance. Same
# zero-contribution treatment as the pure connective words above, PLUS a
# candidate-level filter in _load_customer_candidates() for defense in
# depth (so a bogus own-ledger record like "Permaweld Mumbai A/c" —
# found live in the real store — contributes nothing at all, not even
# its other words).
_OWN_COMPANY_WORDS = {"permaweld"}

_NEVER_MATCH_WORDS = _PURE_CONNECTIVE_WORDS | _OWN_COMPANY_WORDS

# Owner request, 2026-11-26 (false-match fix) — common business-sector/
# descriptor words. Real companies legitimately use these in their
# names, so a 2+ word match is still allowed (see _bigram_patterns()),
# but one of these must NEVER be the single, sole basis for a match —
# that was this module's real false-positive bug: "products" alone
# (shared by 13+ real customer names) matched whichever one happened to
# be first in iteration order for a question like "What products does
# Permaweld sell?".
_SOLO_BLOCKED_BUSINESS_WORDS = {
    "products", "steel", "industries", "services", "engineering",
    "works", "solutions", "systems", "traders", "enterprises", "metals",
    "power", "plant", "refinery", "group", "automotive", "technologies",
    "tech", "chemicals", "industrial", "international", "pharma",
    "universal", "auto", "motors", "energy", "textiles", "mills",
    "unit", "units",
    # Owner request, 2026-11-26 — found via a live leak-check against the
    # REAL production store (not hypothetical): each of these happens to
    # be "distinctive" (carried by exactly one current real customer)
    # TODAY, purely by luck of today's customer list, which is exactly
    # the scenario an explicit stopword list exists to guard against —
    # a common conversational/business word must stay safe even when
    # today's data makes it look momentarily unique.
    "sales", "division", "manager", "officer", "manufacturer",
    "manufacturing", "distributor", "distributors", "supplier",
    "suppliers", "contractor", "contractors", "consulting", "advisors",
    "advisory", "marketing", "research", "training", "testing",
    "security", "quality", "digital", "online", "smart", "water",
    "foods", "food", "vehicles", "truck", "government", "district",
    "station", "airport", "travel", "retail", "express", "point",
    "house", "complex", "estate", "world", "local", "south", "southern",
    "national", "standard", "project", "projects", "payment",
    "expenses", "current", "active", "connect",
    # Found live, 2026-12-15, running the MD's own twenty questions
    # against the real pipeline. There is a real customer named "ALLIED
    # SPARES", and "spares" is carried by exactly that one customer, so
    # it passed the distinctiveness check and matched SOLO. It then
    # matched inside a PRODUCT name - the stock item "VALVE SPARES - SEAL
    # BODY" went out as "VALVE <token> - SEAL BODY" and came back
    # unmasked as "VALVE ALLIED SPARES - SEAL BODY", a product name that
    # does not exist, printed to the owner in a contribution ranking. The
    # masker had renamed a product into a customer.
    #
    # That is worse than a missed mask: the figure is right, the name is
    # fiction, and the owner cannot find it in Tally. It also cannot be
    # fixed in the prompt, because the model never saw the real name.
    #
    # So the stopword list now also covers this catalogue's own product
    # vocabulary - every word below really appears in the Tally stock
    # item master (verified against it, not guessed). A customer whose
    # name genuinely contains one still masks through the BIGRAM path
    # ("allied spares"), which is exactly what that path is for.
    "spares", "valve", "valves", "trap", "traps", "steam", "packing",
    "seal", "seat", "gasket", "clamp", "flange", "float", "orifice",
    "body", "stud", "paint", "coating", "insulation", "connector",
    "connecter", "repair", "survey", "monitoring", "thermography",
    "pressure", "bimetal", "ball", "vent", "leak", "charges",
    # The rest of the COLLISION SET, derived rather than guessed: every
    # word of 5+ letters that appears BOTH in a real stock item name and
    # in a real customer name was listed (19 of them, 2026-12-15) and
    # each one judged individually. These are the generic technical and
    # service words among them - words that describe what a job IS, not
    # who anybody is.
    #
    # The second live corruption came from this set: "hydrocarbon" is
    # carried by the customer "Larsen & Toubro Limited-Hydrocarbon" AND
    # by the item "Carrying Out Inert Gases N2 & Hydrocarbon Leak
    # Survey", which went to the owner as "... N2 & Larsen & Toubro
    # Limited-Hydrocarbon Leak Survey".
    #
    # DELIBERATELY NOT BLOCKED, from that same collision list: "reliance"
    # and "digboi". Those are company and place identities that happen to
    # appear in a few item names ("PSV Survey - Reliance"), and blocking
    # them would weaken masking of the thing it exists to protect.
    # Blocking a word here only bars it from matching ALONE; the
    # customers above still mask through their full name or a bigram from
    # it ("larsen toubro", "toubro limited"), and "larsen"/"toubro"
    # remain solo-eligible in their own right.
    "hydrocarbon", "audit", "condition", "control", "glass",
    "inspection", "spring", "thermal", "ultrasound", "maintenance",
}

# Tunable, named (owner's explicit request) rather than a bare literal
# buried in the regex/filter logic below. A customer/supplier name word
# shorter than this is too likely to collide with ordinary prose to mask
# safely (e.g. masking on a 2-3 letter word would false-positive
# constantly). Applies to BOTH solo and bigram-participant eligibility.
MIN_SIGNIFICANT_TOKEN_LENGTH = 4

# Owner request, 2026-11-26 (false-match fix) — a word may only match
# SOLO (with no second word from the same name alongside it) when it is
# at least this long AND distinctive (see _word_candidate_counts()).
# Deliberately longer than MIN_SIGNIFICANT_TOKEN_LENGTH: a 4-letter word
# standing completely alone as "the" match is riskier than a 4-letter
# word that's merely ONE half of a 2-word bigram.
MIN_DISTINCTIVE_SOLO_TOKEN_LENGTH = 5


# PermaBot accuracy fix, 2026-12-06 — see _full_name_pattern() for why
# this floor exists. 4 alphanumeric characters is the same bar
# MIN_SIGNIFICANT_TOKEN_LENGTH already sets for a single word.
_MIN_FULL_NAME_ALNUM_CHARS = 4

# PermaBot accuracy fix, 2026-12-06 — ordinary question vocabulary that
# must NEVER be the sole basis for a customer match, no matter how
# "distinctive" today's customer list happens to make it. This closed the
# worst real failure found in the 8-question diagnosis: the bare English
# word "product" in "Which company buys the most product?" solo-matched a
# real customer whose name contains "PRODUCT", so the question Claude
# actually received read "which company buys the most <that customer>" —
# an unanswerable question, and the reason that question (and the Hinglish
# "mera kaun sa product sabse zyada bika") came back as a confused
# clarification request instead of an answer.
#
# Two structural reasons this is a list and not a cleverer heuristic:
# there is no dictionary or NER dependency anywhere in this codebase (see
# this module's own HONEST LIMITATION note), and a word that fails the
# solo bar still masks correctly as half of a bigram, so the cost of
# listing a word here is only "it needs its neighbour too", never a leak.
_SOLO_BLOCKED_QUESTION_WORDS = {
    # English business-question vocabulary.
    "product", "customer", "customers", "client", "clients", "company",
    "companies", "buyer", "buyers", "seller", "vendor", "vendors",
    "order", "orders", "invoice", "invoices", "quotation", "quotations",
    "bill", "bills", "price", "prices", "rate", "rates", "amount",
    "amounts", "value", "total", "totals", "stock", "quantity", "month",
    "months", "year", "years", "week", "date", "dates", "period",
    "purchase", "purchases", "outstanding", "overdue", "payment",
    "receipt", "receipts", "profit", "margin", "revenue", "turnover",
    "most", "best", "worst", "highest", "lowest", "biggest", "largest",
    "trend", "trends", "growth", "report", "reports", "summary",
    "detail", "details", "list", "compare", "comparison", "breakdown",
    "pending", "balance", "credit", "debit", "cash", "bank", "tally",
    "item", "items", "goods", "unit", "units", "piece", "pieces",
    "account", "accounts", "ledger", "ledgers", "voucher", "vouchers",
    "sale", "sold", "bought", "buys", "which", "what", "whom", "whose",
    "when", "where", "last", "first", "next", "this", "that", "these",
    "those", "from", "with", "about", "much", "many", "give", "show",
    "tell", "please", "thanks", "name", "names", "number", "numbers",
    # Romanised Hindi/Hinglish question vocabulary — the owner's own
    # phrasing in the diagnosis set ("mera kaun sa product sabse zyada
    # bika aur kis customer ne liya", "kisne sabse zyada outstanding
    # rakha hai").
    "mera", "meri", "hamara", "hamari", "aapka", "kaun", "kaunsa",
    "kaunsi", "kisne", "kiska", "kiski", "kitna", "kitni", "kitne",
    "sabse", "zyada", "jyada", "kaam", "kama", "bika", "bikta", "becha",
    "liya", "diya", "rakha", "rakhi", "bata", "batao", "dikha",
    "dikhao", "chahiye", "karo", "kare", "karna", "nahi", "haan",
    "abhi", "pichle", "agle", "saal", "mahina", "mahine", "din",
    "paisa", "paise", "rupaye", "rupees", "wala", "wali", "walon",
    "hai", "tha", "thi", "the", "hain", "kyun", "kyon", "kaise",
}


def _is_own_company_text(text: str) -> bool:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return any(w in _OWN_COMPANY_WORDS for w in words)


def _solo_blocked(word: str) -> bool:
    """PermaBot accuracy fix, 2026-12-06 — the single "may this word be
    the ONLY basis for a customer match" decision, in one place.

    Three sources, in order of how they were each found:
      (a) the pre-existing explicit business/sector list;
      (b) ordinary question vocabulary (_SOLO_BLOCKED_QUESTION_WORDS);
      (c) a SINGULAR/PLURAL sibling of either list — the "product" vs.
          "products" hole that actually caused the live failure: the list
          already blocked "products", so "product" looked distinctive and
          matched. Checking the naive -s sibling both ways closes that
          whole class rather than one word of it.
    Plus (d) our OWN product vocabulary — see _own_product_words()."""
    if word in _SOLO_BLOCKED_BUSINESS_WORDS or word in _SOLO_BLOCKED_QUESTION_WORDS:
        return True
    siblings = {f"{word}s", f"{word}es"}
    if word.endswith("s"):
        siblings.add(word[:-1])
    if word.endswith("es"):
        siblings.add(word[:-2])
    if siblings & (_SOLO_BLOCKED_BUSINESS_WORDS | _SOLO_BLOCKED_QUESTION_WORDS):
        return True
    return word in _own_product_words()


_OWN_PRODUCT_WORDS_CACHE: set[str] | None = None
_OWN_PRODUCT_WORDS_LOCK = threading.Lock()


def _own_product_words() -> set[str]:
    """PermaBot accuracy fix, 2026-12-06 — every significant word in OUR
    OWN product-FAMILY vocabulary (Tally's real stock-GROUP names, read
    from the already-built analytics store), so a question about one of
    our own product families can never be rewritten into a question
    about a customer who happens to share that word.

    This was the second half of the live failure: "Omega Magna sales
    year-wise" had "Omega" solo-matched to a real customer ledger named
    "OMEGA COOLING SOLUTIONS", so Claude received "<that customer> Magna
    sales year-wise" and spent the turn asking which customer was meant.
    The same mechanism also mislabelled a product_group breakdown's own
    rows in the live answer.

    Deliberately stock GROUPS only, NOT individual stock-item names —
    confirmed live against the real store, item names in this business
    genuinely embed customer names ("PSV Survey - Reliance", "PSV, AL,
    IS - IOCL Digboi", "PSV, ST, AL Survey - BPCL Kochi"), so taking
    item-name words would import real customer names into a
    never-solo-match set and weaken masking — the exact opposite of the
    intent. Group names ("OMEGA", "MAGNA", "VELPLEX", "Finalloy", "TLV
    Traps", ...) are product families we name ourselves and carry no
    customer identity.

    Read-only, cached for the process (the product vocabulary changes on
    a sync, not per request), and fails OPEN to an empty set — an
    unavailable analytics store must never block masking, it only means
    this extra protection is not in force for that call. A word here is
    only barred from matching SOLO; it still masks as half of a bigram
    or as part of a full name, so excluding one can never leak a real
    name on its own."""
    global _OWN_PRODUCT_WORDS_CACHE
    if _OWN_PRODUCT_WORDS_CACHE is not None:
        return _OWN_PRODUCT_WORDS_CACHE
    with _OWN_PRODUCT_WORDS_LOCK:
        if _OWN_PRODUCT_WORDS_CACHE is not None:
            return _OWN_PRODUCT_WORDS_CACHE
        words: set[str] = set()
        try:
            from agent_core.analytics_store.build import get_connection

            con = get_connection()
            try:
                existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
                for table in ("stock_item_current", "stock_item_master"):
                    if table not in existing:
                        continue
                    rows = con.execute(f'SELECT DISTINCT parent FROM "{table}" WHERE parent IS NOT NULL').fetchall()
                    for (group_name,) in rows:
                        for word in re.findall(r"[a-z0-9]+", str(group_name or "").lower()):
                            if len(word) >= MIN_SIGNIFICANT_TOKEN_LENGTH:
                                words.add(word)
            finally:
                con.close()
        except Exception:  # noqa: BLE001 — fails open; see docstring
            words = set()
        _OWN_PRODUCT_WORDS_CACHE = words
        return _OWN_PRODUCT_WORDS_CACHE


def reset_own_product_words_cache() -> None:
    """Test hook only — lets a test point DEFAULT_DB_PATH at a fixture
    store and get a fresh read instead of this process's cached set."""
    global _OWN_PRODUCT_WORDS_CACHE
    with _OWN_PRODUCT_WORDS_LOCK:
        _OWN_PRODUCT_WORDS_CACHE = None


def _significant_tokens(normalized_name: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", normalized_name.lower())
    return {w for w in words if len(w) >= MIN_SIGNIFICANT_TOKEN_LENGTH and w not in _NEVER_MATCH_WORDS}


def _has_usable_full_name(name: str | None) -> bool:
    """Whether this name has enough real alphanumeric content to be
    matched as a complete word sequence — the same bar
    _full_name_pattern()/_build_customer_name_index() apply, as a cheap
    boolean with no regex compilation (this runs once per candidate per
    index rebuild)."""
    words = _WORD_RE.findall((name or "").lower())
    return bool(words) and sum(len(w) for w in words) >= _MIN_FULL_NAME_ALNUM_CHARS


@dataclass
class CustomerCandidate:
    canonical_customer_id: str
    display_name: str
    tokens: set[str]
    full_names: list[str]  # normalized_customer_name + every alias, full word sequence


def _load_customer_candidates(store: Any) -> list[CustomerCandidate]:
    candidates: list[CustomerCandidate] = []
    for record in store.list_customers():
        # False-match fix, 2026-11-26 — never load OUR OWN company as a
        # maskable "customer", regardless of which of its words a real
        # record happens to carry (see _OWN_COMPANY_WORDS).
        if _is_own_company_text(record.display_name) or _is_own_company_text(record.normalized_customer_name):
            continue
        if any(_is_own_company_text(alias) for alias in record.aliases):
            continue
        tokens = _significant_tokens(record.normalized_customer_name)
        # PermaBot accuracy fix, 2026-12-06 — display_name (the first raw
        # name ever seen for this canonical customer) was NOT a full-name
        # pattern source, only normalized_customer_name and the aliases
        # were. But display_name is the exact string that appears in every
        # tool result (query_metric's own _resolve_customer_display_names()
        # substitutes it, and it is what assert_no_known_sensitive_name()
        # checks against), so a name whose normalized form differs from
        # its display form could never be masked yet always tripped the
        # outbound guard — a guaranteed withheld tool result. Added as a
        # full-name source only; it contributes no solo/bigram tokens of
        # its own beyond what the normalized name already provides.
        full_names = [record.normalized_customer_name, record.display_name]
        for alias in record.aliases:
            tokens |= _significant_tokens(alias)
            full_names.append(alias)
        # PermaBot accuracy fix, 2026-12-06 — a candidate used to be
        # dropped entirely unless it had at least one SIGNIFICANT word
        # (>= 4 chars, not a connective). Confirmed live, that silently
        # excluded real customers built only from short words plus
        # connectives — "TLV PTE LTD" (tlv/pte are 3 chars, "ltd" is a
        # connective) was never maskable at all, yet its display name
        # still tripped the outbound guard, withholding the whole tool
        # result. Such a record is now kept for its FULL-NAME pattern
        # alone (which has its own _MIN_FULL_NAME_ALNUM_CHARS floor and
        # requires the complete name, so it cannot false-positive on a
        # single short word).
        if tokens or any(_has_usable_full_name(n) for n in full_names):
            candidates.append(CustomerCandidate(record.canonical_customer_id, record.display_name, tokens, full_names))
    return candidates


def _word_candidate_counts(candidates: list[CustomerCandidate]) -> dict[str, int]:
    """How many DISTINCT candidates contain each significant word —
    the basis for the "is this word distinctive" half of the false-
    match fix (owner request, 2026-11-26). A word shared by 2+ real
    customers (e.g. "reliance" across several real Reliance-group
    branches, or "metal" across many unrelated metal companies) is not
    safe to match SOLO — find_customer_name_spans() then falls back to
    requiring a bigram instead."""
    counts: dict[str, int] = {}
    for candidate in candidates:
        for word in candidate.tokens:
            counts[word] = counts.get(word, 0) + 1
    return counts


def _bigram_patterns(full_name: str) -> list[re.Pattern]:
    """Owner request, 2026-11-26 (false-match fix) — one pattern per
    CONSECUTIVE word pair lifted directly from this candidate's own
    real name/alias text (never two unrelated words that merely appear
    near each other in the outgoing text — each pattern is anchored to
    THIS specific candidate's own word sequence). Used so a word that
    fails the solo-match bar (_SOLO_BLOCKED_BUSINESS_WORDS, or simply
    ambiguous — shared by 2+ real customers) still masks correctly when
    it appears together with its neighboring word, e.g. "metal
    products" or "reliance industries". Both words must still clear the
    base significance bar — neither a pure connective/own-company word
    nor shorter than MIN_SIGNIFICANT_TOKEN_LENGTH — so "Limited
    Products" or "Permaweld Mumbai" (zero identifying value either way)
    never becomes a pattern."""
    words = re.findall(r"[a-z0-9]+", full_name.lower())
    patterns: list[re.Pattern] = []
    for first, second in zip(words, words[1:]):
        if (
            len(first) >= MIN_SIGNIFICANT_TOKEN_LENGTH
            and len(second) >= MIN_SIGNIFICANT_TOKEN_LENGTH
            and first not in _NEVER_MATCH_WORDS
            and second not in _NEVER_MATCH_WORDS
        ):
            patterns.append(re.compile(rf"\b{re.escape(first)}\s+{re.escape(second)}\b", re.IGNORECASE))
    return patterns


def _full_name_pattern(name: str) -> re.Pattern | None:
    """Owner request, 2026-11-25 (Finding 1 fix) — a contiguous-word-
    sequence pattern for a customer's own full name/alias, generic words
    (industries/limited/...) included. Used so a name appearing in full
    (e.g. "Demo Customer 21") is masked as ONE complete token
    rather than leaving its trailing generic words as literal text right
    next to the token — which previously caused unmask_text() to
    duplicate them (the token's stored value is already the FULL name,
    so re-inserting it next to literal leftover words produced e.g.
    "Demo Customer 21 INDUSTRIES LIMITED"). Returns None for a
    name with no words at all (never matches anything, same as an empty
    tokens set already being excluded from candidates).

    PermaBot accuracy fix, 2026-12-06 — the word separator was `\\s+`
    (whitespace only), which cannot cross the punctuation real Tally
    ledger names actually contain. Confirmed live against the real
    identity store: every one of "ITC LIMITED - CHENNAI", "I O C L-
    GUJARAT", "BEML LTD - KGF", "SEG Automotive India Pvt. Ltd-Hassan",
    "Mr, SRINIVAS" and 8 others failed to mask for exactly this reason —
    their own words are separated by " - ", "- ", "." or ",". Every one
    of them then tripped assert_no_known_sensitive_name() (which matches
    the display name exactly, punctuation included) and the WHOLE tool
    result was withheld, which is why a plain "Top 5 customers this FY"
    answered "masking failed" instead of a ranking. Now joined with
    `[^0-9A-Za-z]+` so any run of non-alphanumeric characters between two
    of the name's own words matches. The `_MIN_FULL_NAME_ALNUM_CHARS`
    floor keeps a degenerately short name (e.g. a 2-character ledger
    code) from turning into a pattern loose enough to match ordinary
    prose."""
    words = re.findall(r"[a-z0-9]+", name.lower())
    if not words:
        return None
    if sum(len(w) for w in words) < _MIN_FULL_NAME_ALNUM_CHARS:
        return None
    return re.compile(r"\b" + r"[^0-9A-Za-z]+".join(re.escape(w) for w in words) + r"\b", re.IGNORECASE)


_WORD_RE = re.compile(r"[0-9A-Za-z]+")

# PermaBot accuracy fix, 2026-12-06 — a hard ceiling on how many words a
# full-name match may span. The longest real display name in the store is
# well under this; the ceiling only bounds the per-position window scan
# below so a pathologically long name can never make matching quadratic.
_MAX_FULL_NAME_WORDS = 12


@dataclass(frozen=True)
class _CustomerNameIndex:
    """PermaBot accuracy/latency fix, 2026-12-06 — the SAME three
    matching mechanisms find_customer_name_spans() has always had (solo
    distinctive word / candidate-own bigram / candidate-own full name),
    precomputed once as word-keyed dictionaries instead of re-compiled as
    thousands of individual regexes on every single call.

    Why this had to change: the regex form compiled and ran one pattern
    per (candidate x token) and per (candidate x name x word-pair) — with
    the real store's ~700 candidates that is several thousand full-text
    scans per string, and masking a tool result walks every string leaf.
    Measured live on a real `query_metric(dimension="customer")` result
    (~200 rows): over two minutes for one tool result, which is the real
    reason the live diagnosis saw a 104-second turn for "Top 5 customers
    this FY". With this index the same payload masks in well under a
    second.

    Semantics are deliberately preserved, not redesigned: every mechanism
    here matches a sequence of the candidate's OWN consecutive words
    against a sequence of consecutive words in the text, which is exactly
    what the `\\b...[^0-9A-Za-z]+...\\b` patterns expressed. The one
    intentional widening is that a bigram now also matches across
    punctuation (it previously required literal whitespace) — the same
    widening _full_name_pattern() needed for real ledger names like
    "Pvt. Ltd-Hassan", and it can only ever cause MORE masking, never
    less."""

    solo: dict[str, tuple[str, str]]
    bigram: dict[tuple[str, str], tuple[str, str]]
    full: dict[tuple[str, ...], tuple[str, str]]
    max_full_words: int


def _build_customer_name_index(candidates: list[CustomerCandidate]) -> _CustomerNameIndex:
    word_counts = _word_candidate_counts(candidates)
    solo: dict[str, tuple[str, str]] = {}
    bigram: dict[tuple[str, str], tuple[str, str]] = {}
    full: dict[tuple[str, ...], tuple[str, str]] = {}
    max_full_words = 0

    for candidate in candidates:
        identity = (candidate.canonical_customer_id, candidate.display_name)
        for token in candidate.tokens:
            if _solo_blocked(token):
                continue
            if len(token) < MIN_DISTINCTIVE_SOLO_TOKEN_LENGTH:
                continue
            if word_counts.get(token, 0) != 1:
                continue
            solo[token] = identity
        for name in candidate.full_names:
            words = _WORD_RE.findall((name or "").lower())
            if not words:
                continue
            for first, second in zip(words, words[1:]):
                if (
                    len(first) >= MIN_SIGNIFICANT_TOKEN_LENGTH
                    and len(second) >= MIN_SIGNIFICANT_TOKEN_LENGTH
                    and first not in _NEVER_MATCH_WORDS
                    and second not in _NEVER_MATCH_WORDS
                ):
                    # First writer wins, matching the pre-existing
                    # iteration-order behavior for an ambiguous bigram.
                    bigram.setdefault((first, second), identity)
            if sum(len(w) for w in words) < _MIN_FULL_NAME_ALNUM_CHARS:
                continue
            if len(words) > _MAX_FULL_NAME_WORDS:
                words = words[:_MAX_FULL_NAME_WORDS]
            full.setdefault(tuple(words), identity)
            max_full_words = max(max_full_words, len(words))

    return _CustomerNameIndex(solo=solo, bigram=bigram, full=full, max_full_words=max_full_words)


# Keyed by the store OBJECT, via a weak-key map — deliberately NOT by
# id(store). CPython reuses an id after the original object is collected,
# so an id-keyed cache could hand a freshly-built store another store's
# index whenever both happened to have the same record count (reproduced
# immediately by the existing isolated-store tests, each of which builds
# its own short-lived store). A weak-key map keys on real object identity
# for as long as that object is alive and drops the entry when it is
# collected, so a stale hit is structurally impossible.
_NAME_INDEX_CACHE: "weakref.WeakKeyDictionary[Any, tuple[int, _CustomerNameIndex]]" = weakref.WeakKeyDictionary()
_NAME_INDEX_LOCK = threading.Lock()


def _customer_name_index(store: Any) -> _CustomerNameIndex:
    """Cached per identity-store instance, invalidated on the store's own
    record count changing (a new canonical customer is the only thing
    that can change what this index matches). Cheap to validate — the
    store keeps its records in memory after its first load — and never
    stale in a way that could LEAK a name: a brand-new customer added
    mid-process is still caught by the outbound
    assert_no_known_sensitive_name() guard, which reads the store
    directly. A store object that cannot be weak-referenced simply never
    caches (correct, just slower)."""
    try:
        records = store.list_customers()
    except Exception:  # noqa: BLE001 — an unreadable store means "nothing to mask", same as before
        return _CustomerNameIndex({}, {}, {}, 0)
    signature = len(records)
    try:
        with _NAME_INDEX_LOCK:
            cached = _NAME_INDEX_CACHE.get(store)
        if cached is not None and cached[0] == signature:
            return cached[1]
    except TypeError:  # not weak-referenceable / not hashable
        return _build_customer_name_index(_load_customer_candidates(store))
    index = _build_customer_name_index(_load_customer_candidates(store))
    try:
        with _NAME_INDEX_LOCK:
            _NAME_INDEX_CACHE[store] = (signature, index)
    except TypeError:
        pass
    return index


def reset_customer_name_index_cache() -> None:
    """Test hook — a test that mutates an isolated store in place (same
    object, same record count, different names) can force a rebuild."""
    with _NAME_INDEX_LOCK:
        _NAME_INDEX_CACHE.clear()


def find_customer_name_spans(text: str, store: Any) -> list[tuple[int, int, str, str]]:
    """Returns (start, end, canonical_customer_id, display_name) for every
    match of a real customer's name in `text` — deliberately looser than
    the identity system's own merge-safety tiers (see module docstring)
    — via three mechanisms, longest/earliest-wins where they overlap:
    (1) the customer's own complete name/alias appearing as a contiguous
    word sequence (Finding 1 fix); (2) a BIGRAM — two consecutive words
    lifted from that SAME candidate's own name/alias; (3) a SOLO
    significant word, only when it is distinctive (exactly one real
    candidate carries it) and not blocked by _solo_blocked() (the
    false-match fixes, 2026-11-26 and 2026-12-06 — see module docstring).
    Never touches the identity store — read-only, masking-only.

    Implemented as one left-to-right pass over the text's own words
    against a cached word index (see _CustomerNameIndex) rather than
    thousands of per-candidate regex scans."""
    if not text:
        return []
    index = _customer_name_index(store)
    if not (index.solo or index.bigram or index.full):
        return []

    words = [(m.group(0).lower(), m.start(), m.end()) for m in _WORD_RE.finditer(text)]
    if not words:
        return []

    accepted: list[tuple[int, int, str, str]] = []
    i = 0
    total = len(words)
    while i < total:
        matched_len = 0
        identity: tuple[str, str] | None = None

        # (1) Longest full-name window first — the longest match at this
        # position always wins, same as the old sort-by-(start, -length).
        upper = min(index.max_full_words, total - i)
        for length in range(upper, 1, -1):
            window = tuple(w[0] for w in words[i : i + length])
            found = index.full.get(window)
            if found is not None:
                matched_len, identity = length, found
                break

        # (2) A single-word full name (e.g. a one-word company name).
        if identity is None and index.full.get((words[i][0],)) is not None:
            matched_len, identity = 1, index.full[(words[i][0],)]

        # (3) Bigram, then (4) solo.
        if identity is None and i + 1 < total:
            found = index.bigram.get((words[i][0], words[i + 1][0]))
            if found is not None:
                matched_len, identity = 2, found
        if identity is None:
            found = index.solo.get(words[i][0])
            if found is not None:
                matched_len, identity = 1, found

        if identity is None:
            i += 1
            continue
        start = words[i][1]
        end = words[i + matched_len - 1][2]
        accepted.append((start, end, identity[0], identity[1]))
        i += matched_len
    return accepted


def _customer_token(canonical_customer_id: str) -> str:
    """Stable across calls — derived from the real canonical_customer_id,
    never a fresh counter, so the SAME real customer/supplier always maps
    to the SAME token in every call, and in every turn of a conversation.

    Owner request, 2026-11-25 (token-security fix) — HMAC-SHA256 keyed by
    MASKING_TOKEN_SECRET (_require_token_secret(), fails closed when
    unset) rather than a plain hash: canonical_customer_id is itself an
    unsalted sha256(name), so a plain hash here would let anyone who can
    guess a candidate name recompute the same token offline and confirm
    their guess. Raises MaskingSecretNotConfiguredError (a
    MaskingGuardError) when the secret is missing — every caller already
    treats that as "block this call", never "send anyway"."""
    import hashlib
    import hmac

    digest = hmac.new(_require_token_secret(), canonical_customer_id.encode("utf-8"), hashlib.sha256).hexdigest()[:6].upper()
    return f"CUST_{digest}"


# ---------------------------------------------------------------------------
# Person-name masking
# ---------------------------------------------------------------------------

_USERS_JSON_PATH = _Path(__file__).resolve().parents[2] / "users.json"


def load_known_person_names(users_json_path: _Path | str | None = None) -> set[str]:
    """Every real person's name from users.json's `people` records (the
    multi-person-accounts feature — md/desk1-4's own real people).
    users.json is a plain JSON file at the repo root — read directly,
    no Node dependency. Returns normalized (lowercased, stripped) names.
    Best-effort: a missing/unreadable file yields an empty set, never an
    exception (the caller must still work if masking data is absent)."""
    path = _Path(users_json_path) if users_json_path is not None else _USERS_JSON_PATH
    try:
        with open(path, encoding="utf-8") as f:
            users = json.load(f)
    except (OSError, json.JSONDecodeError):
        return set()
    names: set[str] = set()
    if not isinstance(users, dict):
        return names
    for record in users.values():
        if not isinstance(record, dict):
            continue
        for person in record.get("people") or []:
            if not isinstance(person, dict):
                continue
            name = person.get("name")
            if isinstance(name, str) and name.strip():
                names.add(name.strip().lower())
    return names


# Dict KEYS (normalized: lowercased, whitespace/underscore collapsed to a
# single space) recognized as "this value is a bare person name" — a real
# field like visit_tracker.py's "Contact Person" column holds just a name
# with NO title/salutation prefix in the cell value itself, so content-
# pattern detection alone would miss it; the field's own name is the
# signal here.
_PERSON_FIELD_KEY_HINTS = {
    "contact person", "contactperson", "visited by", "visitedby",
    "salesperson", "sales person", "contact name", "contactname",
    "person name", "personname",
}


def _normalize_key(key: Any) -> str:
    return re.sub(r"[\s_]+", " ", str(key).strip().lower())


def is_person_field_key(key: Any) -> bool:
    return _normalize_key(key) in _PERSON_FIELD_KEY_HINTS


# Owner request, 2026-11-25 (token-security fix 1b) — dict KEYS whose
# value is a canonical_customer_id-shaped id (itself derived from the
# real name, see _require_token_secret()'s own docstring), confirmed by
# reading every real call site that reads/writes one (agent_core/llm/
# tools.py's tool schemas and results, conversation_context.py's own
# snapshot, customer_identity/service.py's review-candidate shape) —
# "canonical_customer_id" is the one name every real result/tool-arg
# actually uses; "candidate_canonical_id" is the one other name
# service.py's review-candidate shape uses for the same kind of id.
_ID_FIELD_KEY_HINTS = {"canonical customer id", "candidate canonical id"}


def is_canonical_id_field_key(key: Any) -> bool:
    return _normalize_key(key) in _ID_FIELD_KEY_HINTS


# Title/salutation heuristic — 1-3 capitalized words immediately after a
# known title/keyword. Deliberately scoped (see module docstring's HONEST
# LIMITATION) — this is not general name detection.
_TITLE_NAME_RE = re.compile(
    r"\b(?:Mr|Mrs|Ms|Shri|Smt|Dr|Attn|Attention|Kind\s+attention|Contact\s+person|Contact)\b\.?\s*:?\s*"
    r"([A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+){0,2})"
)


def find_person_name_spans(text: str, known_person_names: set[str]) -> list[tuple[int, int, str]]:
    """Returns (start, end, real_name) for every person-name match in
    `text` — a known real name (whole-word, case-insensitive) OR a
    title-heuristic match. Spans never overlap (earliest, longest wins),
    matching find_customer_name_spans()'s own convention."""
    raw_spans: list[tuple[int, int, str]] = []
    for name in known_person_names:
        if len(name) < MIN_SIGNIFICANT_TOKEN_LENGTH:
            continue
        for match in re.finditer(rf"\b{re.escape(name)}\b", text, re.IGNORECASE):
            raw_spans.append((match.start(), match.end(), match.group(0)))
    for match in _TITLE_NAME_RE.finditer(text):
        raw_spans.append((match.start(1), match.end(1), match.group(1)))

    if not raw_spans:
        return []
    raw_spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    accepted: list[tuple[int, int, str]] = []
    last_end = -1
    for start, end, real_name in raw_spans:
        if start >= last_end:
            accepted.append((start, end, real_name))
            last_end = end
    return accepted


# ---------------------------------------------------------------------------
# MaskingSession — the one shared engine behind both the one-shot
# mask_text()/unmask_text() (Path B) and the per-conversation payload
# masking (Path A). A session issues SEQUENTIAL, zero-padded tokens for
# person names and regex PII (PERSON_001, EMAIL_001, ...) — stable only
# WITHIN this one session/call, which is all that's required for those
# categories (no persistent real-world identity to reuse, unlike a
# customer). Customer/supplier tokens always go through _customer_token()
# instead (hash-derived from canonical_customer_id — stable across EVERY
# session/call for the SAME real party, a stronger guarantee than a
# per-session counter could give, and the one already relied on by Path
# B's own existing tests).
# ---------------------------------------------------------------------------


class MaskingSession:
    def __init__(self) -> None:
        self.token_map: dict[str, str] = {}  # token -> real value
        self._value_to_token: dict[tuple[str, str], str] = {}  # (category, lowercased real value) -> token
        self._counters: dict[str, int] = {}
        # Owner request, 2026-11-25 (token-security fix 1b) — token ->
        # REAL canonical_customer_id, separate from token_map (token ->
        # display name). A tool argument carrying this exact id field
        # back must resolve to the real id, never the display name (see
        # mask_canonical_customer_id()/unmask_value()'s key_hint branch).
        self._token_to_canonical_id: dict[str, str] = {}

    def _next_sequential_token(self, category: str) -> str:
        self._counters[category] = self._counters.get(category, 0) + 1
        return f"{category}_{self._counters[category]:03d}"

    def _token_for(self, category: str, real_value: str, stable_token: str | None = None) -> str:
        """`stable_token`, when given (customer/supplier), is used as-is
        — already globally stable, no per-session counter needed.
        Otherwise a new sequential token is issued the first time this
        exact (category, real_value) is seen in THIS session, and reused
        for every later occurrence."""
        key = (category, real_value.lower())
        if key in self._value_to_token:
            return self._value_to_token[key]
        token = stable_token or self._next_sequential_token(category)
        self._value_to_token[key] = token
        self.token_map[token] = real_value
        return token

    def token_for_known_customer(self, canonical_customer_id: str, display_name: str) -> str:
        """For a field that already carries a RESOLVED, verified
        canonical_customer_id (e.g. the system prompt's own "active
        customer" context note) — produces the exact same stable token
        mask_text()'s own fuzzy word-matching would eventually land on
        for this real customer, without relying on fuzzy matching at all
        (the id is already known, so there is nothing to detect)."""
        token = self._token_for("CUST", display_name, stable_token=_customer_token(canonical_customer_id))
        self._token_to_canonical_id[token] = canonical_customer_id
        return token

    def mask_canonical_customer_id(self, canonical_customer_id: str) -> str:
        """Owner request, 2026-11-25 (token-security fix 1b) —
        canonical_customer_id is itself derived from the real customer
        name (agent_core/customer_identity/service.py's
        _new_canonical_id()) and was previously sent to Claude in the
        clear everywhere it appeared (a separate exposure from the token
        a customer's NAME gets). Masked here to the SAME CUST_xxx token
        _customer_token()/token_for_known_customer() would produce for
        this id, and recorded in _token_to_canonical_id so a tool
        argument carrying this exact token back resolves to the REAL id
        locally (see unmask_value()'s key_hint branch) — never the
        display name, which would break the real tool call."""
        token = _customer_token(canonical_customer_id)
        self._token_to_canonical_id[token] = canonical_customer_id
        return token

    def mask_text(self, text: str, store: Any = None, known_person_names: set[str] | None = None) -> str:
        if store is None:
            from agent_core.customer_identity.store import get_customer_identity_store

            store = get_customer_identity_store()
        if known_person_names is None:
            known_person_names = load_known_person_names()

        result = text

        # 1. Customer/supplier names — longest/earliest spans first so a
        # replacement doesn't shift the positions of an edit still to come.
        customer_spans = find_customer_name_spans(result, store)
        for start, end, canonical_id, display_name in sorted(customer_spans, key=lambda s: s[0], reverse=True):
            token = self._token_for("CUST", display_name, stable_token=_customer_token(canonical_id))
            result = result[:start] + token + result[end:]

        # 2. Person names — same longest/earliest, reverse-order approach.
        person_spans = find_person_name_spans(result, known_person_names)
        for start, end, real_name in sorted(person_spans, key=lambda s: s[0], reverse=True):
            token = self._token_for("PERSON", real_name)
            result = result[:start] + token + result[end:]

        # 3. Regex PII, most specific first.
        for category, pattern in _REGEX_CATEGORIES:
            def _replace(match: re.Match, _category: str = category) -> str:
                return self._token_for(_category, match.group(0))

            result = pattern.sub(_replace, result)

        # 4. Best-effort bank account number — only near an account keyword.
        result = self._mask_bank_accounts(result)

        return result

    def _mask_bank_accounts(self, text: str) -> str:
        keyword_positions = [m.end() for m in _ACCOUNT_KEYWORD_RE.finditer(text)]
        if not keyword_positions:
            return text

        def _maybe_replace(match: re.Match) -> str:
            near_keyword = any(0 <= match.start() - kw_end <= _ACCOUNT_CONTEXT_WINDOW for kw_end in keyword_positions)
            if not near_keyword:
                return match.group(0)
            return self._token_for("BANKACCT", match.group(0))

        return _LONG_DIGIT_RUN_RE.sub(_maybe_replace, text)

    def mask_value(self, value: Any, store: Any = None, known_person_names: set[str] | None = None, key_hint: Any = None) -> Any:
        """Masks ANY value found while recursively walking a tool
        payload — a dict's own value, a list element, or a bare string.
        `key_hint` (the dict key this value came from, if any) lets a
        structurally-known person field (e.g. "Contact Person") be
        masked WHOLESALE even when its value has no title prefix and
        isn't already a known name — and (token-security fix 1b) a
        canonical_customer_id-shaped field be masked to its own stable
        token via the id itself, never left in the clear."""
        if isinstance(value, str):
            if value and key_hint is not None and is_canonical_id_field_key(key_hint):
                return self.mask_canonical_customer_id(value)
            if value and key_hint is not None and is_person_field_key(key_hint):
                return self._token_for("PERSON", value)
            return self.mask_text(value, store=store, known_person_names=known_person_names)
        if isinstance(value, list):
            return [self.mask_value(v, store=store, known_person_names=known_person_names) for v in value]
        if isinstance(value, dict):
            return {k: self.mask_value(v, store=store, known_person_names=known_person_names, key_hint=k) for k, v in value.items()}
        return value  # numbers, bools, None — pass through unchanged

    def unmask_text(self, text: str | None) -> str | None:
        """Reverses masking on a value Claude returned. Tolerant of case
        and leading-zero variants (e.g. "cust_4f2a1b", "PERSON_3" both
        resolve to the real stored token's value) — the model is
        instructed to copy tokens exactly, but is not perfectly reliable
        about it. None passes through unchanged."""
        if text is None:
            return None
        if not self.token_map:
            return text

        def _replace(match: re.Match) -> str:
            category, suffix = match.group(1).upper(), match.group(2)
            candidates = [f"{category}_{suffix}"]
            if suffix.isdigit():
                candidates.append(f"{category}_{int(suffix):03d}")
                candidates.append(f"{category}_{suffix.lstrip('0') or '0'}")
            else:
                candidates.append(f"{category}_{suffix.upper()}")
            for candidate in candidates:
                if candidate in self.token_map:
                    return self.token_map[candidate]
            # Case-insensitive fallback across the whole map.
            lowered = match.group(0).lower()
            for token, real_value in self.token_map.items():
                if token.lower() == lowered:
                    return real_value
            return match.group(0)  # not a token we issued — leave as-is

        return _TOKEN_SHAPE_RE.sub(_replace, text)

    def unmask_value(self, value: Any, key_hint: Any = None) -> Any:
        """Reverses mask_value(). `key_hint` (token-security fix 1b)
        routes a canonical_customer_id-shaped field through
        _token_to_canonical_id instead of the general token_map — that
        field must resolve to the REAL id (what the real tool executor
        needs), never the display name unmask_text() would otherwise
        substitute for the same token found in ordinary prose."""
        if isinstance(value, str):
            if key_hint is not None and is_canonical_id_field_key(key_hint) and value in self._token_to_canonical_id:
                return self._token_to_canonical_id[value]
            return self.unmask_text(value)
        if isinstance(value, list):
            return [self.unmask_value(v) for v in value]
        if isinstance(value, dict):
            return {k: self.unmask_value(v, key_hint=k) for k, v in value.items()}
        return value


# Matches any of this module's own token shapes: CATEGORY_<alnum suffix>,
# where CATEGORY is one of the real prefixes this module ever issues —
# never a generic "any uppercase word with an underscore" pattern, which
# would risk mangling legitimate business text that happens to look
# similar.
_TOKEN_CATEGORIES = ("CUST", "PERSON", "EMAIL", "PHONE", "GSTIN", "PAN", "IFSC", "BANKACCT")
_TOKEN_SHAPE_RE = re.compile(rf"\b({'|'.join(_TOKEN_CATEGORIES)})_([0-9A-Fa-f]+)\b", re.IGNORECASE)


# ---------------------------------------------------------------------------
# Top-level mask / unmask
# ---------------------------------------------------------------------------


@dataclass
class MaskingResult:
    masked_text: str
    token_map: dict[str, str] = field(default_factory=dict)  # token -> real value


def mask_text(text: str, store: Any = None, known_person_names: set[str] | None = None) -> MaskingResult:
    """The one function Path B (extract_rfq_text()) runs before building
    an outgoing prompt. `store` and `known_person_names` are both
    injectable (tests pass an isolated temp store / a fixture name set —
    never the real users.json in a test, same isolation convention the
    store already follows); both default to the real source. A thin
    wrapper around a throwaway MaskingSession — the same engine Path A's
    per-conversation masking uses — so person-name masking (added
    2026-11-25) applies here too with no duplicated logic. Pre-existing
    signature/return shape unchanged: `store` was already a parameter,
    `known_person_names` is purely additive."""
    session = MaskingSession()
    masked_text = session.mask_text(text, store=store, known_person_names=known_person_names)
    return MaskingResult(masked_text=masked_text, token_map=session.token_map)


def unmask_text(text: str | None, token_map: dict[str, str]) -> str | None:
    """Reverses mask_text() on a value Claude returned. None passes
    through unchanged (several extract_rfq_text() fields are
    legitimately None when nothing was stated). Tolerant of case and
    leading-zero token variants, same as MaskingSession.unmask_text()
    (this is a thin wrapper around exactly that, for a caller that only
    has a plain token_map, not a live session)."""
    session = MaskingSession()
    session.token_map = dict(token_map)
    return session.unmask_text(text)


# ---------------------------------------------------------------------------
# Fail-safe outbound guard
# ---------------------------------------------------------------------------


def assert_fully_masked(masked_text: str, token_map: dict[str, str]) -> None:
    """Re-scans text that is ABOUT TO BE SENT for any sensitive-shaped
    pattern not already accounted for by a token. Raises
    MaskingGuardError if one is found — the caller must block the send,
    never catch this and send anyway. A token's OWN text (e.g.
    "CUST_4F2A1B") never matches these patterns, so a real token is
    never mistaken for a leak. Never includes the actual matched value in
    the raised message — category/reason only (owner's explicit "never
    log real values" rule)."""
    for category, pattern in _REGEX_CATEGORIES:
        if pattern.search(masked_text):
            raise MaskingGuardError(f"Unmasked {category}-shaped pattern survived masking.")
    if _CANONICAL_ID_RE.search(masked_text):
        raise MaskingGuardError("Unmasked canonical-customer-id-shaped value survived masking.")
    # A bank-account-shaped run near a keyword that somehow survived.
    keyword_positions = [m.end() for m in _ACCOUNT_KEYWORD_RE.finditer(masked_text)]
    for match in _LONG_DIGIT_RUN_RE.finditer(masked_text):
        if any(0 <= match.start() - kw_end <= _ACCOUNT_CONTEXT_WINDOW for kw_end in keyword_positions):
            raise MaskingGuardError("Unmasked bank-account-shaped number survived masking.")


def collect_known_sensitive_names(store: Any = None, known_person_names: set[str] | None = None) -> set[str]:
    """Every real customer/supplier display name + every real person
    name, lowercased — the exact-match list the richer outbound guard
    below checks a masked payload against. Separate from the regex
    detectors above (which catch a SHAPE, not a specific known value).
    Excludes OUR OWN company (_is_own_company_text()) — same reasoning
    as _load_customer_candidates()'s own filter: a bogus own-ledger
    record isn't a customer whose name is sensitive to US, so it must
    not be able to block an otherwise-fine send that happens to mention
    our own company."""
    if store is None:
        from agent_core.customer_identity.store import get_customer_identity_store

        store = get_customer_identity_store()
    if known_person_names is None:
        known_person_names = load_known_person_names()
    names = {
        record.display_name.lower()
        for record in store.list_customers()
        if record.display_name and not _is_own_company_text(record.display_name)
    }
    names |= {name.lower() for name in known_person_names if name}
    return names


_KNOWN_NAME_INDEX_CACHE: dict[frozenset, tuple[dict[tuple[str, ...], bool], int]] = {}
_KNOWN_NAME_INDEX_LOCK = threading.Lock()


def _known_name_index(known_names: set[str]) -> tuple[dict[tuple[str, ...], bool], int]:
    """PermaBot latency fix, 2026-12-06 — the same word-sequence index
    idea as _CustomerNameIndex, for the outbound exact-name guard. This
    guard previously ran one `re.search` per known name (~700 of them)
    against every string leaf of every tool result, which on a real
    by-customer result (~200 rows, each with a name) is ~140,000 regex
    searches for a single tool call. Cached on the frozen name set, which
    is itself already rebuilt per request by
    _apply_input_masking()/mask_tool_result_or_withhold()."""
    key = frozenset(known_names)
    with _KNOWN_NAME_INDEX_LOCK:
        cached = _KNOWN_NAME_INDEX_CACHE.get(key)
        if cached is not None:
            return cached
    index: dict[tuple[str, ...], bool] = {}
    max_words = 0
    for name in known_names:
        words = tuple(_WORD_RE.findall(name.lower()))
        if not words:
            continue
        # PermaBot accuracy fix, 2026-12-06 — the significance floor must
        # count ALPHANUMERIC characters, not the raw string length. It
        # previously counted punctuation and spaces, which let a name
        # like "L & T" (5 characters, 2 alphanumeric) into this guard —
        # and such a name is STRUCTURALLY unmaskable (every one of its
        # words is below MIN_SIGNIFICANT_TOKEN_LENGTH and its full name
        # is below _MIN_FULL_NAME_ALNUM_CHARS, so no candidate is even
        # loaded for it). The result was a guard that could never be
        # satisfied: confirmed live, four real "L & T ..." ledger rows
        # withheld an entire by-customer outstanding ranking, with no
        # masking step able to fix it. Counting alphanumerics keeps this
        # floor consistent with what the masker can actually mask. The
        # names this excludes today are 2-3 character abbreviations
        # ("l & t", "l&t", "rcf") which carry no PII shape of their own;
        # a longer name that CONTAINS one (e.g. "L & T SHIPBUILDING
        # LIMITED") is unaffected and still masked and guarded in full.
        if sum(len(w) for w in words) < _MIN_FULL_NAME_ALNUM_CHARS:
            continue
        index[words] = True
        max_words = max(max_words, len(words))
    result = (index, max_words)
    with _KNOWN_NAME_INDEX_LOCK:
        # Bounded so a long-lived process can never accumulate indexes
        # for every distinct name set it ever saw.
        if len(_KNOWN_NAME_INDEX_CACHE) > 8:
            _KNOWN_NAME_INDEX_CACHE.clear()
        _KNOWN_NAME_INDEX_CACHE[key] = result
    return result


def assert_no_known_sensitive_name(text: str, known_names: set[str]) -> None:
    """Part of the richer, owner-requested final guard: an EXACT
    (case-insensitive, whole-word/phrase) match against a real known
    customer/supplier/person name that somehow survived masking — e.g. a
    name this module's looser "significant word" matching did not catch
    in its full form. Raises MaskingGuardError (reason only, never the
    actual matched value) rather than letting the call proceed.

    "Whole-word/phrase" is matched on the text's own word sequence (see
    _known_name_index), which is strictly broader than the previous
    `\\b<name>\\b` regex: it now also catches a known name whose internal
    punctuation differs from the stored spelling ("ITC LIMITED-CHENNAI"
    vs "ITC LIMITED - CHENNAI"), so this guard cannot be slipped by a
    re-punctuated copy of a real name."""
    if not text or not known_names:
        return
    index, max_words = _known_name_index(known_names)
    if not index:
        return
    words = _WORD_RE.findall(text.lower())
    for i in range(len(words)):
        upper = min(max_words, len(words) - i)
        for length in range(1, upper + 1):
            if tuple(words[i : i + length]) in index:
                raise MaskingGuardError("A known real customer/supplier/person name survived masking.")


def assert_payload_fully_masked(payload: Any, known_names: set[str] | None = None) -> None:
    """The full outbound guard, applied to an entire tool-result payload
    (or any JSON-like structure) rather than one string — recurses into
    every dict/list, running BOTH assert_fully_masked()'s regex-shape
    check and (when `known_names` is given) assert_no_known_sensitive_
    name()'s exact-match check on every string leaf. Raises
    MaskingGuardError on the first problem found; the caller must block
    the send, never catch-and-send-anyway."""
    if isinstance(payload, str):
        assert_fully_masked(payload, {})
        if known_names:
            assert_no_known_sensitive_name(payload, known_names)
    elif isinstance(payload, list):
        for item in payload:
            assert_payload_fully_masked(item, known_names)
    elif isinstance(payload, dict):
        for value in payload.values():
            assert_payload_fully_masked(value, known_names)


# ---------------------------------------------------------------------------
# Per-conversation session store — owner request: "Token mapping stays
# local per conversation." Mirrors agent_core/llm/conversation_context.py's
# OWN in-memory, bounded, thread-locked singleton store convention
# exactly (same MAX_STORED_SESSIONS-style eviction of the oldest entry),
# so a long-running process never accumulates sessions unboundedly.
# NEVER persisted to disk — in-memory only, same as conversation_context.
# ---------------------------------------------------------------------------

MAX_STORED_MASKING_SESSIONS = 2000


class MaskingSessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, MaskingSession] = {}
        self._last_touched: dict[str, str] = {}

    def get_or_create(self, conversation_id: str) -> MaskingSession:
        with self._lock:
            session = self._sessions.get(conversation_id)
            if session is None:
                session = MaskingSession()
                self._sessions[conversation_id] = session
            self._last_touched[conversation_id] = datetime.now(timezone.utc).isoformat()
            if len(self._sessions) > MAX_STORED_MASKING_SESSIONS:
                oldest_first = sorted(self._last_touched.items(), key=lambda kv: kv[1])
                for key, _ in oldest_first[: len(self._sessions) - MAX_STORED_MASKING_SESSIONS]:
                    self._sessions.pop(key, None)
                    self._last_touched.pop(key, None)
            return session

    def reset(self) -> None:
        """Test/utility helper — same convention as every other
        agent_core store's own reset()."""
        self._sessions = {}
        self._last_touched = {}


_SESSION_STORE: MaskingSessionStore | None = None
_session_store_lock = threading.Lock()


def get_masking_session_store() -> MaskingSessionStore:
    global _SESSION_STORE
    if _SESSION_STORE is None:
        with _session_store_lock:
            if _SESSION_STORE is None:
                _SESSION_STORE = MaskingSessionStore()
    return _SESSION_STORE


# ---------------------------------------------------------------------------
# Streaming-safe unmasking — owner request: "Handle tokens split across
# stream chunks." A token (e.g. "CUST_4F2A1B") can arrive split across
# several text deltas as Claude generates it word-by-word/token-by-token.
# This buffers just enough trailing text that MIGHT be the start of a
# not-yet-complete token, emitting (already-unmasked) everything else
# immediately so the live/spoken experience stays responsive.
# ---------------------------------------------------------------------------

# The longest any real token shape could need as a "might still be
# growing" tail: the longest category name ("BANKACCT") + "_" + a
# generous digit/hex allowance.
_MAX_PARTIAL_TOKEN_TAIL = max(len(c) for c in _TOKEN_CATEGORIES) + 1 + 8

# A suffix that could still be the START of `CATEGORY_suffix` — any
# prefix of one of the real category names, optionally already followed
# by "_" and some alnum suffix-so-far.
_PARTIAL_TOKEN_TAIL_RE = re.compile(
    "(?:" + "|".join(re.escape(c[:i]) for c in _TOKEN_CATEGORIES for i in range(1, len(c) + 1)) + r")(?:_[0-9A-Za-z]*)?$"
)


class StreamingUnmasker:
    """Wraps a real on_text_delta callback: feed() it every raw delta as
    it arrives, and it forwards the safe-to-emit, already-unmasked text
    to the wrapped callback — holding back only the small trailing
    portion that might still be an incomplete token. Call flush() once
    at stream end to emit whatever remains."""

    def __init__(self, session: "MaskingSession", on_text_delta: Callable[[str], None]) -> None:
        self._session = session
        self._on_text_delta = on_text_delta
        self._buffer = ""

    def feed(self, delta: str) -> None:
        if not delta:
            return
        self._buffer += delta
        # Only the tail needs checking — a match is always anchored at
        # the very end ($), so searching a bounded window is equivalent
        # to searching the whole buffer but cheaper for a long buffer.
        window_start = max(0, len(self._buffer) - _MAX_PARTIAL_TOKEN_TAIL)
        match = _PARTIAL_TOKEN_TAIL_RE.search(self._buffer, window_start)
        hold_from = match.start() if match else len(self._buffer)
        safe_part, self._buffer = self._buffer[:hold_from], self._buffer[hold_from:]
        if safe_part:
            self._on_text_delta(self._session.unmask_text(safe_part) or "")

    def flush(self) -> None:
        if self._buffer:
            self._on_text_delta(self._session.unmask_text(self._buffer) or "")
            self._buffer = ""


# ---------------------------------------------------------------------------
# Tiered fail-safe — owner request: a masking failure on ONE tool result
# withholds only THAT result and lets the conversation continue; a
# masking failure on the user message/history/system prompt instead
# blocks the WHOLE turn (see agent_core/llm/service.py's own call site
# for that second tier — this module has no concept of "a whole turn").
# ---------------------------------------------------------------------------

WITHHELD_STATUS = "WITHHELD"
WITHHELD_REASON = "[withheld: masking failed]"


def mask_tool_result_or_withhold(
    payload: dict[str, Any],
    session: MaskingSession,
    store: Any = None,
    known_person_names: set[str] | None = None,
) -> dict[str, Any]:
    """Masks one tool's result payload for the SAME conversation's
    MaskingSession, then runs the full outbound guard against it. On
    ANY failure (a masking exception, or the guard detecting a residual
    leak), returns a fixed, non-leaking replacement payload INSTEAD of
    the real data — the caller must send this in place of the real
    result, never fall back to the unmasked original."""
    try:
        masked = session.mask_value(payload, store=store, known_person_names=known_person_names)
        known_names = collect_known_sensitive_names(store, known_person_names)
        assert_payload_fully_masked(masked, known_names=known_names)
        return masked
    except Exception:  # noqa: BLE001 — any masking failure must withhold, never raise into the chat loop
        return {"status": WITHHELD_STATUS, "reason": WITHHELD_REASON}


# ---------------------------------------------------------------------------
# Admin debug view — owner request: "md-only, a field on the existing
# admin/telemetry area, in-memory only, last 20 requests, shows the
# masked payload exactly as sent. Not saved to disk." Deliberately a
# SEPARATE store from agent_core/llm/telemetry.py's AiChatTelemetry —
# that module's own docstring explicitly promises "never a prompt... or
# any business data" (aggregate counts only); bolting a payload log onto
# it would quietly break that stated contract. This store's payloads are
# ALREADY masked by the time anything calls record() below (service.py
# is the one real caller) — it never receives or stores raw text.
# ---------------------------------------------------------------------------

MAX_STORED_DEBUG_PAYLOADS = 20


@dataclass
class MaskedPayloadDebugEntry:
    recorded_at: str
    channel: str
    system_prompt: str
    messages: list[dict[str, Any]]


class MaskedPayloadDebugLog:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: list[MaskedPayloadDebugEntry] = []

    def record(self, system_prompt: str, messages: list[dict[str, Any]], channel: str) -> None:
        with self._lock:
            self._entries.append(MaskedPayloadDebugEntry(
                recorded_at=datetime.now(timezone.utc).isoformat(),
                channel=channel,
                system_prompt=system_prompt,
                messages=messages,
            ))
            self._entries = self._entries[-MAX_STORED_DEBUG_PAYLOADS:]

    def list_recent(self) -> list[dict[str, Any]]:
        with self._lock:
            return [
                {"recorded_at": e.recorded_at, "channel": e.channel, "system_prompt": e.system_prompt, "messages": e.messages}
                for e in reversed(self._entries)
            ]

    def reset(self) -> None:
        """Test/utility helper — same convention as every other
        agent_core store's own reset()."""
        self._entries = []


_DEBUG_LOG: MaskedPayloadDebugLog | None = None
_debug_log_lock = threading.Lock()


def get_masked_payload_debug_log() -> MaskedPayloadDebugLog:
    global _DEBUG_LOG
    if _DEBUG_LOG is None:
        with _debug_log_lock:
            if _DEBUG_LOG is None:
                _DEBUG_LOG = MaskedPayloadDebugLog()
    return _DEBUG_LOG
