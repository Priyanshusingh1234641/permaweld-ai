"""Phase 84B — Omega/Magna data CONTRACT only.

This module defines the REQUIRED shape a future Omega/Magna import must
satisfy. It contains NO normalize function, NO file parsing, NO column
mapping, and NO calculation — per
OMEGA_MAGNA_DATA_READINESS_AUDIT.md Section 8 ("Recommended Next
Implementation Step"): a real, validated Omega/Magna sample export does
not exist yet, and writing parsing/calculation logic against guessed
column names would mean inventing a schema nobody has confirmed. The
next implementation step is to obtain one small real sample and build
`normalize.py` against it (modeled on the proven
agent_core/tally_history/normalize.py pattern) — not to extend this file
further in the dark.

THE ONE NON-NEGOTIABLE RULE THIS MODULE EXISTS TO ENFORCE
----------------------------------------------------------
OMEGA_MAGNA_DATA_READINESS_AUDIT.md Section 5's single biggest blocker:
no `business_unit`/`product_line` discriminator exists anywhere in the
EXISTING Permaweld customer/invoice/quotation/stock schemas. Every
dataclass below REQUIRES `business_unit` with no default, so a record
can never be constructed without declaring which business unit it
belongs to, and `validate_business_unit()` below is the one place that
check is enforced. Permaweld's existing Valve/TLC/Services calculations
must NEVER be extended to "also handle" a record from here — a parallel
reader is built instead when the time comes (see this module's own
isolation test, tests/test_phase84b_omega_magna_isolation.py).

WHAT IS DELIBERATELY NOT DEFINED HERE YET
------------------------------------------
Per OMEGA_MAGNA_DATA_READINESS_AUDIT.md Section 2 and the user's own
explicit instruction not to guess columns:
- Landed cost / batch costing: ZERO precedent exists anywhere in this
  codebase (repo-wide search found no landed_cost/batch_no/unit_cost
  field at all). Whether this is one number or a breakdown (freight +
  duty + insurance + clearing), and what a "batch" even keys on, is
  unknown until a real sample is seen. Not represented below.
- Product weight: no existing schema carries this field; its unit
  (kg/g/lb) and whether it is per-unit or per-line is unknown. Not
  represented below.
- Working-capital allocation, reorder recommendations, product/customer
  %-of-total contribution, stock-value-% vs sales-%, and quarterly
  expense-head (>3%) analysis are all CALCULATIONS, not data-contract
  concerns — they consume records shaped like the ones below (plus
  whatever real fields the eventual sample adds) but do not belong in
  this file. None of Permaweld's own equivalents should be reused
  as-is for a second business unit without a fresh decision — see the
  audit's own finding that `smart_accounts.py::calculate_working_capital()`
  relies on hard-coded arbitrary multipliers, not real costing, and
  must not be copied forward uncritically.

Keep this module small. Adding a field "just in case" before a real
sample exists is the exact mistake this phase was asked to avoid.
"""
from __future__ import annotations

from dataclasses import dataclass

# The one literal tag every normalized Omega/Magna record must carry.
# Never used as a default — every dataclass field below is required with
# no default specifically so a record can never be constructed without
# explicitly passing this.
BUSINESS_UNIT = "omega_magna"


@dataclass
class OmegaMagnaCustomerRecord:
    """A customer name as seen in an Omega/Magna source, BEFORE any
    identity resolution. Deliberately does NOT carry a
    canonical_customer_id — identity resolution is reused as-is from
    agent_core/customer_identity (it is already business-unit-agnostic
    by design, confirmed in the audit), never duplicated here."""

    business_unit: str
    source_customer_name: str
    source_system: str  # honest provenance, e.g. "tally_export", "manual_csv" — never invented


@dataclass
class OmegaMagnaTransactionRecord:
    """One sale or purchase line. `transaction_type` is a free string
    (e.g. "sale", "purchase") deliberately not an enum yet — the exact
    vocabulary a real Omega/Magna source uses is unknown until seen.
    No rate/value/cost field: whether Omega/Magna transactions carry a
    monetary value at all, and in what field, is unverified."""

    business_unit: str
    source_customer_name: str
    product_name: str
    quantity: float
    unit: str
    transaction_date: str  # ISO YYYY-MM-DD — validated at construction, see __post_init__
    transaction_type: str
    source_system: str

    def __post_init__(self) -> None:
        _validate_iso_date(self.transaction_date, field_name="transaction_date")


@dataclass
class OmegaMagnaStockSnapshotRecord:
    """A point-in-time stock quantity snapshot. No `value` field: the
    audit found closing-stock VALUATION has no independent calculation
    engine anywhere in this codebase (only a stale Tally-passthrough
    figure) — this contract will not propagate that same unverified
    pattern to a second business unit without a fresh, explicit decision."""

    business_unit: str
    product_name: str
    quantity: float
    as_on_date: str  # ISO YYYY-MM-DD

    def __post_init__(self) -> None:
        _validate_iso_date(self.as_on_date, field_name="as_on_date")


def _validate_iso_date(value: str, *, field_name: str) -> None:
    from datetime import date

    try:
        date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name!r} must be an ISO YYYY-MM-DD date string, got {value!r}") from exc


def validate_business_unit(record: object) -> None:
    """The one place every Omega/Magna record's business_unit tag is
    checked. Raises ValueError rather than silently accepting a mismatch
    — this phase's explicit "never contaminate existing Permaweld
    figures" requirement depends on this being loud, not a warning log
    nobody reads."""
    value = getattr(record, "business_unit", None)
    if value != BUSINESS_UNIT:
        raise ValueError(f"Expected business_unit={BUSINESS_UNIT!r}, got {value!r} on {record!r}")
