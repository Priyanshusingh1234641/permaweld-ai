"""Deterministic stable-key generation for Tally historical records — Phase 27.

Tally's live XML feed (utils/tally_connector.py) does not expose a genuine
global unique ID for any entity this phase ingests — no voucher GUID, bill
GUID, or stock-item GUID is present in the fields _parse_vouchers/
_parse_stock/_parse_outstanding actually extract (verified by reading that
module directly before writing this file). Per this phase's explicit
instruction, no such ID is invented here. Instead each entity type gets a
deterministic composite key hashed ONLY from stable source fields already
present in the normalized record — never from ingestion time, never from a
random UUID — so the identical Tally record always produces the identical
key, on this run or any future run, on this machine or any other.

Field sets used, documented explicitly per this phase's requirement:

  sales / purchase voucher: date, voucher_no, party, vch_type, amount
    voucher_no alone is not guaranteed globally unique across parties/types
    in Tally's exposed fields, so amount and party are included to make the
    composite as specific as the available fields allow.

  outstanding bill: party, ref_no, due_date, pending
    `pending` is included deliberately: if the same bill's pending amount
    changes between syncs (e.g. a part-payment) there is no reliable
    update/version identifier from Tally telling us the OLD row should be
    superseded. Per this phase's instruction ("do not pretend update
    history can be reconstructed; use the safest additive behavior
    possible"), a changed pending amount therefore produces a NEW
    historical key rather than silently overwriting the old one — every
    distinct observed state of a bill becomes its own permanent record.

  stock item: product, as_on_date
    Stock Summary is inherently a point-in-time snapshot with no per-item
    unique ID at all. product + as_on_date is the only field combination
    available. Re-running ingestion for the SAME reporting date and SAME
    product always yields the SAME key (idempotent); a new reporting date
    naturally starts a new time-series entry for that product, which is the
    correct behavior for an accumulating stock history, not a limitation.
"""
from __future__ import annotations

import hashlib
from typing import Any

_VOUCHER_STABLE_FIELDS = ("date", "voucher_no", "party", "vch_type", "amount")

STABLE_FIELDS: dict[str, tuple[str, ...]] = {
    "sales": _VOUCHER_STABLE_FIELDS,
    "purchase": _VOUCHER_STABLE_FIELDS,
    "outstanding": ("party", "ref_no", "due_date", "pending"),
    "stock": ("product", "as_on_date"),
    # Tally AI Agent phase — same normalize_voucher_rows() shape and same
    # stable-field reasoning as sales/purchase above (no genuine unique id
    # exposed by Tally's XML feed for any of these either).
    "receipt": _VOUCHER_STABLE_FIELDS,
    "payment": _VOUCHER_STABLE_FIELDS,
    "journal": _VOUCHER_STABLE_FIELDS,
    "contra": _VOUCHER_STABLE_FIELDS,
    "sales_return": _VOUCHER_STABLE_FIELDS,
    "purchase_return": _VOUCHER_STABLE_FIELDS,
}


def _normalize_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value).strip().lower()


def compute_stable_key(entity_type: str, fields: dict[str, Any]) -> str:
    """Deterministic SHA-256 hex digest over entity_type plus the documented
    stable field set for that entity_type, in a fixed field order. Never
    reads ingestion time, a counter, or any random value — the same input
    dict always produces the same key, across processes and restarts."""
    stable_fields = STABLE_FIELDS.get(entity_type)
    if stable_fields is None:
        raise ValueError(f"Unknown entity_type for stable-key generation: {entity_type!r}")
    parts = [entity_type] + [_normalize_value(fields.get(f)) for f in stable_fields]
    digest_input = "|".join(parts).encode("utf-8")
    return hashlib.sha256(digest_input).hexdigest()
