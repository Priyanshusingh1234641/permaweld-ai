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

Still unsafe, unchanged, and explicitly out of scope for this phase:
- Two different spellings of the same real company get DIFFERENT keys
  (false negative — safe, not a merge).
- "Company A" and "Company A - Branch B" get DIFFERENT keys (correct: they
  must never be silently merged without a reliable identifier proving they
  are the same legal/billing entity — Phase 13's own explicit finding).
- No GST/phone/email/ledger-code identifier is used, because none is
  consistently available across sources today (Phase 13 audit; unchanged).
"""
from __future__ import annotations


def normalize_customer_name(name: str | None) -> str | None:
    """Same normalization as client.py::_exact_match(): strip + casefold.
    Returns None for blank/garbage input rather than inventing an identity
    for it."""
    if name is None:
        return None
    normalized = str(name).strip().casefold()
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
