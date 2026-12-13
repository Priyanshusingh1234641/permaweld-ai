"""Canonical customer key — Phase 28.

Deliberately NOT a new identity system. This is the exact same
case/whitespace-normalized EXACT-match rule `fastapi_service/routers/
client.py::_exact_match()` already uses (Phase 12's Option E, reaffirmed
Phase 13/19) — packaged as a reusable, deterministic key so the customer
history / timeline / context modules in this phase can group records by
"the same normalized name" without introducing any new matching logic,
any fuzzy matching, or any invented identifier.

The key IS the normalized name itself (not a hash). This is a deliberate
choice for this phase: an opaque hash would remove the one property that
matters most while identity remains unsolved — a human (MD, or a future
engineer) can look at a customer_key and immediately see which real name it
came from, and immediately see when two records did NOT get the same key
because their source spelling differs (the same limitation this project's
customer identity already has, made visible rather than hidden behind a
hash).

UPDATED 2026-12-13 — the first bullet below USED to read "two different
spellings of the same real company get DIFFERENT keys (false negative —
safe, not a merge)". That is no longer true, and calling it "safe" turned
out to be wrong in a way worth recording: a voucher that fails to match
does not merely fail to merge, it ends up with no identity at all and
drops out of every customer-level answer. It cost 33% of sales vouchers
their identity. See the long comment above normalize_customer_name() for
the measurements and for exactly which spellings are now folded together.

Still unsafe, unchanged, and explicitly out of scope:
- ORTHOGRAPHIC variants of the same name now get the same key (case,
  punctuation, "&"/"and", and the Indian legal-form spellings
  LTD/LIMITED, PVT/PRIVATE/(P), CO/COMPANY, CORP/CORPORATION). Nothing
  else about matching changed.
- "Company A" and "Company A - Branch B" still get DIFFERENT keys
  (correct: they must never be silently merged without a reliable
  identifier proving they are the same legal/billing entity — Phase 13's
  own explicit finding, deliberately preserved).
- Abbreviations are still never expanded: "LTD-CHN" is not assumed to be
  Chennai, "SYSTEMS I PVT LTD" is not assumed to be India. Those remain
  human-review questions.
- No GST/phone/email/ledger-code identifier is used, because none is
  consistently available across sources today (Phase 13 audit; unchanged).
"""
from __future__ import annotations

import re


# ---------------------------------------------------------------------------
# Customer-identity mapping fix, 2026-12-13.
#
# THE BUG THIS FIXES. normalize_customer_name() was strip + casefold and
# nothing else, so "BHARAT PETROLEUM CORPORATION LTD." and "Bharat
# Petroleum Corporation Ltd.," (one trailing comma apart) were different
# customers. The matcher then scored them at 0.985 similarity — above its
# review threshold but below the bar for an automatic merge — and parked
# them in the review queue, where resolve_or_create_canonical_customer()
# returns NO canonical id at all. Measured on this data before the fix:
#
#   89 of 372 distinct sales party names (24%) had NO canonical identity
#   557 of 1,678 sales vouchers (33.2%)
#   Rs 9,49,88,488 of sales — 32.5% of all recorded sales
#
#   of those 89:  85 MATCH_REVIEW_REQUIRED, 3 CONFLICT, 1 excluded ledger
#
# Every one of the 85 was a pure spelling difference: LTD vs LIMITED vs
# "LTD.,", PVT vs PRIVATE vs "(P)", CO vs COMPANY, "L & T" vs "L&T",
# "S.R." vs "S R", "I O C L- GUJARAT" vs "IOCL Gujarat". None was a
# genuine identity question. The old module docstring above calls the
# false negatives "safe, not a merge" — which was true of the MATCHING,
# but not of the consequence: a voucher with no identity does not merely
# fail to merge, it drops out of every customer-level answer. HINDALCO
# INDUSTRIES LTD. (Rs 51.2 lakh of current-year sales) was reported as a
# LOST customer for exactly this reason.
#
# WHAT IS AND IS NOT NORMALIZED. Only orthography: case, whitespace,
# punctuation, "&"/"and", and the fixed list of Indian company legal-form
# spellings below. A LOCATION OR BRANCH SUFFIX IS NEVER REMOVED —
# "RELIANCE INDUSTRIES LIMITED - VADODARA" and "- HAZIRA" stay distinct
# customers, exactly as the docstring above requires, because they are
# different ship-to entities and merging them would change who the
# biggest customer is. Verified against the real data: of 372 party
# names, this collapses exactly ONE pair (APOLLO TYRES LIMITED / APOLLO
# TYRES LTD.) and leaves all 11 Reliance plants, all 4 Bharat Petroleum
# plants, all 4 Carborundum sites and both Hindalco entities separate.
#
# Abbreviations are deliberately NOT expanded. "CARBORUNDUM UNIVERSAL
# LTD-CHN" is probably Chennai and "JOHN CRANE ... SYSTEMS I PVT LTD" is
# probably India, but "probably" is a guess, and guessing is the thing
# this module exists not to do. Those still go to human review — they
# simply now also get their own identity while they wait, instead of
# having none at all.
# ---------------------------------------------------------------------------

# Canonical spelling for each Indian company legal form. Applied as whole
# words AFTER punctuation has already become whitespace, so "LTD.,",
# "LTD." and "Ltd" have all become the bare token "ltd" by this point.
_LEGAL_FORM_SPELLINGS: tuple[tuple[str, str], ...] = (
    ("limited", "ltd"),
    ("private", "pvt"),
    ("corporation", "corp"),
    ("incorporated", "inc"),
    ("company", "co"),
)

# "(P) LTD" is the common Indian shorthand for "Private Limited". Mapped
# only in that exact position — a bare "p" anywhere else is far more
# likely to be an initial (and is handled as one below).
_P_LTD = re.compile(r"\bp (?=ltd\b)")

# Dropped ONLY in leading position. "M/s" (Messrs) and "The" are address
# formalities there; elsewhere they can be real parts of a name, so they
# are left alone — "THE METAL POWDER COMPANY" and "Metal Powder Co" both
# reduce to the same key via the leading-"the" rule without putting any
# mid-name token at risk.
_LEADING_NOISE = ("m s", "ms", "the")

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_WHITESPACE = re.compile(r"\s+")


def _join_initials(tokens: list[str]) -> list[str]:
    """Runs of single letters become one token: ["i","o","c","l"] ->
    ["iocl"], ["s","r"] -> ["sr"]. This is what makes "I O C L- GUJARAT"
    and "IOCL Gujarat" the same customer, and "S.R. ENTERPRISES" the same
    as "S R ENTERPRISES". A single letter standing alone between two real
    words is still joined to its neighbours only if they are also single
    letters, so "JOHN CRANE ... SYSTEMS I PVT LTD" keeps its lone "i"
    rather than being silently glued onto anything."""
    out: list[str] = []
    run: list[str] = []
    for token in tokens:
        if len(token) == 1 and token.isalpha():
            run.append(token)
            continue
        if run:
            out.append("".join(run))
            run = []
        out.append(token)
    if run:
        out.append("".join(run))
    return out


def normalize_customer_name(name: str | None) -> str | None:
    """The canonical matching key for a customer name.

    Deterministic and idempotent: normalize(normalize(x)) == normalize(x),
    which matters because stored records keep their normalized name and
    are re-normalized by the identity migration.

    Returns None for blank/garbage input rather than inventing an
    identity for it.
    """
    if name is None:
        return None
    text = str(name).strip().casefold()
    if not text:
        return None

    # "&" is a spelling of "and", not punctuation to be dropped — "L & T"
    # and "L&T" must agree, and dropping it would give "l t" vs "lt".
    text = text.replace("&", " and ")
    # Every other non-alphanumeric becomes a separator. This is what
    # makes "LTD.,", "LTD." and "LTD" identical, and "(INDIA)" the same
    # as "INDIA".
    text = _NON_ALNUM.sub(" ", text)
    text = _WHITESPACE.sub(" ", text).strip()
    if not text:
        return None

    text = _P_LTD.sub("pvt ", text)
    for spelling, canonical in _LEGAL_FORM_SPELLINGS:
        text = re.sub(rf"\b{spelling}\b", canonical, text)

    for noise in _LEADING_NOISE:
        if text == noise:
            break  # a name that is ONLY the noise word keeps it, rather than becoming empty
        if text.startswith(f"{noise} "):
            text = text[len(noise) + 1 :]
            break

    tokens = _join_initials(text.split())
    normalized = " ".join(tokens)
    return normalized or None


def compute_customer_key(name: str | None) -> str | None:
    """The canonical, deterministic customer key for this phase: the
    normalized name itself. Returns None when no safe key can be derived
    (blank name) — callers must treat None as "cannot be placed in
    canonical customer history," never as a fabricated fallback identity."""
    return normalize_customer_name(name)


def same_customer(name_a: str | None, name_b: str | None) -> bool:
    """True only when both names normalize to the same non-None key —
    i.e. exactly client.py's own _exact_match() rule, expressed for two
    plain strings instead of a pandas Series."""
    key_a = compute_customer_key(name_a)
    key_b = compute_customer_key(name_b)
    return key_a is not None and key_a == key_b
