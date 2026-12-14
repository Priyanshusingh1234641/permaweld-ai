"""The two company-filled sheets, and how they are read.

Tally does not hold the quantity side of an import, and holds no contract
rate at all (private_docs/CONTRIBUTION_DATA_CHECK.md measures both). These
two sheets are the one-time input that closes those gaps.

DESIGN RULE, from the MD's brief: "Never invent numbers or costs."
Concretely, here:

  - `landed_costs.xlsx` is **pre-filled from Tally** for every column
    Tally knows — supplier invoice no., date, order no., USD amount,
    exchange rate, duty, freight, clearing. The company fills only the
    columns Tally genuinely cannot supply: the item and the quantity
    received. Pre-filling is not inventing: each pre-filled cell is a
    voucher figure, and the sheet says which voucher it came from.
  - A blank cell stays blank. A row with no quantity produces
    "not available", never a zero cost and never an average borrowed
    from another shipment.
  - `contracts.xlsx` is empty, because nothing exists to pre-fill.

Reading is tolerant by design: a sheet that is missing, empty, or has
been re-ordered by a user does not break a dashboard — it yields no rows
and a reason, which the views report as "not available".
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_core.contribution.config import contracts_path, landed_costs_path

# --- landed_costs.xlsx ---------------------------------------------------
# Column order is the order a human reads them in. The three marked FILL
# are the only ones the company must supply.
LANDED_COST_COLUMNS: tuple[tuple[str, str], ...] = (
    ("order_no", "Shipment / order number, as written on the Tally voucher (e.g. 1003)"),
    ("voucher_no", "Tally purchase voucher number — pre-filled, do not change"),
    ("shipment_date", "Voucher date — pre-filled"),
    ("supplier_name", "Supplier — pre-filled"),
    ("usd_amount", "USD invoice value — pre-filled from the voucher narration"),
    ("exchange_rate", "Exchange rate on the voucher — pre-filled; BLANK where the narration did not state one"),
    ("invoice_inr", "Invoice value in rupees — pre-filled from the voucher"),
    ("customs_duty", "Customs duty — pre-filled from the voucher"),
    ("freight", "Freight on the voucher — pre-filled"),
    ("clearing_and_carriage", "Clearing + carriage inward from matched journals — pre-filled"),
    ("item_name", "FILL: the exact stock item name as it appears in Tally"),
    ("qty_received", "FILL: how many units of that item came in this shipment"),
    ("item_usd_value", "OPTIONAL: that item's share of the USD invoice, if the supplier invoice shows it"),
)

LANDED_COST_REQUIRED = ("order_no", "item_name", "qty_received")

# --- contracts.xlsx ------------------------------------------------------
CONTRACT_COLUMNS: tuple[tuple[str, str], ...] = (
    ("customer_name", "FILL: customer name, spelled as in Tally"),
    ("product_name", "FILL: stock item name, spelled as in Tally"),
    ("contract_rate", "FILL: the agreed rate per unit, in rupees"),
    ("start_date", "FILL: contract start date (YYYY-MM-DD)"),
    ("end_date", "FILL: contract end date (YYYY-MM-DD)"),
    ("price_revision_allowed", "FILL: yes / no — may we pass a price increase on during the term?"),
    ("notes", "OPTIONAL: anything worth remembering about this contract"),
)

CONTRACT_REQUIRED = ("customer_name", "product_name", "contract_rate", "start_date", "end_date")


@dataclass
class SheetRead:
    """Rows plus WHY there are none, so a view can say 'not available'
    for the right reason instead of silently showing nothing."""

    rows: list[dict[str, Any]]
    available: bool
    reason: str
    path: str
    skipped_rows: int = 0

    @property
    def row_count(self) -> int:
        return len(self.rows)


def _read_sheet(path: Path, columns: tuple[tuple[str, str], ...], required: tuple[str, ...]) -> SheetRead:
    if not path.exists():
        return SheetRead([], False, f"{path.name} has not been filled in yet", str(path))

    try:
        import pandas as pd

        # header=0 and the template's own header row, so a user who adds
        # a column or re-orders them is still read correctly — columns are
        # matched by NAME, never by position.
        df = pd.read_excel(path, dtype=object)
    except Exception as exc:  # noqa: BLE001 — a broken sheet must not take a dashboard down
        return SheetRead([], False, f"{path.name} could not be read: {type(exc).__name__}", str(path))

    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    known = [name for name, _ in columns]
    missing_required = [c for c in required if c not in df.columns]
    if missing_required:
        return SheetRead(
            [], False,
            f"{path.name} is missing required column(s): {', '.join(missing_required)}",
            str(path),
        )

    rows: list[dict[str, Any]] = []
    skipped = 0
    for record in df.to_dict(orient="records"):
        row = {k: record.get(k) for k in known if k in df.columns}
        # A row is only usable when every required field carries a value.
        # A half-filled row is skipped and counted, never completed by
        # inference from its neighbours.
        if any(_blank(row.get(c)) for c in required):
            if any(not _blank(v) for v in row.values()):
                skipped += 1
            continue
        rows.append(row)

    if not rows:
        return SheetRead(
            [], False,
            f"{path.name} exists but has no completed rows"
            + (f" ({skipped} partly-filled row(s) skipped)" if skipped else ""),
            str(path), skipped,
        )
    return SheetRead(rows, True, "", str(path), skipped)


def _blank(value: Any) -> bool:
    if value is None:
        return True
    text = str(value).strip()
    return text == "" or text.lower() in {"nan", "nat", "none"}


def read_landed_costs() -> SheetRead:
    """Per-shipment, per-item quantities the company filled in."""
    return _read_sheet(landed_costs_path(), LANDED_COST_COLUMNS, LANDED_COST_REQUIRED)


def read_contracts() -> SheetRead:
    """Fixed-price contracts. Nothing in Tally or this app pre-fills these."""
    return _read_sheet(contracts_path(), CONTRACT_COLUMNS, CONTRACT_REQUIRED)


# ---------------------------------------------------------------------------
# Writing the blank/pre-filled templates
# ---------------------------------------------------------------------------
def write_landed_cost_template(path: Path | str, shipment_rows: list[dict[str, Any]]) -> Path:
    """Write landed_costs.xlsx with one row per shipment, pre-filled from
    Tally, and the FILL columns left blank.

    `shipment_rows` comes from shipments.build_shipments(...).to_row(), so
    this function performs no parsing and no arithmetic of its own —
    every pre-filled value is a figure already read off a voucher.
    """
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "landed_costs"

    header_fill = PatternFill("solid", fgColor="1F3864")
    fill_me = PatternFill("solid", fgColor="FFF2CC")
    bold_white = Font(bold=True, color="FFFFFF")

    names = [n for n, _ in LANDED_COST_COLUMNS]
    for col, (name, help_text) in enumerate(LANDED_COST_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.fill = header_fill
        cell.font = bold_white
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        # The per-column help is a CELL COMMENT, not a second header row.
        # A help row sitting where data goes is indistinguishable from a
        # filled-in row on read: the first generated template was read
        # back as one complete row of nonsense, because every required
        # column held help text and so looked non-blank. Hovering the
        # header shows the same guidance with no such ambiguity.
        cell.comment = Comment(help_text, "Permaweld")
        ws.column_dimensions[cell.column_letter].width = 22 if name not in ("item_name",) else 34

    for i, row in enumerate(shipment_rows, start=2):
        for col, name in enumerate(names, start=1):
            value = row.get(name)
            cell = ws.cell(row=i, column=col, value=value)
            if name in ("item_name", "qty_received", "item_usd_value"):
                cell.fill = fill_me
    ws.freeze_panes = "A2"

    guide = wb.create_sheet("how_to_fill")
    for i, line in enumerate(_LANDED_GUIDE, start=1):
        c = guide.cell(row=i, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    guide.column_dimensions["A"].width = 110

    wb.save(path)
    return path


def write_contracts_template(path: Path | str) -> Path:
    """Write an empty contracts.xlsx. Nothing is pre-filled because
    nothing in Tally or this app records a contract rate."""
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = "contracts"
    header_fill = PatternFill("solid", fgColor="1F3864")
    fill_me = PatternFill("solid", fgColor="FFF2CC")

    for col, (name, help_text) in enumerate(CONTRACT_COLUMNS, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.fill = header_fill
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        cell.comment = Comment(help_text, "Permaweld")  # see the landed-cost writer
        if name in CONTRACT_REQUIRED:
            ws.cell(row=2, column=col).fill = fill_me
        ws.column_dimensions[cell.column_letter].width = 26
    ws.freeze_panes = "A2"

    guide = wb.create_sheet("how_to_fill")
    for i, line in enumerate(_CONTRACTS_GUIDE, start=1):
        c = guide.cell(row=i, column=1, value=line)
        c.alignment = Alignment(wrap_text=True, vertical="top")
    guide.column_dimensions["A"].width = 110

    wb.save(path)
    return path


_LANDED_GUIDE = [
    "HOW TO FILL THIS SHEET",
    "",
    "Why it exists: Tally records what each import shipment COST (invoice, customs duty, freight,",
    "clearing) but not WHAT CAME IN IT. Import purchase vouchers are booked as ledger entries with",
    "no stock lines, so there is no quantity anywhere in Tally. Without the quantity we cannot work",
    "out the cost per kilo or per piece, and so cannot work out contribution per product.",
    "",
    "What is already done for you: every white column is filled from the Tally voucher itself.",
    "Please do not change them. If one looks wrong, tell Priyanshu rather than editing it here.",
    "",
    "What you need to fill: the YELLOW columns.",
    "   item_name     - the stock item name exactly as Tally spells it, e.g. OMEGA 85 5KG",
    "   qty_received  - how many units of that item arrived in this shipment",
    "",
    "One row per ITEM, not per shipment. If a shipment brought three items, copy its row three",
    "times and change only item_name and qty_received. The order_no must stay the same on all three.",
    "",
    "item_usd_value is optional. Fill it only if the supplier invoice shows each item's dollar value.",
    "If you leave it blank the shipment's duty and freight are split across its items in proportion",
    "to value, and every figure produced that way is labelled an ESTIMATE on screen.",
    "",
    "A row with no quantity is ignored. Nothing is guessed: the dashboard will say",
    "'not available' for that item rather than show a made-up cost.",
    "",
    "A blank exchange_rate means the voucher narration did not state one. Leave it blank.",
    "Do not look up a market rate - the dashboard only ever uses the rate the company itself wrote.",
]

_CONTRACTS_GUIDE = [
    "HOW TO FILL THIS SHEET",
    "",
    "Why it exists: nothing in Tally, in the quotation log or in the awarded-tender records holds a",
    "contract rate, a contract start/end date, or whether a price increase may be passed on.",
    "This was checked - see private_docs/CONTRIBUTION_DATA_CHECK.md. Without this sheet the",
    "dashboard cannot show the margin on fixed-price contracts at all.",
    "",
    "One row per customer + product combination.",
    "",
    "   customer_name          - spelled as in Tally. Branches are separate customers,",
    "                            e.g. 'RELIANCE INDUSTRIES LIMITED - VADODARA' is not '- HAZIRA'.",
    "   product_name           - stock item name as in Tally, e.g. OMEGA 85 5KG",
    "   contract_rate          - the agreed rate PER UNIT in rupees, excluding GST",
    "   start_date / end_date  - YYYY-MM-DD, e.g. 2025-04-01",
    "   price_revision_allowed - 'yes' if we may raise the price during the term, otherwise 'no'",
    "",
    "Leave a row out entirely if you are unsure of the rate. A missing contract is shown as",
    "'not available'; a wrong rate quietly produces a wrong margin, which is worse.",
]
