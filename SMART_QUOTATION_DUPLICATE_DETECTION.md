# Smart Quotation Duplicate Detection (Smart Features Phase 5)

## The existing pattern this reuses

Audited before writing any code: `fastapi_service/routers/data_entry.py` already implements `check-duplicate/{sales,billing,tender}`, each:
- A plain `GET` with optional string query params.
- Wrapped in `try/except Exception: return {"found": False, "messages": []}` — fails open, never raises, never blocks the caller.
- Returns `{"found": bool, "messages": string[]}` — the exact shape `next-app/types/data-entry.ts::DuplicateCheckResult` already types.
- Combines an exact-match check (a reference number) with a same-client-same-context check.

`next-app/hooks/use-duplicate-check.ts::useDuplicateCheck(kind, params, enabled)` already wraps this generically — 400ms debounced, advisory only, never blocking.

## What was added — a 4th, consistent case, not a new engine

**Backend:** `check_duplicate_quotation()` was added to the **same** `data_entry.py` router (not a new file or router), reusing `quotation.py::_load_log()` — the exact data `GET /quotation/history` already serves. No second quotation store, no new persistence.

**Fields used** — audited from the real `quote_log.json` entry shape (`fastapi_service/routers/quotation.py::generate()`'s own log-append call) before deciding: `client_name`/`client`, `date`, `grand_total` all genuinely exist on every logged quotation. No field was assumed without checking.

**Matching rules:**
1. Same `client_name` (case-insensitive) + same `date` → `"Client 'X' already has N quotation(s) on {date}!"` (mirrors the Sales check's same-day rule exactly).
2. Same `client_name` + `grand_total` within ₹1 of the given value → `"Client 'X' already has a quotation for a matching amount ({quote_no, ...})!"` — a genuinely useful signal this domain has that Sales/Billing/Tender don't (a quotation's grand total is a real, meaningful business fingerprint).

**Frontend:** `useDuplicateCheck`'s `kind` union was extended to include `"quotation"` — the identical hook, identical debounce, identical fail-safe-to-null-on-error behavior, now also usable for quotations. No new hook was written.

## Result classification

`NO SIMILAR QUOTATION FOUND` (found: false) or `POSSIBLE DUPLICATE` (found: true, with the real matching reference/date/reason from the messages array) — shown in the new `SmartQuotationPanel`, directly beneath the existing calculation display.

## Live-verified against real data this phase

```
GET /quotation/intelligence-summary → found a genuine real duplicate:
  "Demo Customer 19" on 2026-04-06, quote_nos:
  ["LL/TN/2026-27/O-QTN/ DEVI/PMB -02", "QP-02"]

GET /data-entry/check-duplicate/quotation?client_name=Demo Customer 19&entry_date=2026-04-06
  → {"found": true, "messages": ["Client 'Demo Customer 19' already has 2 quotation(s) on 2026-04-06!"]}
```

This is a real, pre-existing duplicate in the actual production quotation log — not a synthetic test case — confirming the feature detects genuine real-world duplicates, not just contrived ones.

## Safety guarantees

- **Never blocks.** `SmartQuotationPanel` renders the duplicate result purely as information; the existing "Generate PDF Quotation" button's `disabled` state is unaffected by it.
- **Never deletes, merges, or modifies** any quotation record — the check function has no write path at all (verified structurally by `tests/test_smart_phase5_quotation_intelligence.py::test_never_blocks_never_modifies_the_log` and `test_duplicate_check_reuses_load_log_not_a_second_store`).
- **Never invents a reference it can't show** — every message names the real matching quote number(s) and/or date, sourced directly from the log entry that triggered the match.
- **Fails open** — any error (a malformed log, a missing file) returns `{"found": false, "messages": []}`, the same convention every existing duplicate-check function already uses; a quotation can always still be generated.
