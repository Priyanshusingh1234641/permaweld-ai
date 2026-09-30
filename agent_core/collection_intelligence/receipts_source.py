"""Payment Collection Intelligence — receipts, Phase 59 Section 3.

Section 3 asks: "Discover whether an independently verifiable payment
receipt ledger exists." A full repository audit (Phase 59 pre-implementation
audit) found no bill-wise, independently-verified receipt ledger anywhere.
Two REAL, dated, sourced partial mechanisms exist instead, and this module
surfaces both, read-only, clearly distinguished — it never merges them into
one number and never treats either as a bill-level settlement:

1. Manual desk3 "Payment Updates" entries
   (`data/desk3_accounts/outstanding_entries.xlsx`, written by the existing
   `POST /api/data-entry/outstanding-update` endpoint). Self-reported by
   desk3 at time of entry — a real record of what desk3 recorded, but not
   independently verified against a bank statement or Tally. Has an
   Invoice No field, so it is nominally invoice-level, but that reference
   is not cross-checked against the outstanding bill it claims to settle.
   This file may not exist yet (confirmed absent in this environment at
   audit time) — that is reported as a genuine empty state, never an error.

2. Real Tally Receipt/Payment vouchers, already ingested (Phase 27/Tally AI
   Agent phase) into `agent_core.tally_history` and already exposed,
   read-only, via `agent_core.customer_history.timeline.build_customer_timeline()`
   — the exact same function Phase 58 already uses for customer context.
   This module does NOT re-implement Tally ingestion, identity resolution,
   or timeline assembly; it only calls the existing timeline and filters
   for RECEIPT/PAYMENT event types. These are independently verifiable
   (sourced from Tally's own voucher register), but customer-level only —
   a receipt voucher has a party and an amount, never a specific invoice
   it settles, so this can never be presented as bill-wise reconciliation.

Never touches the estimated `payment_received` field
(smart_accounts.py / utils/billing_loader.py's amount*0.5-if-partial
formula) — Phase 57's report_engine.py already established that this is a
derived assumption, not an observed receipt, and Section 3 explicitly
forbids labeling a residual calculation as an actual payment received.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

OUTSTANDING_ENTRIES_FILE = Path(__file__).resolve().parents[2] / "data" / "desk3_accounts" / "outstanding_entries.xlsx"
OUTSTANDING_ENTRIES_SHEET = "Payment Updates"

MANUAL_ENTRIES_NOTE = (
    "Recorded by desk3 at time of entry via the existing payment-update form. "
    "Not independently verified against a bank statement or Tally — treat as a "
    "self-reported record, not a confirmed settlement."
)
TALLY_VOUCHERS_NOTE = (
    "Real Receipt/Payment vouchers from Tally, matched to this customer by exact "
    "normalized name (agent_core.customer_history). Customer-level only — a Tally "
    "voucher has no field linking it to a specific outstanding invoice, so this is "
    "never bill-wise settlement."
)


def get_manual_payment_entries(client_name: str | None = None) -> list[dict[str, Any]]:
    """Real desk3-recorded rows from outstanding_entries.xlsx, optionally
    filtered to one client (case/whitespace-insensitive exact match, the
    same normalization convention as agent_core.customer_history.keys).
    Returns [] — never fabricated rows — when the file does not exist yet
    or has no rows for this client."""
    if not OUTSTANDING_ENTRIES_FILE.exists():
        return []
    import pandas as pd

    try:
        df = pd.read_excel(OUTSTANDING_ENTRIES_FILE, sheet_name=OUTSTANDING_ENTRIES_SHEET)
    except (OSError, ValueError, KeyError):
        return []
    if df is None or df.empty:
        return []
    df = df.dropna(how="all")
    if "Client" not in df.columns:
        return []
    if client_name:
        from agent_core.customer_history.keys import compute_customer_key

        target_key = compute_customer_key(client_name)
        df = df[df["Client"].astype(str).apply(lambda v: compute_customer_key(v) == target_key)]

    rows: list[dict[str, Any]] = []
    for _, row in df.iterrows():
        amount = row.get("Amount Received")
        rows.append({
            "date": str(row.get("Date") or "") or None,
            "client": str(row.get("Client") or "") or None,
            "invoice_no": str(row.get("Invoice No") or "") or None,
            "amount_received": float(amount) if amount is not None and str(amount).strip() not in ("", "nan") else None,
            "payment_mode": str(row.get("Payment Mode") or "") or None,
            "transaction_no": str(row.get("Transaction No") or "") or None,
            "remarks": str(row.get("Remarks") or "") or None,
            "saved_at": str(row.get("Saved At") or "") or None,
            "source": "manual_entry_desk3",
        })
    return rows


def get_tally_receipt_events(customer_key: str | None) -> list[dict[str, Any]]:
    """RECEIPT/PAYMENT events for one customer_key, read-only, via the
    existing Phase 28 timeline (no new Tally/identity code here)."""
    if not customer_key:
        return []
    from agent_core.customer_history.timeline import build_customer_timeline

    events = build_customer_timeline(customer_key)
    return [
        {
            "event_type": e["event_type"],
            "date": e.get("event_date"),
            "amount": e.get("amount"),
            "voucher_no": e.get("source_reference"),
            "raw_name": e.get("raw_name"),
            "source": "tally_history",
        }
        for e in events
        if e.get("event_type") in ("RECEIPT", "PAYMENT")
    ]


def get_recorded_receipts(client_name: str) -> dict[str, Any]:
    """Composes both real sources for one customer. Never computes a
    combined "total receipts" figure across the two — they are different
    kinds of record (self-reported vs. Tally-verified) and summing them
    could double-count the same real payment."""
    from agent_core.customer_history.keys import compute_customer_key

    customer_key = compute_customer_key(client_name)
    manual_entries = get_manual_payment_entries(client_name)
    tally_events = get_tally_receipt_events(customer_key)
    return {
        "client_name": client_name,
        "customer_key": customer_key,
        "manual_entries": manual_entries,
        "manual_entries_note": MANUAL_ENTRIES_NOTE,
        "tally_vouchers": tally_events,
        "tally_vouchers_note": TALLY_VOUCHERS_NOTE,
        "bill_level_settlement_available": False,
        "bill_level_settlement_note": (
            "No source in this codebase links a receipt to a specific outstanding "
            "invoice/bill. Both lists above are customer-level records only."
        ),
    }
