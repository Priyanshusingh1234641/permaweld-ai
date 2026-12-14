# PermaBot data dictionary

Every table and column PermaBot can query, and what each one really
means. This is the ask-anything data layer: one read-only view per
business concept, over the already-synced Tally data.

**This file is generated.** Do not edit it by hand — edit the view
definitions in `agent_core/analytics_store/ask_views.py` and re-run
`python scripts/generate_permabot_data_dictionary.py`. The same text is
what the model is given in its system prompt, so there is only one copy
of the answer to "what does this column mean".

## How to read it

- Every figure is in rupees unless the column says otherwise, and every
  amount is **positive** — Tally's own sign conventions (purchase lines
  and creditor balances are negative in the source) are normalised in the
  view, not left for a query to remember.
- `fiscal_year` is the Indian April-March convention, e.g. `2026-27`
  means 1-Apr-2026 to 31-Mar-2027.
- A `NOTE:` line is a real, confirmed limitation of that data, not a
  disclaimer. Ignoring one produces a confident wrong answer — the
  purchase-lines note is the clearest example.
- `canonical_customer_id` is an internal join key. It is never shown to
  a user.

## The two rules that matter most

1. **Totals come from the voucher-level views.** `v_sales_vouchers` for
   sales, `v_purchase_vouchers` for purchases. Both were verified live
   against Tally's own Sales and Purchase Registers.
2. **Product detail comes from the line views.** `v_sales_lines` for
   which products sold to whom. Never build a *total* from
   `v_purchase_lines` — a majority of real purchase vouchers carry no
   stock line at all.

## Guardrails on querying

Queries run through `agent_core/analytics_store/sql_tool.py`, which
enforces, in code: SELECT only (DuckDB's own parser rejects everything
else), only the views below, one statement per call, no table functions,
no file or network access, a row cap, and a time limit. Every query —
allowed or refused — is appended to
`data/analytics_store/sql_query_log.jsonl`.

---


_Generated 2026-12-15 — 25 tables available._

```
TABLE v_customers — one row per real customer. The customer dimension. Join any voucher view to this on canonical_customer_id to get a real name.
  - canonical_customer_id: Stable internal id for this customer. Join key only — never show it to the user.
  - customer_name: The customer's real name, as first recorded. This is what an answer should show.
  - state: State from the matching Tally ledger; NULL when no ledger matched exactly (never guessed).
  - gstin: GSTIN from the matching Tally ledger; NULL when unknown.
  - first_seen: When this customer first appeared in our data (ISO timestamp).
  - last_seen: When this customer was last seen in our data (ISO timestamp).
  NOTE: Excludes our own bank/cash/internal ledgers, so a 'top customers' ranking can never include one.

TABLE v_suppliers — one row per supplier/vendor ledger. The supplier dimension. Use this for any 'who are our suppliers/vendors' question.
  - supplier_name: The supplier's real ledger name in Tally.
  - tally_group: The supplier's immediate Tally group (a named trade-creditor sub-group, usually).
  - state: State from the Tally ledger; NULL when unknown.
  - gstin: GSTIN from the Tally ledger; NULL when unknown.
  - amount_we_owe: Current amount we owe this supplier, in rupees, as a POSITIVE number (Tally stores a creditor balance as negative; normalised here).
  NOTE: Membership resolves the full Tally group hierarchy, so a supplier nested under a sub-group is included and a customer is always excluded.
  NOTE: amount_we_owe is a CURRENT balance only — it has no history and cannot answer 'as of a past date'.
  NOTE: For 'top suppliers by purchase value' use v_purchase_vouchers (purchases actually booked), NOT this balance.

TABLE v_products — one row per stock item (SKU). The product dimension, including the product GROUP/family (OMEGA, MAGNA, VALVES, ...).
  - product_name: The stock item's real name in Tally, e.g. 'OMEGA 85 5KG'.
  - product_group: Tally's own stock group — the product family (OMEGA, MAGNA, VELPLEX, Finalloy, TLV Traps, VALVES, CTRL, CORIUM, ZETA LUBE, COATING PAINT, Primary, Services). 'Unclassified' when Tally has no group for the item.
  - base_units: The item's unit of measure (KGS, No's, TUBE, ...). Quantities of different units must never be summed together.
  - opening_qty: Quantity on hand when the books opened.
  - opening_value: Value of the opening quantity, in rupees.
  - closing_qty: Current quantity on hand.
  - closing_value: Current value on hand, in rupees.
  NOTE: 'Omega Magna' is not a Tally group — it means OMEGA and MAGNA combined (owner decision). Filter product_group IN ('OMEGA','MAGNA').
  NOTE: Service items (product_group = 'Services') have no real physical stock; their closing value is zero or null by design.

TABLE v_sales_lines — one row per sales-invoice LINE ITEM. Product-level sales. Use for any question about WHICH products sold, to whom, in what quantity.
  - sale_date: Invoice date, 'YYYY-MM-DD'.
  - fiscal_year: Indian fiscal year this date falls in, e.g. '2026-27' (April-March).
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally invoice/voucher number.
  - customer_name: The customer's real name.
  - canonical_customer_id: Join key only — never shown to the user.
  - product_name: Stock item sold.
  - product_group: Product family (see v_products.product_group).
  - base_units: Unit of measure for qty.
  - qty: Quantity sold on this line, in base_units.
  - rate: Rate as Tally displays it, e.g. '6598.00/KGS'. Text, not a number — do not sum it.
  - line_value: Line value in rupees, positive. Generally GST-exclusive.
  - voucher_taxable_value: Total taxable value of the WHOLE voucher this line belongs to.
  - voucher_gst: Total GST on the WHOLE voucher (CGST+SGST+IGST+cess).
  - line_gst_allocated: This line's share of voucher_gst, allocated in proportion to line_value. EXACT only when every line on the voucher carries the same GST rate; an approximation otherwise. Tally does not store GST per line.
  - place_of_supply: State of supply recorded on the voucher.
  NOTE: For a TOTAL SALES figure use v_sales_vouchers instead — this line table omits service-only invoices that have no stock line, and so under-reports a period total.
  NOTE: This view IS the right source for 'which product', 'which customer bought which product', quantity, and product-group breakdowns.
  NOTE: Never sum qty across different base_units — group by product or product_group first.

TABLE v_sales_vouchers — one row per sales voucher (invoice). THE authoritative total-sales source. Use for every 'how much did we sell' / 'top customers' / period-comparison question.
  - sale_date: Invoice date, 'YYYY-MM-DD'.
  - fiscal_year: Indian fiscal year, e.g. '2026-27'.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally invoice/voucher number.
  - voucher_type: Tally voucher type, e.g. 'Sales'.
  - customer_name: The customer's real name. ALWAYS populated — it falls back to the voucher's own party name when identity matching found nothing. Safe to group and match customers on.
  - canonical_customer_id: Join key only — never shown to the user. Populated for every voucher with a real customer since the 2026-12-13 identity fix; NULL only where there genuinely is no customer, e.g. a cash sale whose party is the Cash ledger.
  - customer_state: Customer's state, where known.
  - sales_value: Invoice value in rupees, positive. This is the figure that matches Tally's own Sales Register.
  - taxable_value: Taxable value of this voucher; NULL when the voucher has no detail record.
  - cgst_amount: CGST on this voucher.
  - sgst_amount: SGST/UTGST on this voucher.
  - igst_amount: IGST on this voucher.
  - gst_amount: Total GST on this voucher (CGST+SGST+IGST+cess).
  - place_of_supply: State of supply recorded on the voucher.
  NOTE: sales_value was independently verified live against Tally's own Sales Register (2026-12-02) and matches exactly for a given period/customer/state.
  NOTE: This view has NO product breakdown — for product questions use v_sales_lines.
  NOTE: CUSTOMER COHORTS (lost / new / reduced customers): canonical_customer_id and customer_name now agree, so either may be used to compare two periods' customer sets. This was NOT true before the identity mapping was fixed on 2026-12-13, when 557 of 1,678 sales vouchers (33%) carried a NULL id and an id-based cohort reported 132 lost customers against the correct 96 — including one of the largest accounts, which was actively buying at the time. Verified after the fix: the lost and gained cohorts are identical computed either way, to the rupee.
  NOTE: CUSTOMER COHORTS, the trap that remains: use NOT EXISTS, never NOT IN (SELECT ...). A handful of vouchers legitimately have no customer — a cash sale's party is the Cash ledger, not a customer — and NOT IN against a column holding even one NULL returns ZERO ROWS, silently. The query looks like it ran and appears to prove nobody was lost. Verified 2026-12-13 on this exact data, both before and after the fix.
  NOTE: Branch and location suffixes are SEPARATE customers, deliberately. The example is written with a MADE-UP name on purpose (this text is generated into a committed document): 'EXAMPLE CHEMICALS LIMITED - PLANT A' and '- PLANT B' are two customers, not one, and the same holds for every real group in this data that has several sites. Only spelling is normalised (LTD/LIMITED, PVT/PRIVATE, punctuation, '&'/'and'), never a location. Do not sum branches into a parent company unless the question explicitly asks for the group total, and say so when you do.
  NOTE: Sales returns (credit notes) are NOT deducted here. v_sales_returns holds them separately.
  NOTE: The tax columns here (taxable_value, cgst/sgst/igst, gst_amount, place_of_supply) are joined from the voucher's detail record and are NULL for a voucher that has none — so a GST TOTAL built from this view is incomplete. Use v_sales_tax for any GST figure; these columns are here only so a per-invoice answer can show tax alongside the invoice value.

TABLE v_sales_tax — one row per sales voucher that has a detail record. THE authoritative GST source for sales. Use for any question about GST, CGST/SGST/IGST, taxable value, or place of supply.
  - sale_date: Invoice date, 'YYYY-MM-DD'.
  - fiscal_year: Indian fiscal year, e.g. '2026-27'.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally invoice/voucher number.
  - customer_name: The customer's real name.
  - canonical_customer_id: Join key only — never shown to the user.
  - party_gstin: The customer's GSTIN as recorded on this invoice.
  - place_of_supply: State of supply recorded on this invoice.
  - taxable_value: Taxable value of this invoice, in rupees (the sum of its stock lines).
  - cgst_amount: CGST charged on this invoice.
  - sgst_amount: SGST/UTGST charged on this invoice.
  - igst_amount: IGST charged on this invoice.
  - cess_amount: Cess charged on this invoice.
  - gst_amount: Total GST on this invoice (CGST+SGST+IGST+cess).
  - voucher_total: The party-ledger total of this invoice, in rupees (taxable value plus tax plus any rounding).
  - line_count: How many stock lines this invoice has. Zero means a service-only or cancelled-shaped voucher.
  NOTE: Tally holds GST per VOUCHER, never per stock line — these are the real recorded ledger amounts, never derived from a tax rate.
  NOTE: Cancelled vouchers are excluded.
  NOTE: Covers only vouchers that have a detail record. Confirmed live 2026-12-06: this is 1,570 of 1,655 sales vouchers, and ONE non-cancelled detail record has no voucher-level counterpart at all (PMB/26-27/CM-012) — so a GST total from here can differ slightly from one built by joining v_sales_vouchers. Use THIS view for a GST figure, and say it is GST on invoices that carry tax detail.
  NOTE: For a total SALES figure use v_sales_vouchers — not voucher_total here, which covers the narrower population above.

TABLE v_purchase_tax — one row per purchase voucher that has a detail record. THE authoritative input-GST source. Use for any question about input GST or GST credit on purchases.
  - purchase_date: Purchase voucher date.
  - fiscal_year: Indian fiscal year.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally voucher number.
  - supplier_name: The supplier's ledger name on the voucher.
  - party_gstin: The supplier's GSTIN as recorded on this voucher.
  - place_of_supply: State of supply recorded on this voucher.
  - taxable_value: Taxable value of this voucher, in rupees.
  - cgst_amount: Input CGST on this voucher.
  - sgst_amount: Input SGST/UTGST on this voucher.
  - igst_amount: Input IGST on this voucher.
  - gst_amount: Total input GST on this voucher.
  - voucher_total: The party-ledger total of this voucher, in rupees.
  - line_count: How many stock lines this voucher has. Zero is common for purchases here — see v_purchase_lines' warning.
  NOTE: Covers only purchase vouchers that have a detail record (90 of 105, confirmed live 2026-12-06), and three of those have no voucher-level counterpart in v_purchase_vouchers. Use THIS view for an input-GST figure and say it covers vouchers carrying tax detail.
  NOTE: For a total PURCHASES figure use v_purchase_vouchers.

TABLE v_sales_returns — one row per credit note (sales return). Sales returns. Subtract from v_sales_vouchers only when the question explicitly asks for net sales.
  - return_date: Credit note date.
  - fiscal_year: Indian fiscal year.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Credit note number.
  - customer_name: The customer's real name.
  - canonical_customer_id: Join key only.
  - return_value: Value returned, in rupees, positive.
  NOTE: Few in number — state the count alongside any net-sales figure built from these.

TABLE v_purchase_vouchers — one row per purchase voucher. THE authoritative total-purchases source, and the right source for 'top suppliers by purchase value'.
  - purchase_date: Purchase voucher date.
  - fiscal_year: Indian fiscal year.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally voucher number.
  - voucher_type: Tally voucher type, e.g. 'Purchase'.
  - supplier_name: The supplier's real ledger name, exactly as Tally holds it on the voucher.
  - purchase_value: Voucher value in rupees, positive. Matches Tally's own Purchase Register.
  - taxable_value: Taxable value of this voucher; NULL when the voucher has no detail record.
  - gst_amount: Total input GST on this voucher.
  NOTE: purchase_value was independently verified against a live Tally Purchase Register pull (2026-11-10) and matches exactly.
  NOTE: supplier_name here is the raw voucher party name. Join to v_suppliers on supplier_name for group/state/GSTIN, but do NOT inner-join for a ranking — a real supplier can be absent from that dimension and would be silently dropped.
  NOTE: This view has NO product breakdown — use v_purchase_lines, and read its warning first.

TABLE v_purchase_lines — one row per purchase-voucher LINE ITEM. Product-level purchases. READ THE WARNING: this covers only a minority of real purchase vouchers.
  - purchase_date: Purchase voucher date.
  - fiscal_year: Indian fiscal year.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally voucher number.
  - supplier_name: The supplier's raw ledger name on the voucher.
  - product_name: Stock item purchased.
  - product_group: Product family.
  - base_units: Unit of measure for qty.
  - qty: Quantity purchased, in base_units.
  - line_value: Line value in rupees, positive (Tally stores purchase line amounts as negative; normalised here).
  NOTE: WARNING, confirmed live: a MAJORITY of this business's real purchase vouchers are booked as plain ledger entries with no stock line at all, so a total built from this view under-reported a full fiscal year by about 77%. Never use this view for a purchase TOTAL — use v_purchase_vouchers.
  NOTE: Only use this view when the question genuinely needs purchased-product detail, and say plainly that it covers only vouchers that carry a stock line.

TABLE v_receipts — one row per receipt voucher (money received). Collections received from customers.
  - receipt_date: Date money was received.
  - fiscal_year: Indian fiscal year.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally voucher number.
  - customer_name: Who paid. Falls back to the raw party name when unresolved.
  - canonical_customer_id: Join key only.
  - receipt_value: Amount received, in rupees, positive.
  NOTE: A receipt is not tied to a specific invoice in this data — never claim which invoice a receipt settled.

TABLE v_payments — one row per payment voucher (money paid out). Payments we made (to suppliers, expenses, statutory dues).
  - payment_date: Date money was paid.
  - fiscal_year: Indian fiscal year.
  - month: Calendar month, 'YYYY-MM'.
  - voucher_no: Tally voucher number.
  - paid_to: The ledger paid — a supplier, an expense head, or a statutory ledger. Not necessarily a supplier.
  - payment_value: Amount paid, in rupees, positive.
  NOTE: paid_to mixes suppliers, expenses and statutory dues. Join to v_suppliers on paid_to = supplier_name when the question is specifically about supplier payments.

TABLE v_outstanding_bills — one row per outstanding customer bill. THE receivables source. Tally's own Bills Receivable report, bill-wise and party-wise with Tally's own ageing. Use for every 'who owes us' / 'outstanding' / 'overdue' / 'ageing' question.
  - customer_name: Who owes the money.
  - canonical_customer_id: Join key only.
  - bill_reference: The bill/invoice reference the amount is pending against.
  - amount_pending: Amount still pending on this bill, in rupees, positive.
  - due_date: When this bill was due.
  - overdue_days: Days overdue, as Tally itself computed it for the report. Clamped at 0 for a bill not yet due.
  - ageing_bucket: One of '0-30', '30-60', '60-90', '90-180', '180-360', '360+'. Every bill is in exactly one.
  - ageing_sort: 1-6, matching ageing_bucket. ORDER BY this, never by the label (alphabetical order puts '0-30' after '180-360').
  NOTE: This is Tally's own Bills Receivable report, reduced to the latest sync of the CURRENT company — it ties back to that report to the paisa. There is no Excel source for outstanding and has not been since 2026-11-05.
  NOTE: CURRENT position only, as of the last sync — overdue_days does not advance on its own and this cannot answer 'outstanding as of a past date'. Always state the sync date (see v_data_freshness).
  NOTE: THIS IS THE DETAIL, NOT THE HEADLINE (owner decision, 2026-12-07, until the accountant confirms). The headline outstanding figure is Tally's Balance Sheet ledger balance — see v_outstanding_reconciliation. Lead with that, then use these bills and their ageing as the breakdown beneath it.

TABLE v_receivables_overdue_by_customer — one row per customer who owes us anything. THE READY ANSWER for 'who owes us money for more than 90 days, and how much'. One row per customer with the 90+/180+/360+ overdue amounts already added up, so that question is ONE query with no grouping, no bucket arithmetic and no second round trip.
  - customer_name: Who owes the money.
  - amount_outstanding: Everything this customer owes, overdue or not, in rupees.
  - amount_overdue_90_plus: Of that, how much has been overdue for 90 days or more. This is the figure the '90 days' question asks for.
  - amount_overdue_180_plus: Of that, how much has been overdue for 180 days or more.
  - amount_overdue_360_plus: Of that, how much has been overdue for 360 days or more.
  - bills: How many bills are pending for this customer.
  - bills_overdue_90_plus: How many of those bills are 90 days or more overdue.
  - oldest_overdue_days: Days overdue on this customer's oldest pending bill.
  NOTE: For 'who owes us for more than 90 days': SELECT customer_name, amount_overdue_90_plus FROM v_receivables_overdue_by_customer WHERE amount_overdue_90_plus > 0 ORDER BY amount_overdue_90_plus DESC. That is the whole query - do not rebuild it from v_outstanding_bills bucket by bucket.
  NOTE: IF YOU QUOTE A TOTAL, SELECT IT: add SUM(amount_overdue_90_plus) and COUNT(*) to the same query. Do not add the column up yourself - a hand-summed headline was Rs 17,830 short of its own correct table on 2026-12-15.
  NOTE: The 90+ cut is the SAME ladder as v_outstanding_bills' ageing_bucket: 90 days or more covers the '90-180', '180-360' and '360+' bands exactly, so the two views can never disagree about which bills are 90+ overdue.
  NOTE: Same source and same limits as v_outstanding_bills: Tally's own Bills Receivable report, CURRENT position only as of the last sync. overdue_days does not advance on its own, so this cannot answer 'what was 90+ overdue last month'. State the sync date (see v_data_freshness).
  NOTE: THIS IS THE DETAIL, NOT THE HEADLINE. The headline receivables figure is Tally's Balance Sheet ledger balance - see v_outstanding_reconciliation. This view is the per-customer breakdown beneath it, and bill-wise amounts here need not sum to that headline.
  NOTE: Use v_outstanding_bills when the question needs individual BILLS (which invoice, which due date). Use this view when it needs a per-customer TOTAL.

TABLE v_outstanding_ledger — one row per customer ledger. Ledger-level receivables — broader coverage than bill-wise, but with no ageing.
  - customer_name: The customer's Tally ledger name.
  - tally_group: The ledger's immediate Tally group.
  - state: State on the ledger, where known.
  - amount_outstanding: Current amount owed to us, in rupees, positive.
  NOTE: Already scoped to Sundry Debtors through the real Tally group hierarchy, so a supplier/creditor can never appear in a 'who owes us' ranking.
  NOTE: CURRENT balance only — no history, NO AGEING. For ageing, and for the receivables figure generally, use v_outstanding_bills.
  NOTE: Secondary. Owner instruction 2026-12-06: outstanding answers come from Tally's Bills Receivable report (v_outstanding_bills). This ledger view remains only for a per-ledger balance question, and its sum (Rs 1,23,98,900.68) is a third figure again — close to, but not identical with, both the bill-wise total and the Balance Sheet line.

TABLE v_payable_bills — one row per outstanding supplier bill. THE payables source. Tally's own Bills Payable report, bill-wise and party-wise with ageing. Use for every 'what do we owe' / 'payables' question.
  - supplier_name: Who we owe.
  - bill_reference: The bill reference.
  - amount_pending: Amount still pending, in rupees, positive.
  - due_date: When the bill was due.
  - overdue_days: Days overdue, as Tally itself computed it. Clamped at 0 for a bill not yet due.
  - ageing_bucket: Same six bands as v_outstanding_bills.
  - ageing_sort: 1-6, matching ageing_bucket. ORDER BY this, never by the label.
  NOTE: This is Tally's own Bills Payable report, reduced to the latest sync of the CURRENT company — it ties back to that report to the paisa.
  NOTE: THIS IS THE DETAIL, NOT THE HEADLINE (owner decision, 2026-12-07). The headline payables figure is Tally's Balance Sheet 'Sundry Creditors' line (Rs 17,62,601.65); this bill-register total (Rs 88,58,383.32) is several times larger. BOTH come straight from Tally and they disagree inside Tally, not in this app. Lead with the ledger balance from v_outstanding_reconciliation, show these bills as the detail, and always state the difference.
  NOTE: CURRENT position only, as of the last sync.

TABLE v_outstanding_reconciliation — one row per side (receivables, payables). THE headline outstanding figure next to the bill-register figure, with the difference named. Use this for any 'what is our total outstanding / what do we owe' question.
  - side: 'Receivables' (money owed to us) or 'Payables' (money we owe).
  - tally_report: Which Tally report the bill-wise figure comes from.
  - balance_sheet_group: The Balance Sheet group the ledger balance comes from.
  - bill_count: How many open bills Tally's bill register lists.
  - bill_wise_total: The bill-register total, in rupees. Exact to Tally's own report. This is the DETAIL figure.
  - ledger_balance: Tally's own Balance Sheet group total — each party ledger's net closing balance.
  - unadjusted_on_account: bill_wise_total minus ledger_balance: money received or paid on account but not yet allocated against a specific bill (pending the accountant's confirmation).
  - headline_outstanding: THE figure to lead with. Equals ledger_balance while the headline source is the ledger balance (owner decision, 2026-12-07).
  - ledger_synced_at: When the Balance Sheet figure was last synced from Tally.
  NOTE: HEADLINE RULE, owner decision 2026-12-07, until the accountant confirms: lead with headline_outstanding (the LEDGER BALANCE). Present bill_wise_total and the ageing as the DETAIL beneath it, never as the headline.
  NOTE: Whenever you give a total, show the reconciling line: 'Bill-wise pending <bill_wise_total> - unadjusted on-account/advances <unadjusted_on_account> = Ledger balance <ledger_balance>'.
  NOTE: Receivables reconcile to within about 0.8%. Payables do not — the bill register is several times the ledger balance (measured 2026-12-06). That is a real disagreement inside Tally's own reports, not an error in this app; say so whenever you quote a payables figure.

TABLE v_stock — one row per stock item. Current stock position per item, with movement in and out derived from real vouchers.
  - product_name: Stock item name.
  - product_group: Product family.
  - base_units: Unit of measure for every quantity in this row.
  - opening_qty: Quantity on hand when the books opened.
  - qty_purchased: Total quantity purchased across ALL recorded purchase LINES, for all time.
  - qty_sold: Total quantity sold across ALL recorded sales LINES, for all time.
  - closing_qty: Current quantity on hand, as Tally reports it.
  - closing_stock_value: Current value on hand, in rupees.
  NOTE: closing_qty is Tally's own figure, NOT opening + purchased - sold. Those will not reconcile, for two real and confirmed reasons: purchase LINES cover only a minority of purchase vouchers, and qty_purchased/qty_sold are all-time totals rather than the current book period. Never present a derived balance as the stock position — closing_qty is the stock position.
  NOTE: Quantities are in base_units and must never be summed across different units.

TABLE v_gst_monthly — one row per calendar month. Output (sales) vs input (purchase) GST per month.
  NOTE: Column names come straight from agent_core.tally_history.gst_extraction's own monthly summary; run a small SELECT * LIMIT 3 first if you need to see them.

TABLE v_quotations — one row per quotation. Quotations we issued. Tally holds none of this — it comes from this app's own quotation log.
  NOTE: Column names come from this app's own quote log; run a small SELECT * LIMIT 3 first if you need to see them.

TABLE v_tenders — one row per tender / awarded PO. Tenders and awarded purchase orders. Tally holds none of this.
  NOTE: Column names come from this app's own tender workbook; run a small SELECT * LIMIT 3 first if you need to see them.

TABLE v_fiscal_years — one row per fiscal year with sales data. Which fiscal years actually have data, and the real date range covered by each. Check this before answering any year-wise question.
  - fiscal_year: Indian fiscal year, e.g. '2026-27'.
  - first_sale_date: Earliest sales voucher date in this fiscal year.
  - last_sale_date: Latest sales voucher date in this fiscal year — for the current year this is how far the data actually goes.
  - voucher_count: Number of sales vouchers in this fiscal year.
  - sales_value: Total sales value for this fiscal year, in rupees.
  NOTE: A fiscal year whose last_sale_date is before the end of March is INCOMPLETE. Say so when comparing it with a full year.

TABLE v_data_freshness — one row per underlying table. How current each source is. Use this for the 'Tally data up to <date>' line every answer must carry.
  - table_name: Which underlying table this row describes.
  - source: Where that table's data came from.
  - updated_at: When that source last produced data (ISO timestamp); NULL when it has never synced.
  - row_count: How many rows that table currently holds.
  - rebuilt_at: When this analytics store was last rebuilt.
  NOTE: updated_at is a SYNC timestamp, not a business date. For 'Tally data up to <date>' use MAX(sale_date) FROM v_sales_vouchers instead — that is the real latest recorded voucher.

TABLE v_import_shipments — one row per import shipment. Import shipments with their landed cost, customs duty and the exchange rate written on the voucher. THE source for 'what did this shipment cost us' and for anything about the rupee/dollar effect on import cost.
  - order_no: The shipment/order number, parsed from the voucher narration. The ONLY link between a shipment and its freight/clearing journals. NULL when the narration states none.
  - voucher_no: Tally purchase voucher number for the supplier invoice.
  - shipment_date: Voucher date, 'YYYY-MM-DD'.
  - month: Calendar month, 'YYYY-MM'.
  - fiscal_year: Indian fiscal year, e.g. '2026-27'.
  - supplier_name: The foreign supplier's ledger name.
  - usd_amount: USD invoice value, read verbatim from the narration. NULL when not stated.
  - exchange_rate: The USD/INR rate the business itself wrote on the voucher. NULL when the narration states none - never a market rate and never interpolated.
  - implied_rate: invoice_inr / usd_amount. A cross-check on exchange_rate, not a replacement: they differ legitimately when the narration's USD figure is gross of a rebate.
  - invoice_inr: Supplier invoice value in rupees, positive.
  - customs_duty: Customs duty on this shipment, from the voucher's own duty ledger.
  - freight: Freight booked on the purchase voucher itself.
  - clearing_and_carriage: Clearing + carriage inward from the journals whose narration names this order number. ZERO means none were matched, not that none were paid.
  - landed_cost: invoice_inr + customs_duty + freight + clearing_and_carriage. Recoverable input GST is deliberately EXCLUDED - it is credited back and is not a cost of the goods.
  - fx_booked_by_tally: The realised exchange difference Tally itself booked on this voucher.
  - clearing_journal_count: How many freight/clearing journals were matched to this shipment.
  - has_stock_lines: Whether the purchase voucher carries any stock line. FALSE for every real import - which is why quantity per item is not in Tally.
  NOTE: THE CRITICAL LIMITATION: not one import voucher carries a stock line, so this view has NO quantity and NO per-item breakdown. Landed cost PER UNIT cannot be computed from Tally - it needs the company-filled landed_costs.xlsx. Never divide landed_cost by anything from v_purchase_lines to invent one.
  NOTE: Tally is not configured for multi-currency here: the currency master holds one record named '?'. exchange_rate exists ONLY because the business writes it in the narration, and 2 of 20 shipments state none.
  NOTE: There is no batch number, no bill of entry and one single godown, so a SALE CANNOT BE TRACED to the shipment it came from. Any 'contribution on this shipment' is the period's sales of the items that shipment brought, never lot-wise profit.
  NOTE: Clearing booked in journals that name no order number is NOT spread across shipments - it is left out, because allocating it would move real money onto lots that may not have incurred it. Say so when quoting a landed cost.

TABLE v_product_cost — one row per stock item we can cost. What one unit of a product costs us, and WHICH METHOD produced that figure. Join to sales to get contribution. An item ABSENT from this view has no cost anywhere.
  - product_name: Stock item name, as Tally spells it.
  - cost_per_unit: What one unit costs us, in rupees.
  - cost_method: Which source produced cost_per_unit. One of: 'tally_stock_valuation_rate' — Tally's OWN stock valuation rate for the item (its average cost, or FIFO on some items; Tally records which per item). This is the source behind every costed product in the store today, and it appears to EXCLUDE customs duty, which is booked to its own ledger rather than into stock value, so contribution on an imported item is somewhat overstated. 'landed_cost_template' — supplier invoice plus duty, freight and clearing from the company-filled sheet, divided by the units received; the only source that includes duty. 'purchase_line_weighted_average' — what we paid per unit on purchase invoices that list the item, also EXCLUDING duty and freight.
  - cost_method_label: The method in plain English. Show it next to any figure built from this.
  - allocation: 'exact', or 'allocated_by_value' when a shipment's charges had to be split across its items.
  - is_estimate: TRUE when a shipment's charges had to be split across its items by value. NOTE this flag is NARROWER than the word 'estimate' in an answer: a cost_method of 'tally_stock_valuation_rate' is ALWAYS an estimate too (it is a valuation rate, not this sale's actual cost, and it excludes duty), even though is_estimate is false for it. Every figure built on that method must carry the sentence 'estimate — cost from Tally average cost as of <date>'.
  - units_basis: How many units the average was computed over - a one-unit basis is a weak average.
  - source_note: Which shipments or purchase lines produced this cost.
  NOTE: ABSENCE IS THE ANSWER for most of the business: roughly half of a quarter's sales value is for items with NO row here, because imports carry no stock lines. A LEFT JOIN is correct; an inner join silently drops them and makes contribution look like it covers everything.
  NOTE: WHICH METHOD IS ACTUALLY IN USE TODAY: every costed product in this store rests on 'tally_stock_valuation_rate'. No landed-cost row is complete yet, so 'landed_cost_template' produces nothing at present. A margin quoted from this view is therefore an ESTIMATE by default, not an exact cost.
  NOTE: Neither 'tally_stock_valuation_rate' nor 'purchase_line_weighted_average' includes customs duty, and duty runs about 30% of invoice value on these imports - so a contribution built on either is OVERSTATED on imported goods. Only 'landed_cost_template' includes duty, freight and clearing. Always say which method a figure used.
  NOTE: This is a CURRENT valuation/average per item, not the cost as at a past date. It cannot answer 'what did this cost us last year', and the date it is current to is the last stock sync, not the end of the period being reported - state that date with any figure built from it.
```
