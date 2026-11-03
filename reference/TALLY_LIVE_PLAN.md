# Tally Live Connection — Audit + Plan

MASTER TASK v3, Part 1, discovery deliverable #6. Read-only research; no code changed.

## 1. Connection method today

**XML over HTTP to TallyPrime's own built-in server, port 9000.** Confirmed in both connector
files (`tally_mcp.py` line 11: "XML over HTTP → Tally Port 9000"; `utils/tally_connector.py`
lines 1–9). Not ODBC. Not file-based export. A plain `requests.post()` with
`Content-Type: text/xml` to `http://{host}:{port}` (default `localhost:9000`), carrying a
`<ENVELOPE>` request body; Tally returns an `<ENVELOPE>` XML response synchronously.

There are **two separate, non-sharing connector modules** that both speak this same protocol:
- `utils/tally_connector.py` — the mature one. Config file-based (`data/tally_config.json`,
  `{"host": "localhost", "port": 9000}`), `pandas.DataFrame` return values, a generic
  `_fetch_collection_rows()` TDL-Collection helper reused by every master-data fetcher, plus
  dedicated raw-XML parsers for vouchers/stock/outstanding that were each **debugged against a
  real TallyPrime instance this session's history** (see the large inline comments — the actual
  tag names this TallyPrime version returns turned out to differ from Tally's documented
  defaults for Stock Summary, Bills Receivable, and voucher ledger-entry tags; all three were
  silently returning empty/zero before being fixed and reconfirmed live).
- `tally_mcp.py` — a second, independent connector with the same `_post_xml()`/port-9000 pattern,
  built as an MCP-style tool registry (`TOOLS`/`TOOL_MAP`/`execute_tool()`) for a Claude agent to
  call directly. Shares the same `data/tally_config.json`. Its own header comment explicitly notes
  it shares **no code** with `utils/tally_connector.py` despite fixing the identical bug
  (ledger-entries tag name) independently. This is real duplication — Part 2 should pick one
  (`utils/tally_connector.py` is the more complete, more live-tested one) as the single source of
  truth, or have `tally_mcp.py`'s tools call into it instead of re-implementing parsing.

## 2. What's pulled today vs. scaffolded-but-unverified

**Live-verified working** (per `utils/tally_connector.py`'s own inline comments, each citing a
real confirmed response this session's history):
- Company name (`get_company_name()`, via a custom read-only TDL Collection — the documented
  "List of Companies" report doesn't exist in this TallyPrime version)
- Sales / Purchase / Receipt / Payment / Journal / Contra / Credit Note (sales return) / Debit
  Note (purchase return) vouchers — summary (`fetch_*_live()`) and full line-level detail
  (`fetch_voucher_register_detail_live()`, including every ledger line + every inventory line +
  narration + reference) via the same "Voucher Register" report, filtered by
  `VOUCHERTYPENAME`
- Stock Summary (`fetch_stock_live()`) — **grouped by Stock Group** ("OMEGA", "MAGNA", "CTRL"
  etc.) in this TallyPrime configuration, **not by individual stock item** — a real reporting
  limitation, not a bug; item-level current balances are fetched separately via
  `fetch_stock_item_current_balances_live()` (Tally's native `$ClosingBalance`/`$ClosingValue`/
  `$ClosingRate` fields on the `StockItem` object type)
- Bills Receivable / outstanding (`fetch_outstanding_live()`)
- Master data: Company, Group, VoucherType, StockGroup, StockCategory, Unit, Godown, CostCentre,
  CostCategory, Currency, TaxUnit, Ledger (chart of accounts — Tally has no separate
  customer/supplier object; Sundry Debtors/Creditors are ledger groups within this collection),
  StockItem (master + opening balances, + current balances separately)

**Scaffolded but explicitly marked unverified** (`tally_connector`'s own `_unverified_tag_names`
flag in the return dict, and matching comments in `tally_mcp.py`):
- `get_ledger_balance()` (opening/closing balance, debit/credit totals) — REPORTNAME "Ledger" and
  field names `OPENINGBALANCE`/`CLOSINGBALANCE`/`DEBITOTAL`/`CREDTOTAL` were never confirmed
  against a real response; given this TallyPrime version's track record (3 other reports already
  turned out to use different tags than documented), treat any current result as unverified.
- `get_profit_loss()` — same caveat; REPORTNAME "Profit and Loss" and fields `REVENUE`/`EXPENSE`
  never confirmed live.

**`tally_mcp.py`'s 6 tools** (`get_sales_register`, `get_outstanding_bills`, `get_stock_summary`,
`get_purchase_register`, `get_ledger_balance`, `get_profit_loss`) are registered for a Claude
agent to call (`agent_core/llm/tools.py` references this module) but duplicate the above — same
live-verified/unverified split applies since the bug history (ledger-entries tag, Bills
Receivable returning a bare empty envelope, Stock Summary's real shape) is documented identically
in both files, confirmed fixed independently in each.

## 3. Write paths to Tally — **none found**

Grepped both connector files and all of `agent_core/tally_history/` for any import/alter/create/
delete/write request shape. Every single request across both files uses
`<TALLYREQUEST>Export Data</TALLYREQUEST>` or `<TALLYREQUEST>EXPORT</TALLYREQUEST>` +
`<TYPE>DATA</TYPE>` — Tally's read-only report-export request. **No `Import Data`, no `ALTER`, no
`CREATE`, no `DELETE` request is sent anywhere in this codebase.** This is also explicitly
asserted by a real test (`tests/test_phase100_tally_readonly_connection.py`,
`TestGetCompanyNameNeverSendsAWriteRequest`), which captures the real outgoing XML and asserts
none of those forbidden tokens appear. The handful of "write" mentions found in
`agent_core/tally_history/*.py` are all about writing to this app's **own** local
`TallyHistoricalStore` (an isolated, additive JSON store under `data/`) — never to Tally itself.

**Conclusion: Tally is already read-only in this codebase today, with no disable needed** — there
is nothing to flag/turn off per global rule 5.

## 4. Schedule — none today, fully manual/on-demand

`fastapi_service/routers/tally_connect.py` exposes `GET /status`, `POST /config`,
`GET /fetch/{sales,purchases,stock,outstanding}`, `POST /sync-all`, `POST /ingest-historical`,
`GET /data-quality`, `GET /business-summary`, `POST /query` — all request/response, triggered by
a user action (the Tally Intelligence / AI Chat page, per `tally_connector.py`'s own
`SETUP_INSTRUCTIONS`). No scheduler, cron, or APScheduler registration calls any Tally fetch or
`agent_core.tally_history.ingestion` function anywhere in `fastapi_service/` or `server/src/`. A
real, working ingestion/dedup/append-only pipeline already exists
(`agent_core/tally_history/ingestion.py`, Phase 27–28) — it is simply never invoked
automatically today; it only runs when `POST /ingest-historical` is called by hand.

## 5. Known issues / fragility

- Two independent connectors (§1) maintaining the same bug fixes twice — real duplication risk
  going forward (a future TallyPrime version change would need fixing in both places).
- `get_ledger_balance()` / `get_profit_loss()` unverified tag names (§2) — do not trust these two
  outputs until re-checked against a real response.
- Stock Summary is Stock-Group-level, not item-level, by default in this TallyPrime
  configuration (§2) — any feature needing item-level current stock must use
  `fetch_stock_item_current_balances_live()` instead, not `fetch_stock_live()`.
- `_fetch_voucher_type_live()`'s default `from_date` is a hardcoded `"20220401"` (1 Apr 2022)
  across every voucher-type fetcher — fine as a default but worth confirming this is still the
  right "how far back do we care" boundary for Part 2's historical load.
- No `.env`-based configuration exists yet — `data/tally_config.json` is the only config
  mechanism today (host/port only, no company name, no auth). `.env.example` has **no Tally
  variable names at all** yet. Part 2 needs to add them.

## 6. TallyPrime setting required (already documented in this codebase)

From `utils/tally_connector.py`'s own `SETUP_INSTRUCTIONS` (already written, not invented here):

1. Open TallyPrime → press **F12** (Configure) → **Advanced Configuration**
2. Find **"Enable TallyPrime Server"** → set to **Yes**
3. **Port: 9000** (default — the codebase assumes this unless `data/tally_config.json` overrides
   it; do not change unless Part 2 also updates the config)
4. Accept / Enter
5. Tally must stay open while the app is running — same-machine `localhost` by default, or the
   Tally PC's IP if Tally runs on a different computer

This exact requirement is also restated in `tally_mcp.py`'s own docstring and in its
`__main__` block's fallback message ("Tally: NOT connected — enable server in Tally F12
settings"). **Not independently re-confirmed by this research pass** (no live Tally instance
was reachable during this read-only audit) — GATE 1 should have the user confirm this is still
accurate for their installed TallyPrime version, since this exact codebase already discovered
that this TallyPrime version's *report* behavior diverges from Tally's documented defaults in
three places; the *server-enable* setting itself is a much more standard, lower-risk setting to
assume is accurate, but is called out here rather than silently assumed.

## 7. Env vars needed (names only — Part 2 to add, values go in `.env` only)

Today: none (file-based config only). Proposed for Part 2, following this repo's existing
`SMTP_*`/`SARVAM_API_KEY` naming convention:
- `TALLY_HOST` (default `localhost`)
- `TALLY_PORT` (default `9000`)
- `TALLY_COMPANY` (optional — to assert/select a specific company if more than one is open;
  `fetch_companies_live()` already supports listing every currently-open company)

Part 2 should migrate `data/tally_config.json` to read these as the default, keeping the JSON
file as a user-settable override (the existing `POST /config` endpoint already writes it) so
nothing currently working breaks.

## 8. Safe read-only connection test plan (reuses what already exists, nothing new)

1. `utils.tally_connector.is_tally_running()` — a bare `GET` to the configured URL with a 3s
   timeout; already handles Tally being closed/offline gracefully (returns `False`, never raises).
2. `utils.tally_connector.fetch_companies_live()` — lists every company currently open in Tally
   (name + books-starting-from date). This is the real "list companies" substitute already
   working live in this codebase (see §2) and should be the first real call in Part 2's
   connection test, surfaced to the user as "Connected — found company: X".
3. One small real report as a second check: `fetch_stock_item_current_balances_live()` with no
   date filter, or `get_company_name()` — both are fast, already-proven-live, and read-only.
4. On any failure (timeout, connection refused, or Tally returning a `LINEERROR` envelope),
   report the real reason, never silently fall back to stale/cached data without saying so
   (global rule 4) — `is_tally_running()`/the fetchers already distinguish "not running" from "a
   genuine parse/response problem" in most paths; Part 2 should make sure every caller surfaces
   that distinction to the UI, not just logs it.

## 9. Reconciliation approach outline (for Part 2)

Based on data shapes that already exist in this codebase — no new report/field invented here:

- **Sales**: compare `utils.tally_connector.fetch_sales_live()` monthly totals + invoice counts
  against the app's current sales source (`utils/sales_loader.py`, per
  `DATA_SOURCES_AND_FRESHNESS.md`) for the same date range.
- **Outstanding**: compare `fetch_outstanding_live()` (or the ledger-level
  `agent_core.tally_history` "ledger_outstanding" entity type, per `tally_mcp.py`'s own note
  that `get_outstanding_bills()`'s "Bills Receivable" report can return a bare empty envelope in
  this TallyPrime configuration) per-customer and aged, against
  `fastapi_service`'s existing outstanding-analysis output (`smart_accounts.calculate_outstanding_
  analysis()`, the acknowledged sole-authoritative source per earlier phases).
- **Stock**: compare `fetch_stock_item_current_balances_live()` (item-level) against
  `utils/stock_loader.py`'s current Excel-based figures, per product.
- **Dispatch ↔ invoice**: the app's own Dispatch Ledger (Part 7/§ of `DATA_ENTRY_AUDIT.md`) has
  no Tally equivalent (Tally has no "dispatch" concept) — reconciliation here means dispatch
  records without a matching Sales voucher, or amount mismatches between the two, not a
  Tally-vs-Tally comparison.

A mismatch-threshold + plain-language-explanation agent (Part 2 item 5) can reuse the existing
`agent_core/tally_history/outstanding_rollup.py` module (already does read-only rollup
computation from passed-in records, per its own docstring) as a starting point rather than
building a new rollup from scratch.
