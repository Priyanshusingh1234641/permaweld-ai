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
    """Tally's own Balance Sheet group total for this side.

    Reads the SYNCED, persisted value (agent_core/tally_history/
    balance_sheet_totals.py) rather than calling Tally directly —
    changed 2026-12-07, when this figure became the HEADLINE rather than
    a cross-check and therefore had to survive Tally being unreachable
    and carry its own freshness date. That module still refreshes live
    when its stored value is missing or stale.

    None when it has never been synced — a missing figure must be
    reported as missing, never substituted."""
    try:
        from agent_core.tally_history.balance_sheet_totals import get_group_total

        total = get_group_total(_BALANCE_SHEET_GROUP[entity_type])
        return total.amount if total.available else None
    except Exception:  # noqa: BLE001
        return None


def balance_sheet_detail(entity_type: str):
    """The same figure WITH its company and sync timestamp, for a caller
    that has to show "as of" alongside the number — which, now that this
    is the headline, is every caller that displays it."""
    from agent_core.tally_history.balance_sheet_totals import get_group_total

    return get_group_total(_BALANCE_SHEET_GROUP[entity_type])


# The reconciling line the owner asked for, 2026-12-07, verbatim:
#
#     "Bill-wise pending Rs X - unadjusted on-account/advances Rs Y
#      = Ledger balance Rs Z"
#
# Y is DERIVED (X - Z), not measured. That matters and is stated in the
# text: Tally does not expose a figure called "unadjusted on-account
# receipts", so this is the difference between two figures Tally does
# report, labelled with the explanation the accountant is being asked to
# confirm. If the accountant finds another cause, the arithmetic is
# unchanged and only the label is wrong — which is why the label travels
# with the caveat rather than standing alone.
RECONCILING_LINE_TEMPLATE = (
    "Bill-wise pending Rs {bill_wise:,.2f} - unadjusted on-account/advances Rs {unadjusted:,.2f} "
    "= Ledger balance Rs {ledger:,.2f}"
)


def _indian(text: str) -> str:
    """Indian lakh/crore grouping for the money inside a sentence this
    module composes.

    Real bug fix, 2026-12-13 (owner report): the reconciling line went
    into the 7 PM report reading "Rs 12,105,264.51" — Western grouping,
    beside tiles in the same report that correctly read
    "Rs 1,21,05,264.51". Every figure this app shows a human is
    Indian-grouped through the one shared helper; these two strings were
    built with a bare f-string and missed it. Applied here, at the single
    place the text is built, so every consumer (the 7 PM report, the
    Outstanding page, PermaBot) gets the same grouping rather than each
    re-formatting a sentence it was handed.

    Figures under 5 integer digits are left exactly as they were — see
    apply_indian_number_grouping()'s own documented behaviour."""
    from agent_core.llm.system_prompt import apply_indian_number_grouping

    return apply_indian_number_grouping(text)


def reconciliation(snapshot: BillsSnapshot, balance_sheet: float | None = None) -> dict[str, Any]:
    """Both Tally figures for one side, with the difference named and
    spelled out as a reconciling line.

    `balance_sheet` is injectable so a caller that already has the
    figure (or a test) does not trigger a fetch."""
    if not snapshot.available:
        return {"comparable": False, "reason": snapshot.reason}
    if balance_sheet is None:
        balance_sheet = balance_sheet_total(snapshot.entity_type)
    if balance_sheet is None:
        return {
            "comparable": False,
            "reason": (
                "Tally's Balance Sheet has never been synced, so the ledger balance is not available. "
                "The bill-wise detail below is unaffected."
            ),
            "bill_wise_total": snapshot.total,
        }

    bill_wise = snapshot.total
    ledger = round(balance_sheet, 2)
    unadjusted = round(bill_wise - ledger, 2)
    pct = abs(unadjusted) / ledger * 100 if ledger else 0.0
    material = pct > RECONCILIATION_TOLERANCE_PCT
    side = "receivables" if snapshot.entity_type == RECEIVABLE else "payables"

    return {
        "comparable": True,
        "side": side,
        # The three figures of the reconciling line, each separately
        # available so a caller can lay them out itself rather than
        # parsing the sentence.
        "bill_wise_total": bill_wise,
        "unadjusted_on_account": unadjusted,
        "ledger_balance": ledger,
        "reconciling_line": _indian(
            RECONCILING_LINE_TEMPLATE.format(bill_wise=bill_wise, unadjusted=unadjusted, ledger=ledger)
        ),
        # Kept under their original names so existing consumers of the
        # pre-2026-12-07 shape keep working unchanged.
        "balance_sheet_total": ledger,
        "balance_sheet_group": _BALANCE_SHEET_GROUP[snapshot.entity_type],
        "difference": unadjusted,
        "difference_pct": round(pct, 2),
        "materially_different": material,
        "note": _indian(
            f"Tally's own {_report_name(snapshot.entity_type)} report and its own Balance Sheet "
            f"'{_BALANCE_SHEET_GROUP[snapshot.entity_type]}' line differ by Rs {unadjusted:,.2f} ({pct:.2f}%). "
            "Both figures come straight from Tally. The difference is most likely payments posted on account "
            "without being allocated against their bills, which clears the ledger balance while leaving the bill "
            "open - for the accountant to confirm and settle in Tally."
        ) if material else None,
    }


# ---------------------------------------------------------------------------
# Where the gap actually sits, party by party
# ---------------------------------------------------------------------------
# Owner instruction, 2026-12-07: "For payables, also list the top parties
# contributing to the Rs 70.96L gap so the accountant can fix the
# allocations in Tally."
#
# A total difference is not actionable; a ranked list of parties is. For
# each party this compares what the bill register says is still open
# against that party ledger's own closing balance, and ranks by the
# difference. A party at the top of this list is where an unallocated
# payment most likely sits.
#
# Both sides of each row come from Tally: the bill register (the synced
# snapshot) and ledger_outstanding (each ledger's $ClosingBalance from
# the same sync). Nothing is inferred.
def gap_by_party(snapshot: BillsSnapshot, limit: int = 10) -> list[dict[str, Any]]:
    """Parties ranked by how much their open bills exceed their ledger
    balance. Empty when ledger-level data is unavailable — never a
    guessed attribution."""
    if not snapshot.available:
        return []

    ledger_balances = _ledger_balances_for(snapshot.entity_type)
    if ledger_balances is None:
        return []

    rows: list[dict[str, Any]] = []
    for party in snapshot.by_party():
        name = party["party"]
        # A party with no ledger row at all is reported with a None
        # balance rather than an assumed zero: "we could not find this
        # ledger" and "this ledger is settled" are different findings,
        # and only one of them is the accountant's problem.
        ledger = ledger_balances.get(name)
        bill_wise = party["total_outstanding"]
        gap = round(bill_wise - ledger, 2) if ledger is not None else None
        rows.append({
            "party": name,
            "bill_wise_pending": bill_wise,
            "bill_count": party["bill_count"],
            "ledger_balance": ledger,
            "gap": gap,
            "ledger_found": ledger is not None,
            "oldest_overdue_days": party["max_overdue_days"],
        })

    # Rank by gap, largest first; a party whose ledger could not be found
    # sorts after every measured one rather than being dropped.
    rows.sort(key=lambda r: (r["gap"] is None, -(r["gap"] or 0)))
    return rows[:limit]


def _ledger_balances_for(entity_type: str) -> dict[str, float] | None:
    """Each party ledger's own closing balance on the relevant side,
    from the same Tally sync. None when the analytics store has no
    ledger-level data to compare against."""
    bucket = _BALANCE_SHEET_GROUP[entity_type]
    try:
        from agent_core.analytics_store.build import get_connection

        con = get_connection()
        try:
            existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
            if "ledger_outstanding" not in existing:
                return None
            rows = con.execute(
                "SELECT name, ABS(COALESCE(closing_balance_value, 0)) "
                "FROM ledger_outstanding WHERE debtor_creditor_bucket = ?",
                [bucket],
            ).fetchall()
        finally:
            con.close()
    except Exception:  # noqa: BLE001 — no ledger data means no party-level gap, never a guess
        return None
    return {name: float(balance) for name, balance in rows if name}


# ---------------------------------------------------------------------------
# The composed headline + detail answer
# ---------------------------------------------------------------------------
# Lives here, in agent_core, rather than in smart_accounts, because
# agent_core/llm/tools.py needs it too and is forbidden from importing
# smart_accounts — a real architectural guard
# (tests/test_phase42_claude_reasoning_layer.py::TestNoDirectDbAccess)
# that keeps the LLM tool layer a thin wrapper over agent_core services
# and out of the legacy pandas/Excel-era hub. Putting the composition
# here means smart_accounts and the tool layer share ONE implementation
# instead of drifting.
def headline_for(entity_type: str) -> dict[str, Any]:
    """The HEADLINE figure for one side, per the single setting.

    Owner instruction, 2026-12-07: "make the HEADLINE outstanding figure
    the Tally Balance Sheet ledger balance ... Make the headline source
    a single setting so I can switch it after the accountant replies."

    Reports which of the two Tally figures it is and when that source
    was last synced. An unavailable headline is reported as unavailable
    — never silently replaced by the other figure, which would defeat
    the point of having a setting at all."""
    from agent_core.outstanding_intelligence.headline_source import get_headline_source

    setting = get_headline_source()
    if setting.is_ledger_balance:
        detail = balance_sheet_detail(entity_type)
        return {
            "available": detail.available,
            "amount": detail.amount,
            "source": "tally_balance_sheet_ledger_balance",
            "source_label": setting.label,
            "source_explanation": setting.explanation,
            "group": detail.group,
            "synced_at": detail.synced_at,
            "source_company": detail.source_company,
            "reason": detail.reason,
            "setting": setting.to_dict(),
        }

    snapshot = current_receivables() if entity_type == RECEIVABLE else current_payables()
    return {
        "available": snapshot.available,
        "amount": snapshot.total if snapshot.available else None,
        "source": "tally_bills_register",
        "source_label": setting.label,
        "source_explanation": setting.explanation,
        "group": None,
        "synced_at": snapshot.synced_at,
        "source_company": snapshot.source_company,
        "reason": snapshot.reason,
        "setting": setting.to_dict(),
    }


def side_detail(entity_type: str) -> dict[str, Any]:
    """One side's complete bill-wise DETAIL: total, bills, parties, the
    six ageing buckets, the reconciling line against the ledger balance,
    and - where the two materially disagree - the parties the gap sits
    with (what the accountant needs to fix the allocations in Tally)."""
    snapshot = current_receivables() if entity_type == RECEIVABLE else current_payables()
    section = snapshot.to_summary()
    if not snapshot.available:
        section["top_parties"] = []
        section["reconciliation"] = {"comparable": False, "reason": snapshot.reason}
        section["gap_by_party"] = []
        section["headline"] = headline_for(entity_type)
        return section

    section["top_parties"] = [
        {
            "client": party["party"],
            "amount": party["total_outstanding"],
            "bill_count": party["bill_count"],
            "max_overdue_days": party["max_overdue_days"],
            "aging_category": party["aging_category"],
        }
        for party in snapshot.by_party()[:10]
    ]
    section["aging"] = {BUCKET_LABELS[name]: value for name, value in snapshot.buckets().items()}
    recon = reconciliation(snapshot)
    section["reconciliation"] = recon
    section["gap_by_party"] = gap_by_party(snapshot) if recon.get("materially_different") else []
    section["headline"] = headline_for(entity_type)
    return section
