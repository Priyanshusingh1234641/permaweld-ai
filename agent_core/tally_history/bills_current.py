"""The CURRENT, exact bill-wise position from Tally — receivables and payables.

Owner instruction, 2026-12-06: outstanding everywhere "must use ONLY the
Tally-synced Bills Receivable / Bills Payable data (party-wise, bill-wise,
ageing buckets)". This module is the one place that reads it, so every
consumer gets the same number.

THE BUG THIS EXISTS TO FIX
--------------------------
The historical store is append-only BY DESIGN (see ingestion.py), and for
the "outstanding"/"payable" entity types each sync appends a FULL FRESH
SNAPSHOT of Tally's own report. Two things follow that every previous
consumer got wrong, because they all summed `store.list_all(...)`:

1. **Multiple sync runs stack up.** A bill's stable key includes its
   `pending` amount (keys.py), so a part-payment appends a SECOND record
   for the same bill rather than replacing the first. Both then counted.

2. **Multiple company files stack up.** This business keeps a separate
   Tally company per financial year, and the sync has visited three of
   them. `dedupe_cross_company_bill_records()` only collapses records
   that are byte-identical across companies — a prior year's own
   still-open bills are not duplicates, so they survive and are counted
   on top of the current company's.

Measured live, 2026-12-06, before this module existed:

    outstanding (Bills Receivable)   raw 376 records -> summed Rs 3,84,97,946.31
      2025-2026 company, run 2026-11-04 :  84 bills   Rs 2,00,01,368.28   stale
      2025-2026 company, run 2026-12-05 : 148 bills   Rs 2,97,17,534.75   other company
      2026-27   company, run 2026-12-02 :  60 bills   Rs   88,20,229.48   superseded
      2026-27   company, run 2026-12-04 :  84 bills   Rs 1,23,89,053.08   <- THE TRUTH

Rs 1,23,89,053.08 is, to the paisa, what Tally's own live Bills
Receivable report returns right now. The app was reporting three times
that, or falling back to a ledger-level figure, depending on which code
path you hit.

WHAT "CURRENT" MEANS HERE
-------------------------
The latest sync run OF THE CURRENT COMPANY. Both halves matter, and the
order matters: the 2025-2026 company was itself synced on 2026-12-05,
LATER than the current company's 2026-12-04 run, so "the most recent run
overall" would pick the wrong company's books. Company first, then the
latest run within it.

A run is identified by `ingested_at`, which ingestion.py stamps once per
batch — verified: every record of one run carries the byte-identical
timestamp, so "latest run" is exact, not a time-window guess.

Deliberately "latest full snapshot", not "latest record per bill": Tally's
report is a complete statement of what is pending, so a bill that has been
SETTLED simply stops appearing in it. Merging per-bill across runs would
keep settled bills alive forever.

NO FALLBACK, EVER
-----------------
If the current company has never synced these bills, this returns an
unavailable result with a reason. It never reads an Excel file, never
substitutes the ledger-level figure, and never silently returns a prior
company's numbers. Callers must surface "Not available" (owner
requirement 3).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agent_core.tally_history.outstanding_rollup import (
    _AGEING_BUCKETS,
    _aging_category,
    _bucket_for,
    _to_float,
)

RECEIVABLE = "outstanding"  # Tally's "Bills Receivable" report
PAYABLE = "payable"  # Tally's "Bills Payable" report

BUCKET_FIELD_NAMES: tuple[str, ...] = tuple(name for name, _, _ in _AGEING_BUCKETS)

# Human labels for the six buckets, in the order they should be shown.
# These strings are the SAME ones agent_core/analytics_store/ask_views.py
# emits for `ageing_bucket`, so a SQL answer and a Python answer name the
# same band identically. The boundaries read as `low <= days < high`
# (matching _AGEING_BUCKETS), so "30-60" is the correct label for the
# second band — not "31-60", which would misdescribe a bill at exactly
# 30 days. The short form (no " days" suffix) is what the daily report,
# the Outstanding page and customer_intelligence already use; the
# Outstanding page in particular filters on the exact string "0-30" to
# compute its 30+ overdue figure, so changing it would silently break
# that number.
BUCKET_LABELS: dict[str, str] = {
    "days_0_30": "0-30",
    "days_30_60": "30-60",
    "days_60_90": "60-90",
    "days_90_180": "90-180",
    "days_180_360": "180-360",
    "days_360_plus": "360+",
}


@dataclass(frozen=True)
class BillsSnapshot:
    """One complete, self-describing answer. `available` is False whenever
    there is nothing honest to report — callers must show "Not available"
    and `reason`, never a substitute figure."""

    entity_type: str
    available: bool
    rows: list[dict[str, Any]] = field(default_factory=list)
    source_company: str | None = None
    synced_at: str | None = None
    reason: str | None = None

    @property
    def total(self) -> float:
        return round(sum(abs(_to_float(r.get("pending"))) for r in self.rows), 2)

    @property
    def bill_count(self) -> int:
        return len(self.rows)

    @property
    def party_count(self) -> int:
        return len({(r.get("party") or "").strip() for r in self.rows if (r.get("party") or "").strip()})

    def buckets(self) -> dict[str, float]:
        """Every rupee in exactly one bucket — the invariant the rest of
        this app's ageing code already relies on."""
        out = {name: 0.0 for name in BUCKET_FIELD_NAMES}
        for row in self.rows:
            pending = abs(_to_float(row.get("pending")))
            out[_bucket_for(int(_to_float(row.get("overdue_days"))))] += pending
        return {k: round(v, 2) for k, v in out.items()}

    def by_party(self) -> list[dict[str, Any]]:
        """Party-wise rollup, largest first. Grouped on the party's own
        name as Tally spells it on the bill — NOT on canonical identity:
        these are Tally's own report rows and the whole point is that the
        total ties back to that report exactly."""
        grouped: dict[str, dict[str, Any]] = {}
        for row in self.rows:
            party = (row.get("party") or "").strip()
            if not party:
                continue
            entry = grouped.setdefault(party, {
                "party": party,
                "total_outstanding": 0.0,
                "bill_count": 0,
                "max_overdue_days": 0,
                "canonical_customer_id": row.get("canonical_customer_id"),
                **{name: 0.0 for name in BUCKET_FIELD_NAMES},
            })
            pending = abs(_to_float(row.get("pending")))
            overdue = int(_to_float(row.get("overdue_days")))
            entry["total_outstanding"] += pending
            entry["bill_count"] += 1
            entry["max_overdue_days"] = max(entry["max_overdue_days"], max(0, overdue))
            entry[_bucket_for(overdue)] += pending
        for entry in grouped.values():
            entry["total_outstanding"] = round(entry["total_outstanding"], 2)
            for name in BUCKET_FIELD_NAMES:
                entry[name] = round(entry[name], 2)
            entry["aging_category"] = _aging_category(entry)
        return sorted(grouped.values(), key=lambda e: -e["total_outstanding"])

    def to_summary(self) -> dict[str, Any]:
        """The shape an API/tool response should carry — never just a
        bare number, always with what it is and how fresh it is."""
        if not self.available:
            return {
                "available": False,
                "status": "DATA_NOT_AVAILABLE",
                "reason": self.reason,
                "entity_type": self.entity_type,
                "total": None,
                "bill_count": 0,
                "party_count": 0,
                "buckets": {},
                "source": "tally_bills",
            }
        return {
            "available": True,
            "entity_type": self.entity_type,
            "total": self.total,
            "bill_count": self.bill_count,
            "party_count": self.party_count,
            "buckets": self.buckets(),
            "bucket_labels": dict(BUCKET_LABELS),
            "source_company": self.source_company,
            "synced_at": self.synced_at,
            "source": "tally_bills",
        }


def _current_company_name() -> str | None:
    """The company whose books are authoritative right now — the last
    entry of the configured target list, the same definition
    dedupe_cross_company_bill_records() already uses."""
    try:
        from utils.tally_company import get_target_companies

        companies = get_target_companies()
        return companies[-1]["name"] if companies else None
    except Exception:  # noqa: BLE001 — an unresolvable company means "not available", never a guess
        return None


def load_current_bills(entity_type: str, store: Any = None) -> BillsSnapshot:
    """The latest synced snapshot of one bill report for the current
    company. `store` is injectable so a test can pass an isolated store;
    it defaults to the real one."""
    if entity_type not in (RECEIVABLE, PAYABLE):
        raise ValueError(f"entity_type must be {RECEIVABLE!r} or {PAYABLE!r}, got {entity_type!r}")

    company = _current_company_name()
    if not company:
        return BillsSnapshot(entity_type, False, reason="No Tally company is configured, so bill-wise data cannot be scoped to one set of books.")

    try:
        records, resolved_company, synced_at = latest_snapshot_records(entity_type, store=store)
    except Exception as exc:  # noqa: BLE001
        return BillsSnapshot(entity_type, False, reason=f"The Tally history store could not be read ({type(exc).__name__}).")

    if not records:
        return BillsSnapshot(
            entity_type, False, source_company=resolved_company or company,
            reason=(
                f"Tally's {_report_name(entity_type)} report has never been synced for the current company "
                f"({resolved_company or company}). Run a Tally sync to populate it."
            ),
        )

    rows = [dict(r.get("data") or {}) for r in records]
    rows = [r for r in rows if (r.get("party") or "").strip()]
    if not rows:
        return BillsSnapshot(
            entity_type, False, source_company=resolved_company or company, synced_at=synced_at,
            reason=f"Tally's {_report_name(entity_type)} report returned no usable rows in the last sync.",
        )
    return BillsSnapshot(entity_type, True, rows=rows, source_company=resolved_company or company, synced_at=synced_at)


def _report_name(entity_type: str) -> str:
    return "Bills Receivable" if entity_type == RECEIVABLE else "Bills Payable"


def latest_snapshot_records(entity_type: str, store: Any = None) -> tuple[list[dict[str, Any]], str | None, str | None]:
    """The records that were present in the CURRENT company's LATEST sync
    of a snapshot entity — returns (records, source_company, synced_at).

    Uses the sync's own manifest (agent_core/tally_history/
    snapshot_manifest.py) when one exists, which makes this exact: the
    manifest lists the stable keys that fetch actually returned, so a
    settled bill drops out, a part-paid bill resolves to its new state,
    and an unchanged bill is still included.

    WHY NOT JUST "the latest ingested_at". That was this function's first
    implementation on 2026-12-06 and it is WRONG, though it happened to
    give the right answer that day. `append_records()` skips a record
    whose key is already stored WITHOUT refreshing its `ingested_at`, so
    an unchanged bill keeps the timestamp of the run that first saw it.
    The moment one bill is part-paid, that run becomes "the latest" and
    this would return that single bill and drop the other 83. The
    fallback below is kept only for the window before the first
    manifest-writing sync has run, and it flags itself as approximate.

    Also scopes to the current company, which matters on its own:
    measured live 2026-12-06, ledger_outstanding held 3,033 rows from the
    current company plus 82 from a 2024 company file and 168 from the
    2025-2026 one, and every consumer summed all of them — Rs
    1,28,32,914.36 instead of Rs 1,23,98,900.68.

    Returns ([], company, None) when the current company has no records
    of this type — the caller decides what "not available" looks like."""
    company = _current_company_name()
    if not company:
        return [], None, None
    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
    try:
        records = store.list_all(entity_type)
    except Exception:  # noqa: BLE001
        return [], company, None
    own = [r for r in records if ((r.get("data") or {}).get("source_company")) == company]
    if not own:
        return [], company, None

    manifest = _latest_manifest(entity_type, company, store_dir=getattr(store, "_store_dir", None))
    if manifest is not None:
        wanted = set(manifest.stable_keys)
        selected = [r for r in own if r.get("stable_record_key") in wanted]
        if selected:
            return selected, company, manifest.synced_at

    # Pre-manifest fallback. Approximate by construction (see above) —
    # correct whenever the last run added every currently-open record,
    # which is the normal case for a first sync, and superseded as soon
    # as any sync writes a manifest.
    latest = max((r.get("ingested_at") or "") for r in own)
    return [r for r in own if (r.get("ingested_at") or "") == latest], company, (latest or None)


def _latest_manifest(entity_type: str, company: str, store_dir=None):
    """Reads the manifest from the SAME directory as the historical store
    being read, so an isolated test store sees only its own manifests."""
    try:
        from agent_core.tally_history.snapshot_manifest import get_snapshot_manifest_store

        return get_snapshot_manifest_store(store_dir).latest(entity_type, company)
    except Exception:  # noqa: BLE001 — no manifest just means "use the fallback"
        return None


def snapshot_is_exact(entity_type: str) -> bool:
    """True when a real sync manifest backs the current reading, False
    while the pre-manifest fallback is in use. Surfaced so a caller can
    say so rather than implying a precision it does not have."""
    company = _current_company_name()
    return bool(company) and _latest_manifest(entity_type, company) is not None


def current_receivables(store: Any = None) -> BillsSnapshot:
    return load_current_bills(RECEIVABLE, store=store)


def current_payables(store: Any = None) -> BillsSnapshot:
    return load_current_bills(PAYABLE, store=store)


# ---------------------------------------------------------------------------
# Reconciliation against Tally's OWN Balance Sheet
# ---------------------------------------------------------------------------
# Investigated on the owner's explicit instruction, 2026-12-06. Findings,
# all measured live:
#
#   Receivables  bill-wise Rs 1,23,89,053.08  vs  Balance Sheet Sundry
#                Debtors Rs 1,22,96,036.68 — a Rs 93,016.40 (0.76%) gap.
#                All 84 bills belong to real Sundry Debtors ledgers.
#
#   Payables     bill-wise Rs 88,58,383.32  vs  Balance Sheet Sundry
#                Creditors Rs 17,62,601.65 — a Rs 70,95,781.67 gap.
#                42 of the 60 parties (Rs 85,85,954.92) ARE Sundry
#                Creditors ledgers, so group membership explains only
#                Rs 2,72,428.40 of it.
#
# What this is NOT: a bug in this app. Our figure equals Tally's own Bills
# Payable report to the paisa. Ruled out by direct measurement — a sign
# convention problem (no negative bills in either report), the Balance
# Sheet being period-scoped (its totals are identical for from-dates of
# 2020, 2024, 2025 and 2026, i.e. true closing balances), and the parser
# reading the wrong field (it reads BILLCL, the closing/pending balance,
# not the original bill amount).
#
# What it most likely IS: payments posted on-account in Tally without
# being allocated against their bills, which clears the ledger balance
# while leaving the bill open in the bill register. That is an accounting
# matter for the accountant to settle inside Tally, not something this
# code should paper over by picking whichever number looks nicer.
#
# So: bill-wise is the figure we report (it is the only one with party,
# bill and ageing detail, and it is exactly what Tally's own report says),
# and the Balance Sheet figure is reported ALONGSIDE it whenever the two
# disagree beyond the tolerance below. Never silently reconciled.
RECONCILIATION_TOLERANCE_PCT = 2.0

_BALANCE_SHEET_GROUP = {RECEIVABLE: "Sundry Debtors", PAYABLE: "Sundry Creditors"}


def balance_sheet_total(entity_type: str) -> float | None:
    """Tally's own Balance Sheet group total, live. None when Tally is
    unreachable — a missing cross-check must never block the real
    bill-wise answer."""
    try:
        from datetime import date as _date

        import tally_mcp

        today = _date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        result = tally_mcp.get_balance_sheet_group_totals(f"{fy_start_year}-04-01", today.strftime("%Y-%m-%d"))
        if result.get("status") != "success":
            return None
        group = (result.get("groups") or {}).get(_BALANCE_SHEET_GROUP[entity_type])
        return group["amount"] if group else None
    except Exception:  # noqa: BLE001
        return None


def reconciliation(snapshot: BillsSnapshot, balance_sheet: float | None = None) -> dict[str, Any]:
    """Compares a bill-wise snapshot against Tally's own Balance Sheet
    group total and reports the difference explicitly. `balance_sheet` is
    injectable so a caller that already has the figure (or a test) does
    not trigger a live Tally call."""
    if not snapshot.available:
        return {"comparable": False, "reason": snapshot.reason}
    if balance_sheet is None:
        balance_sheet = balance_sheet_total(snapshot.entity_type)
    if balance_sheet is None:
        return {
            "comparable": False,
            "reason": "Tally's Balance Sheet could not be read for a cross-check right now. The bill-wise figure itself is unaffected.",
            "bill_wise_total": snapshot.total,
        }
    difference = round(snapshot.total - balance_sheet, 2)
    pct = abs(difference) / balance_sheet * 100 if balance_sheet else 0.0
    return {
        "comparable": True,
        "bill_wise_total": snapshot.total,
        "balance_sheet_total": round(balance_sheet, 2),
        "balance_sheet_group": _BALANCE_SHEET_GROUP[snapshot.entity_type],
        "difference": difference,
        "difference_pct": round(pct, 2),
        "materially_different": pct > RECONCILIATION_TOLERANCE_PCT,
        "note": (
            f"Tally's own {_report_name(snapshot.entity_type)} report and its own Balance Sheet "
            f"'{_BALANCE_SHEET_GROUP[snapshot.entity_type]}' line disagree by "
            f"{difference:,.2f} ({pct:.2f}%). Both figures come straight from Tally and are reported as-is. "
            "The usual cause is payments posted on-account without being allocated against their bills, which "
            "clears the ledger balance while leaving the bill open — one for the accountant to settle in Tally."
        ) if pct > RECONCILIATION_TOLERANCE_PCT else None,
    }
