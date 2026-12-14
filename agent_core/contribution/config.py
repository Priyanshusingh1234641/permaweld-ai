"""Where the contribution engine's inputs live, and the cost-method vocabulary.

Two kinds of input, and the distinction matters for every figure this
engine produces:

  - **Tally** — the synced historical store. Authoritative, read-only,
    never written by anything here.
  - **Company-filled templates** — `private_docs/templates/
    landed_costs.xlsx` and `contracts.xlsx`. Tally simply does not hold
    the quantity side of an import or any contract rate (see
    private_docs/CONTRIBUTION_DATA_CHECK.md for the evidence), so these
    exist to be filled once. Until then the engine reports
    "not available" — it never fills a gap with a guess.

Every path is overridable by environment variable so a test is hermetic,
per CLAUDE.md's rule that nothing capable of writing to the real data
directory may be run. The templates live under `private_docs/` (already
gitignored) because they will carry real supplier names and amounts.
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

#: Env var -> default. Tests set these to a tmpdir.
ENV_TEMPLATE_DIR = "PERMAWELD_CONTRIBUTION_TEMPLATE_DIR"

LANDED_COSTS_FILE = "landed_costs.xlsx"
CONTRACTS_FILE = "contracts.xlsx"


def template_dir() -> Path:
    """The directory holding the company-filled templates.

    Resolved at CALL time, not import time — a module-level constant
    computed from os.environ is bound once and a test that sets the env
    var afterwards can no longer reach it. Same class of bug as
    build.py's `_TABLE_LOADERS` resolving loaders by name.
    """
    override = os.environ.get(ENV_TEMPLATE_DIR)
    if override:
        return Path(override)
    return REPO_ROOT / "private_docs" / "templates"


def landed_costs_path() -> Path:
    return template_dir() / LANDED_COSTS_FILE


def contracts_path() -> Path:
    return template_dir() / CONTRACTS_FILE


# ---------------------------------------------------------------------------
# Cost methods — the closed vocabulary
# ---------------------------------------------------------------------------
# Every costed figure this engine produces carries exactly one of these,
# and the UI and PermaBot both show it. A figure with no method is a
# figure nobody can check, and the MD's brief is explicit that anything
# estimated must say so and say how.
METHOD_LANDED_TEMPLATE = "landed_cost_template"
#: Tally's OWN per-item stock valuation rate. Added 2026-12-14 after the
#: first data check wrongly reported it as absent — see this constant's
#: label below and private_docs/CONTRIBUTION_DATA_CHECK.md's correction.
METHOD_TALLY_STOCK_RATE = "tally_stock_valuation_rate"
METHOD_PURCHASE_LINE_WAVG = "purchase_line_weighted_average"
METHOD_GROUP_LEDGER = "product_group_purchase_ledger"
METHOD_UNAVAILABLE = "not_available"

COST_METHODS = (
    METHOD_LANDED_TEMPLATE,
    METHOD_TALLY_STOCK_RATE,
    METHOD_PURCHASE_LINE_WAVG,
    METHOD_GROUP_LEDGER,
    METHOD_UNAVAILABLE,
)

#: Shown to the user verbatim. Plain English — the MD's brief says the
#: staff are not very experienced, so these avoid accounting jargon.
METHOD_LABELS: dict[str, str] = {
    METHOD_LANDED_TEMPLATE: (
        "From the landed-cost sheet the company filled: supplier invoice, "
        "duty, freight and clearing for that shipment, divided by the units "
        "received."
    ),
    METHOD_TALLY_STOCK_RATE: (
        "Tally's own stock valuation rate for this item, as Tally itself "
        "computes it (FIFO or average cost per item, shown alongside). It "
        "covers far more of the catalogue than purchase invoices do, "
        "because it is built from the whole stock ledger. It appears NOT "
        "to include customs duty, which is booked to its own ledger "
        "rather than into stock value — so contribution on an imported "
        "item is somewhat overstated here."
    ),
    METHOD_PURCHASE_LINE_WAVG: (
        "Weighted average of what we actually paid per unit on purchase "
        "invoices that list this item, across the period. Duty and freight "
        "are NOT included unless the landed-cost sheet covers the shipment."
    ),
    METHOD_GROUP_LEDGER: (
        "Product-group level only: the purchase ledger for this family "
        "(e.g. 'OMEGA AND MAGNA Import & Local') against sales of the same "
        "family. Not a per-item cost."
    ),
    METHOD_UNAVAILABLE: (
        "Not available — Tally has no cost for this item and the "
        "landed-cost sheet does not cover it. No figure is shown rather "
        "than a guessed one."
    ),
}

#: An ESTIMATE flag travels separately from the method, because a
#: landed-cost figure can be exact for a shipment and still be an
#: estimate for one ITEM inside it when the shipment's charges had to be
#: split across items by value.
ALLOCATION_EXACT = "exact"
ALLOCATION_BY_VALUE = "allocated_by_value"

#: THE date behind every figure costed with METHOD_TALLY_STOCK_RATE.
#:
#: Tally's valuation rate is a stock valuation, not an invoice, and it
#: moves with every stock sync — so a margin built on it is an estimate
#: whose age matters. The MD demo brief, 2026-12-14, requires every such
#: figure to say both. This lives HERE, beside the method labels, so the
#: screen (fastapi_service/routers/contribution.py) and PermaBot's
#: English answer (agent_core/llm/contribution_tool.py) read the same
#: date from one place and cannot drift.
TALLY_COST_SOURCE_TABLE = "stock_item_current"


def tally_cost_as_of() -> str | None:
    """ISO date of the last Tally sync of the stock valuation rates.

    Returns None on any failure, deliberately: a caller then omits the
    date rather than printing a wrong or invented one.
    """
    try:
        from agent_core.analytics_store.build import get_connection

        con = get_connection()  # read_only=True by default — writes nothing
        try:
            row = con.execute(
                "SELECT updated_at FROM sync_freshness WHERE table_name = ?",
                [TALLY_COST_SOURCE_TABLE],
            ).fetchone()
        finally:
            con.close()
        return str(row[0])[:10] if row and row[0] else None
    except Exception:
        return None


def tally_cost_as_of_note(as_of: str | None = None) -> str:
    """The exact sentence shown beside a Tally-average-cost figure."""
    as_of = as_of if as_of is not None else tally_cost_as_of()
    if not as_of:
        return "estimate — cost from Tally average cost (sync date unavailable)"
    return f"estimate — cost from Tally average cost as of {_human_date(as_of)}"


def _human_date(iso: str) -> str:
    """'2026-12-13' -> '13 Dec 2026'."""
    from datetime import date

    try:
        return date.fromisoformat(iso).strftime("%d %b %Y").lstrip("0")
    except ValueError:
        return iso


ALLOCATION_LABELS: dict[str, str] = {
    ALLOCATION_EXACT: "Charges belong to this shipment directly — no splitting.",
    ALLOCATION_BY_VALUE: (
        "ESTIMATE: this shipment's duty/freight/clearing were split across "
        "its items in proportion to each item's value, because Tally books "
        "them for the whole shipment, not per item."
    ),
}


def method_label(method: str) -> str:
    """Never a KeyError — an unknown method is reported as unknown rather
    than crashing a dashboard."""
    return METHOD_LABELS.get(method, f"Unknown cost method: {method}")
