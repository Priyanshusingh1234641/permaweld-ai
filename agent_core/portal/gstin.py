"""GSTIN format validation.

Mani's 21 May email asks for Client GSTIN "format-validated". It is
OPTIONAL on every form, so a blank value is always fine — only a
non-blank, badly-shaped one is refused. We never reject a GSTIN for
disagreeing with the selected state; that is surfaced as a warning,
because a customer can legitimately be billed at a branch in another
state and we must not block an invoice over it.

Format (15 chars): 2-digit state code, 10-char PAN, 1 entity digit,
1 'Z' (almost always), 1 check digit.
"""
from __future__ import annotations

import re

from .states import GST_STATE_CODES, state_code_for

GSTIN_LENGTH = 15
_GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]{2}[0-9A-Z]$")

# Checksum alphabet: 0-9 then A-Z, value = index.
_CHECK_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


class InvalidGstinError(ValueError):
    pass


def normalise_gstin(raw: str) -> str:
    return (raw or "").strip().upper().replace(" ", "")


def _check_digit(first14: str) -> str:
    """The official GSTIN check digit: each character's value is weighted
    1,2,1,2,… ; each product is folded (quotient + remainder) over the
    36-char alphabet; the check digit completes the sum to a multiple of
    36."""
    total = 0
    for i, ch in enumerate(first14):
        value = _CHECK_ALPHABET.index(ch)
        product = value * (2 if i % 2 else 1)
        total += product // 36 + product % 36
    return _CHECK_ALPHABET[(36 - total % 36) % 36]


def validate_gstin(raw: str, *, state: str = "") -> tuple[str, str | None]:
    """Returns (normalised GSTIN, warning or None). Raises
    InvalidGstinError with a plain-English message on a real format error.
    A blank GSTIN returns ("", None) — it is optional everywhere.
    """
    gstin = normalise_gstin(raw)
    if not gstin:
        return "", None

    if len(gstin) != GSTIN_LENGTH:
        raise InvalidGstinError(f"GSTIN must be exactly {GSTIN_LENGTH} characters (this one has {len(gstin)})")
    if not _GSTIN_RE.match(gstin):
        raise InvalidGstinError(
            "GSTIN format is not valid — it should look like 29AADCP6488R1Z9 "
            "(2 digits, 5 letters, 4 digits, 1 letter, then 3 more characters)"
        )
    if gstin[:2] not in GST_STATE_CODES:
        raise InvalidGstinError(f"GSTIN starts with state code {gstin[:2]}, which is not a valid Indian state code")
    if _check_digit(gstin[:14]) != gstin[14]:
        raise InvalidGstinError("GSTIN check digit is wrong — please re-check the number")

    # Non-blocking: a branch in another state is legitimate.
    expected = state_code_for(state) if state else ""
    if expected and gstin[:2] != expected:
        return gstin, (
            f"This GSTIN belongs to state code {gstin[:2]} "
            f"({GST_STATE_CODES.get(gstin[:2], 'unknown')}), but the selected state is "
            f"{state} ({expected}). Saved as entered — please check it is correct."
        )
    return gstin, None
