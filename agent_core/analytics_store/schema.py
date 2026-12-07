"""DuckDB table definitions for the analytics store.

Every table is created from a pandas DataFrame at rebuild time (DuckDB
infers column types from the DataFrame) rather than a hand-written CREATE
TABLE with explicit types — the source data's own shape (and, for
Tally-sourced tables, agent_core.tally_history's already-normalized
fields) decides the schema, not a second, possibly-drifting copy of it
here. This module exists to name the tables in one place and document
what each one is, not to define column types.
"""
from __future__ import annotations

TABLES: dict[str, str] = {
    "sales": "One row per sales voucher (date, voucher_no, party, canonical_customer_id, vch_type, amount).",
    "purchase": "One row per purchase voucher — same shape as sales.",
    "receipt": "One row per receipt voucher — same shape as sales.",
    "sales_detail_lines": "One row per sales-voucher line item (product-level, for Omega/Magna-style grouping).",
    "purchase_detail_lines": "One row per purchase-voucher line item — same shape as sales_detail_lines.",
    "ledger_master": "Every Tally ledger (customers, vendors, expense heads, ...), opening/closing balance parsed to numeric.",
    "ledger_outstanding": "Ledger-level ($ClosingBalance) Sundry Debtor/Creditor balances — the pre-existing substitute for bill-wise outstanding.",
    "outstanding": "Bill-wise outstanding (\"Bills Receivable\"), via the Part 2 _parse_outstanding() schema fix — party/ref_no/pending/due_date/overdue_days.",
    "stock_item_current": "Current stock position per item ($ClosingBalance), quantity/unit/value parsed to numeric.",
    "stock_item_master": "Stock item master list (opening balance as of books-open), quantity/unit/value parsed to numeric.",
    "tenders": "Tenders + awarded POs (data/desk2_tender) — Tally holds none of this.",
    "quotations": "Quotation log (data/quotations/quote_log.json) — Tally holds none of this.",
    "dispatch": "Dispatch log (data/dispatch_log.json) — thin today; see loaders.load_dispatch()'s own note.",
    "payment": "One row per payment voucher — same shape as sales.",
    "sales_return": "One row per Credit Note (sales return) voucher — same shape as sales.",
    "purchase_return": "One row per Debit Note (purchase return) voucher — same shape as sales.",
    "journal": "One row per journal voucher — same shape as sales.",
    "gst_monthly": "Output vs. input GST per calendar month (agent_core.tally_history.gst_extraction).",
    "payable": "Bill-wise Bills Payable (Sundry Creditors) — the mirror of `outstanding`.",
    # PermaBot "answer any business question" tables, 2026-12-06.
    "customers": "One row per REAL canonical customer (customer_identity store) — canonical_customer_id -> customer_name, plus state/GSTIN where a Tally ledger matches exactly. The join table a by-customer SQL answer needs.",
    "suppliers": "One row per Tally ledger resolving to the Sundry Creditors side of the real group hierarchy — our suppliers/vendors. There was no supplier concept in this store before.",
    "products": "One row per real Tally stock item: product_group (Tally's own stock-group hierarchy), base_units, opening/closing quantity and value. The per-SKU dimension table.",
    "sales_tax": "One row per sales voucher: taxable_value, cgst/sgst/igst/cess amounts, voucher_total, place_of_supply — read straight off the voucher's own ledger_entries. Tally holds GST per VOUCHER, never per inventory line.",
    "purchase_tax": "One row per purchase voucher — same shape as sales_tax.",
    "balance_sheet_totals": "Tally's own Balance Sheet group totals (Sundry Debtors / Sundry Creditors) per company, with the sync timestamp. Since 2026-12-07 the Sundry Debtors figure is the HEADLINE outstanding number.",
    "sync_freshness": "One row per table above: source, updated_at, row_count — the single place freshness badges read from.",
}
