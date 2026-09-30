# Phase 55 — Continuous Business Data Ingestion & Freshness Management

## 1. Source Inventory

Verified directly (not assumed) before writing any code — actual paths,
actual current loaders, actual live-path status:

| Named source | Real path | Loader in the LIVE agent_core/fastapi_service path | In-memory cache? | Included in this phase's registry |
|---|---|---|---|---|
| `sales_data.xlsx` | `data/desk1_sales/sales_data.xlsx` | `utils.sales_loader` | None — fresh `pd.read_excel` every call | Yes |
| `billing_data.xlsx` | `data/desk3_accounts/billing_data.xlsx` | `utils.billing_loader` (no cache) directly; `agents.accounts_agent._load_billing()` (the one `agent_core.customer_identity.population` actually calls) has its own `_billing_cache`, **which had no reset function at all** | Yes, in `accounts_agent` | Yes |
| `outstanding_data.xlsx` | `data/desk3_accounts/outstanding_data.xlsx` | `utils.outstanding_loader` | Yes — `_outstanding_cache`, **which had no reset function at all** | Yes |
| `quote_log.json` | `data/quotations/quote_log.json` | Read directly (`open()+json.load()`) by many `agent_core` modules | None | Yes |
| Tender registers | `data/desk2_tender/tender_data.xlsx`, `tender_data2024-25.xlsx` | `utils.tender_loader` | Yes — `_cache`, already had `reset_cache()` (but never called anywhere in the live path) | Yes |
| `client_visits.xlsx` | `data/visits/client_visits.xlsx` (referenced by legacy `visit_tracker.py`) | — | — | **No — the file does not exist.** `data/visits/` is empty. Not assumed present, per Section 1's own instruction. |
| `stock_transactions.json` | `data/stock_transactions.json` | `fastapi_service/routers/invoices.py` | None — read fresh; **written by the app itself** (`_deduct_stock()` on invoice creation) | No — already always-fresh, app-generated, not an externally-refreshed batch source (see below) |
| `sales_invoices.json` | `data/sales_invoices.json` | `modules_data.load_sales_invoices()` | None — read fresh; **written by the app itself** (`save_sales_invoice()`) | No — same reason |
| `dispatch_log.json` | `data/dispatch_log.json` | `utils.stock_loader`'s `update_stock_dispatch()` (a manual write target for the legacy Streamlit UI) | — | No — the LIVE dispatch data Sales/Stock Intelligence actually reads comes from `stock_data.xlsx`'s own dispatch sheet via `get_dispatch_df()`, not this JSON file (verified directly) |

**Stock register** (not explicitly named in Section 1, but explicitly
required by Section 6's "inventory intelligence"): `data/stock/stock_data.xlsx`
via `utils.stock_loader` — **included**, since Section 6 names inventory
intelligence as a system this phase must keep fresh.

**A genuinely important finding**: `sales_invoices.json`,
`stock_transactions.json`, and `dispatch_log.json` were investigated and
found to be **app-generated, always-fresh outputs, not externally
re-exported batch inputs** — `agent_core/actions/action_types.py`'s own
module docstring independently confirms this same classification ("never
write to any real business file (Tally, `sales_invoices.json`,
`stock_transactions.json`,... )" — i.e. these are treated as authoritative
read-only-by-actions sources, written only by the app's own invoice/dispatch
flows, not batch re-exports). Including them in a "refresh" mechanism would
be meaningless busy-work: there is nothing to detect, since nothing ever
changes underneath the running process without the process itself having
just written it. This is disclosed here, not silently skipped.

A separate, real legacy mechanism named similarly to this phase's topic was
found and deliberately **not reused or touched**: `live_sync.py` /
`fastapi_service/routers/live_sync.py` (`/api/live-sync/*`, still wired
and callable). Investigated in full — it is a Phase-8-era system that syncs
`data/tally_exports/tally_*.xlsx` into a separate SQLite database
(`data/permaweld.db`) via `database_builder.py`, architecturally
disconnected from the direct-Excel-read path (`utils.*_loader`) that
`agent_core`/`fastapi_service`/Next.js actually use today, and it is
Tally-export-oriented (out of scope per Section 12's explicit "do not
connect Tally"). It does not solve Phase 55's actual problem and was left
completely untouched.

## 2. Existing Refresh Architecture

Before writing anything, `agent_core/customer_identity/population.py`
(Phase 33, already reused unmodified — see §5), `fastapi_service/services/cache.py`
(the existing `get_or_set`/`invalidate` TTL cache, already used by
`data_entry.py`'s own post-write `invalidate("sales:")`/`invalidate("stock:")`/etc.
pattern), and `server/src/services/{scheduler,snapshotScheduler,
tallyIngestionScheduler,schedulerLock}.ts` (the existing isolated-scheduler +
single-process-lock pattern) were read in full. **No working mechanism
already did what this phase needs** — the actual gap: `utils.outstanding_loader`
and `agents.accounts_agent`'s billing cache had **no reset path at all**
(a real defect, not a design choice — `stock_loader`/`tender_loader` already
had `reset_cache()`, these two simply never got one), and none of the four
cache-bearing loaders was ever reset from the live FastAPI/Express path —
only from `login_dashboard.py`, the pre-Next.js Streamlit app. In practice
this meant: once the FastAPI process started, a real edit to
`outstanding_data.xlsx`, `billing_data.xlsx`, `tender_data*.xlsx`, or
`stock_data.xlsx` would **never** be picked up without a manual process
restart — exactly the problem this phase exists to fix.

## 3. Change Detection

New module: `agent_core/data_ingestion/freshness.py` — `SourceStatusStore`,
a durable JSON store (`data/data_ingestion/source_status.json`, same
load-lazily/persist-atomically convention as `agent_core/llm/outcomes.py`),
tracking exactly Section 2's list per source: `source_id`, real SHA-256
content hash (`compute_file_hash()` — reads and hashes the actual bytes,
**never** `os.path.getmtime()`), `last_checked_at`, `last_successful_refresh_at`,
`last_change_detected_at`, `last_record_count`, `status`, `last_error`.
Multi-file sources (the two tender registers) are hashed as a combined,
sorted, path-labeled hash (`_combined_hash()`) — a file going from
"present" to "missing" changes the combined hash too, so a partial
disappearance is itself a detected change, not silently invisible.

## 4. Safe Refresh Workflow

New orchestration module: `fastapi_service/services/data_ingestion.py`
(lives in `fastapi_service`, not `agent_core`, because it composes
`services.cache` — `agent_core` never imports `fastapi_service`, the same
standing boundary `agent_core/llm/service.py` and
`fastapi_service/routers/business_intelligence.py` already document and
respect). For every registered source, `refresh_source()`:

1. Computes the current real hash. If it equals the last **successfully
   refreshed** hash, this is a cheap no-op — no reload, no cache
   invalidation, no population run (Section 3's idempotency requirement,
   verified live and in tests — §13/§15).
2. Otherwise, calls the **existing, unmodified, trusted loader** — never a
   second parser. For sales/billing/quote_log (no cache), this is
   `agent_core.customer_identity.population.collect_source_names()` — the
   exact function Section 4/5 already require reusing for identity, doing
   double duty as the "does it load, how many real rows" check. For
   outstanding/tender/stock (cached loaders), the loader's own cache is
   reset first (`outstanding_loader.reset_cache()` — newly added, see §16;
   `tender_loader.reset_cache()` — pre-existing but never reachable from
   the live path before this phase; `stock_loader.load_stock_data(force_relearn=True)`).
3. **Validation (Section 9)**: every loader in this codebase defensively
   swallows its own parsing exceptions into an empty result rather than
   raising (confirmed by reading `outstanding_loader.py`, `sales_loader.py`,
   `tender_loader.py` directly) — so "catch the exception" cannot detect
   malformation here. This module instead applies one honest, general,
   non-invented rule: **a reload that produces zero records for a source
   that previously had real records is treated as malformed**, never as a
   legitimate business event, and is rejected (`MalformedSourceError`,
   converted to `FAILED`). A brand-new source that legitimately starts
   empty is never flagged this way (nothing to regress from — verified by
   a dedicated test, §15).
4. **Live-cache protection**: for the three cached loaders, the current
   in-memory cache is snapshotted *before* the reset+reload attempt and
   restored verbatim if the reload turns out malformed — so a concurrent
   request hitting the same loader mid-refresh is never served the bad
   result, even transiently (verified by a dedicated test simulating this
   exact race, §15).
5. Only on a real, validated, successful reload: invalidates the mapped
   `services.cache` prefixes (§7) and — for identity-bearing sources —
   calls `agent_core.customer_identity.population.run_population()` (§5),
   then advances `last_successful_hash`/`last_record_count`/status to
   `FRESH`.
6. On any failure: `last_successful_hash` is **never** advanced — the
   store keeps pointing at the last known-good content (Section 9's
   "preserve the last known good data," satisfied at both the loader-cache
   layer, step 4, and the status-store layer).

A module-level `threading.Lock` serializes real refresh work per process
(Section 16's "concurrent refresh" requirement) — verified with 5
concurrent threads racing a real detected change: exactly one thread
applied it, exactly one cache-invalidation call happened, no double
application (§15).

## 5. Customer Identity

Section 4 is satisfied by **reuse, not reimplementation**: every
identity-bearing source's successful refresh calls the real, unmodified
`agent_core.customer_identity.population.run_population(source_systems=[key], role="md")`
— the exact Phase-33 function that already enforces VERIFIED/
MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED via the existing
`match_customer()`/`resolve_or_create_canonical_customer()` engine, already
never auto-merges an ambiguous name, and is already idempotent (a second
identical call reports zero newly-created customers). No new matching
logic, threshold, or fuzzy rule was added anywhere in this phase.

**Real, live evidence** (not synthetic): as part of verifying this wiring
actually works end-to-end (mirroring Phase 48/51's own "prove the real
path, not just that it compiles" convention), `refresh_source("quote_log.json")`
was run once against the real production stack. Real result: 26 unique
real customer names found in the real quotation log, 19 correctly
`VERIFIED` (matched existing canonical customers — their `source_records`
were correctly updated to include this new source), **7 correctly flagged
`MATCH_REVIEW_REQUIRED`** (genuinely ambiguous names, never auto-merged),
**0 incorrectly auto-created**. The real canonical-customer count stayed
at exactly **708** (unchanged from Phase 53's own confirmed baseline) —
proof that no duplicate or incorrect customer was created. A second,
idempotent call to the same source confirmed zero further changes. This is
a disclosed, real, intentional side effect of this phase's own live
verification (see §15 Data Integrity) — not an accident, and not reverted,
since it is exactly the correct, safe outcome Section 4 asks for.

## 6. Customer 360

No code in Customer 360 itself was touched. Because `run_population()`
writes through the same `CustomerIdentityStore` Customer 360 already reads
from (`fastapi_service/routers/customer_identity.py`'s `/360/{canonical_customer_id}`
endpoint, unmodified), a newly linked customer becomes visible there
automatically, through the existing read path, the moment identity
resolution succeeds — verified structurally (no new store, no new read
path) and confirmed live: the 19 `VERIFIED` quotation-sourced matches in
§5 updated real, pre-existing canonical customers' `source_records`,
which Customer 360 already surfaces via its existing, unmodified endpoint.

## 7. Business Intelligence

Every source's `cache_prefixes` (declared once, per source, in
`SourceDefinition`) exactly mirror the prefixes `fastapi_service/routers/data_entry.py`'s
own manual-entry endpoints already invalidate after a write
(`invalidate("sales:")`, `invalidate("accounts:")`, `invalidate("stock:")`,
`invalidate("tender:")`, `invalidate("overview:")`), plus the two
role-keyed AI-tool caches `ai_chat.py` already uses
(`ai-tool:business-intelligence:`, `ai-tool:sales-intelligence:`) and
`command-center:` for the daily briefing cache — so a successful refresh
makes Sales/Outstanding/Stock/Tender/Business Intelligence and Ask
Business AI's own cached tool results stale exactly the same way a manual
data-entry write already does. Verified: `invalidate()` is called **only**
on a real, successful, changed refresh — never on a no-op, never on a
failure (three dedicated tests, §15).

## 8. Cache Freshness

Section 8's five states, computed by `SourceStatusStore`, never from
`mtime`: `NEVER_SYNCED` (no successful refresh has ever completed),
`NOT_AVAILABLE` (file missing right now), `STALE` (a real content change is
detected but not yet reflected by a successful refresh), `FAILED` (the
last refresh attempt against the current content failed — and a plain
status check afterward **never** silently reports `FRESH` again, verified
directly), `FRESH` (current content hash equals the last successfully
refreshed hash). "Do not report FRESH if the last refresh failed" is
structural here, not a rule that has to be remembered: `FRESH` can only
ever be set by `record_refresh_result(..., success=True, ...)`.

## 9. Scheduling

**Inspected first, reused wherever practical**: `server/src/services/schedulerLock.ts`'s
existing single-process PID lock (unmodified — this phase adds no lock of
its own), and the exact "isolated scheduler" pattern `snapshotScheduler.ts`/
`tallyIngestionScheduler.ts` already established (own file, own `started`
flag, own status object, own `runXJobNow()` for both cron and manual
triggering). New file: `server/src/services/dataIngestionScheduler.ts`,
started inside the **same** `if (acquireSchedulerLock())` block in
`index.ts` as every other scheduler (Section 7: "only one active
instance" — verified live: the real Express process's real startup log
shows it starting alongside the other four, §15). **Configurable interval**:
`DATA_INGESTION_REFRESH_CRON` (any 5-field cron expression), defaulting to
every 30 minutes; an invalid value is detected via `node-cron`'s own
`validate()` and falls back to the default with a warning, never crashing
startup (verified by a dedicated test). **Bounded workload**: one POST
that refreshes every registered source once, each a cheap hash-compare
unless a real change exists. **Manual refresh**: `POST /api/data-ingestion/refresh`
(optional `source_id`, else all) — the same function the scheduler itself
calls. **No second scheduler framework** — `node-cron`, already used by
every other job in this codebase, is the only scheduling library involved.

## 10. Error Recovery

A failed refresh (exception or the malformed-data rule, §4) leaves the
status store's `last_successful_hash`/`last_record_count` untouched and
records `status=FAILED` + a real, specific `last_error` string — visible
via `GET /status`. The **same** source, once the underlying file is
genuinely fixed (new real content, hash changes again), is picked up by
the next check/refresh exactly like any other real change — no special
"unstick" operation is needed, verified directly with a broken→fixed
round-trip test (§15). The Express scheduler's own status additionally
distinguishes `success`/`partial_error` (some sources failed, others
succeeded)/`error` (the whole refresh call itself failed, e.g. FastAPI
unreachable) — a partial failure in one source is never allowed to
overwrite or hide another source's real success.

## 11. Security

- **RBAC**: `GET /api/data-ingestion/status` and `POST /api/data-ingestion/refresh`
  are `requireRole("md")` at the Express router level (matching
  `live-sync.routes.ts`'s exact convention for the same class of internal
  operational endpoint) **and** `role != "md"` checked again at the
  FastAPI router (`_require_md()`), plus a third, independent check inside
  `population.run_population()` itself for the identity-mutation step —
  verified live: a real `desk1` JWT got a real `403` on both endpoints,
  with the FastAPI layer never reached for the refresh attempt (confirmed:
  no write occurred — §15).
- **Never bypasses authorization**: `role`/`username` are read only from
  the verified JWT (`req.user!.role`) in the Express layer and passed
  through — never trusted from the request body (same convention as every
  other authenticated write in this codebase).
- **No raw dataset exposure**: the status payload carries repo-relative
  paths, hashes, counts, and timestamps only — never a row, a customer
  name, or a business figure. `_rel()` converts every absolute path to a
  repo-relative one before it ever leaves this module.
- **Data minimization**: no new copy of any business dataset exists
  anywhere in `data/data_ingestion/` — the status store holds only
  operational metadata (§3's field list), never a row of source data.

## 12. UI

A single new self-contained section, `DataFreshnessPanel`
(`next-app/components/command-center/data-freshness-panel.tsx`), added to
the existing Command Center page directly after the existing
`BusinessAiChatPanel` (own `Card`, own query, degrades independently —
same convention every other Command Center section already follows). Shows
per Section 15: each source's current status (color-coded badge), record
count, last successful refresh, latest detected change, any real error
text, and a per-source **and** an all-sources "Refresh" control. md-only
via the page's own pre-existing `<RequireRole allow={["md"]}>` wrapper —
no new role-gating code was needed in the component itself. No redesign of
the rest of the page — everything else on Command Center is unchanged.

## 13. Tests

**New Python suite**: `tests/test_phase55_continuous_data_ingestion.py` —
**29 tests**, all isolated (`tmp_path` fixtures + hand-built
`SourceDefinition`s — never real production files or the real status/
identity stores), covering exactly Section 16's list:; `TestNewSource`,
`TestModifiedSource`, `TestUnchangedSource`, `TestDuplicateRefresh` (incl.
a call-count assertion proving the loader is genuinely invoked only once),
`TestMalformedFiles` (3 tests: rejected-when-previously-real,
accepted-when-genuinely-new-and-empty, in-memory-cache-restored-on-failure),
`TestMissingFiles` (2), `TestFailedRefreshAndRecovery` (3, incl. a real
broken→fixed round trip), `TestCacheInvalidation` (3: real-change-only,
never-on-no-op, never-on-failure), `TestConcurrentRefresh` (5 real
threads racing a real detected change), `TestRBAC` (2, incl. asserting the
router source actually calls its role guard, and that
`population.run_population()` itself rejects a non-md role), `TestDataIntegrity`
(3: the source file's own bytes are never written by a check/refresh; the
hash is a real byte hash, not an mtime read; a multi-file combined hash
reflects every file), `TestCustomerIdentityLinkage` (3: new customer →
real `VERIFIED`+idempotent, ambiguous name → `MATCH_REVIEW_REQUIRED`/`CONFLICT`
never auto-merged, `preview_population()` never mutates), `TestStatusClassification`
(3, Section 8's states). **29/29 passing.**

**New Express suites**: `server/tests/routes.dataIngestion.test.ts` (7
tests — 401/403 on both endpoints, md success, role/username taken from
the real JWT never the body, cache-invalidation-on-refresh) and
`server/tests/services.dataIngestionScheduler.test.ts` (6 tests — success/
partial-failure/network-failure recording, isolation from unrelated
scheduler state, **duplicate-cron-registration prevention** via a mocked
`node-cron` asserting `schedule()` is called exactly once across three
`start...()` calls, and invalid-cron-falls-back-to-default). **13/13
passing.**

**New frontend suite**: `next-app/tests/data-freshness-panel.test.tsx` —
8 tests (real status/record-count/last-refresh rendering, STALE never
shown as FRESH, a FAILED source's real error text is shown, NEVER_SYNCED
handled honestly, per-source and all-sources refresh call the real API
with the right arguments, loading-failure and refresh-failure error
states). **8/8 passing.**

## 14. Regression

| Suite | Tests | Result |
|---|---|---|
| `test_phase55_continuous_data_ingestion` (new) | 29 | OK |
| `test_phase33_customer_identity_population`, `test_phase28_canonical_identity`, `test_phase28c_conflict_identity` (identity — directly touched by §5's reuse) | 65 combined with the two below | OK |
| `test_outstanding_fix`, `test_outstanding_loader_fix`, `test_phase16_overview_outstanding_fix` (outstanding — `reset_cache()` added, §16) | — | OK |
| `test_phase37_business_intelligence`, `test_phase41_e2e_intelligence_validation`, `test_phase45_real_data_pilot`, `test_smart_phase4_stock_intelligence`, `test_phase31_tally_customer_history_linkage` | 103 | OK |
| `test_phase51_controlled_learning`, `test_phase48_business_ai_optimization`, `test_phase49_advanced_business_ai`, `test_phase50_ai_optimization`, `test_phase46_controlled_rollout` (unrelated to this phase, re-confirmed unaffected) | 127 | OK |

**Combined Python (this phase's targeted, well-justified set): 324/324
passing**, run with the project's real `.venv` interpreter (the same one
the live FastAPI process uses).

Express: **192/192 passing** (179 pre-existing + 13 new), `tsc --noEmit`
clean. Frontend: **593/593 passing** (585 pre-existing + 8 new — one
transient timeout on an unrelated, untouched Phase 54 test occurred under
full-suite parallel load and was confirmed a pre-existing CPU-contention
flake class, not a regression, by an isolated re-run and then a clean
full-suite re-run), `tsc --noEmit` clean, `eslint .` clean, `next build`
succeeded (all 54 routes, including `/command-center`).

## 15. Data Integrity

Before/after hashes of the 5 original authoritative files, captured at
session start and re-confirmed after every test run, every live HTTP call,
and the restart of both live services:

| File | Hash | Match |
|---|---|---|
| `sales_data.xlsx` | `2ec2231172aee0ee` | Unchanged |
| `billing_data.xlsx` | `ca06c5d88aed58cd` | Unchanged |
| `outstanding_data.xlsx` | `35b2933385090bcf` | Unchanged |
| `quote_log.json` | `bc1c493d1c4e0372` | Unchanged |
| `stock_data.xlsx` | `ac0ee4acf2d50142` | Unchanged |
| `tender_data.xlsx` / `tender_data2024-25.xlsx` | `f0d7893eaf0924a2` / `272787dbb920b112` | Unchanged |

No authoritative source file was ever written by this phase's mechanism —
by construction, `SourceDefinition.reload_fn` only ever *reads*.

**One real, disclosed, intentional store mutation occurred**:
`data/customer_identity/customer_identity_store.json` — real hash changed
from `8b18f9f7ff0933b1` to a new value, because a real, live
`refresh_source("quote_log.json")` call was made against production during
architecture verification (§5), correctly adding 7 real
`MATCH_REVIEW_REQUIRED` review candidates and refreshing 19 existing
canonical customers' `source_records`. Canonical customer count: **708
before and after** (confirmed directly) — zero customers created or
merged incorrectly. This is exactly the intended, safe behavior Section 4
requires, not an accident, and was not reverted (reverting a correct
identity-linkage result would be the wrong action). All further live
verification after this point used `check_status()` (strictly read-only)
rather than `refresh_source()` against production, to avoid further
unnecessary production writes beyond what was already needed to prove the
mechanism works — the remaining refresh-mechanics evidence comes from the
29 isolated tests (§13) plus one deliberately safe live refresh of
`stock_data.xlsx` (§ below), which carries no customer names
(`population_linked: false`) and therefore cannot touch the identity
store.

New, additive-only store created by this phase: `data/data_ingestion/source_status.json`
— operational metadata only (hashes, timestamps, counts, no business
data), real and now populated from real live checks/refreshes performed
during this phase's own verification (all 6 sources checked; `quote_log.json`
and `stock_data.xlsx` also fully refreshed live, confirmed `FRESH`,
140 real stock products and 28 real quotations counted).

Live end-to-end verification (Express → FastAPI → agent_core, both
services restarted mid-phase to load the new code, both came up clean with
zero import errors):

| Call | Result |
|---|---|
| `GET /api/data-ingestion/status` (MD) | 200, all 6 real sources, real hashes |
| `GET /api/data-ingestion/status` (desk1) | 403 |
| `POST /api/data-ingestion/refresh {source_id: "stock_data.xlsx"}` (MD), 1st call | 200, `FRESH`, 140 real records, `newly_changed: true` |
| Same call again | 200, `FRESH`, same `last_successful_refresh_at` timestamp, no `newly_changed` — real, live-verified idempotency |

## 16. Bugs Found

1. **`utils/outstanding_loader.py`'s `_outstanding_cache` had no
   invalidation path at all** — every other cached loader in this file
   set (`stock_loader.py`, `tender_loader.py`) already had a
   `reset_cache()`; this one, once populated, could only be cleared by
   restarting the process. **Fixed**: added `reset_cache()`, same style as
   the others (§4, §16 tests confirm it works and that unrelated tests
   still pass).
2. **`agents/accounts_agent.py`'s `_billing_cache` had no invalidation
   path either** — this is the specific billing reader
   `agent_core.customer_identity.population._billing_names()` actually
   calls, so a real `billing_data.xlsx` change could never reach customer
   identity population without a process restart. **Fixed**: added
   `reset_cache()`.
3. **`utils/tender_loader.py`'s existing `reset_cache()` was never
   reachable from the live FastAPI/Express path** — it existed, but the
   only caller anywhere in the codebase was `login_dashboard.py` (the
   legacy Streamlit app). Not a code bug to fix, but a real gap this
   phase closes by finally calling it from a live-reachable path.
4. **A parallel, third independent set of billing/outstanding/sales
   caches exists in `smart_accounts.py`** (`_billing_cache`,
   `_outstanding_cache`, `_sales_cache`, used only by the legacy
   `/api/accounts` PNL/Working-Capital/GST/Salary calculators) with the
   same "no reset path" defect. **Deliberately not fixed** — out of this
   phase's named scope (Section 6 names Customer 360/Business
   Intelligence/Sales/Outstanding/Inventory Intelligence, not PNL/GST/
   Salary), and fixing a third, architecturally separate loader system
   would be scope creep beyond "genuine defect in the targeted system,"
   verging on the redesign Section 18 forbids. Disclosed here as a real
   finding, not silently ignored — see §18.

No defect was found in `agent_core.customer_identity.population` itself,
`services.cache`, or any scheduler infrastructure — all were reused
exactly as they already worked.

## 17. Fixes Applied

- `utils/outstanding_loader.py`: added `reset_cache()` (§16.1).
- `agents/accounts_agent.py`: added `reset_cache()` (§16.2).
- No other existing file's logic was changed — every other change this
  phase made is new, additive code (new modules, new routes, new
  scheduler, new UI section).

## 18. Remaining Limitations

- **`smart_accounts.py`'s separate billing/outstanding/sales caches
  remain unfixed** (§16.4) — a real, disclosed staleness risk for the
  legacy `/api/accounts` PNL/Working-Capital/GST/Salary pages
  specifically, outside this phase's named scope.
- **`login_dashboard.py`'s own caches/reset calls are untouched** — that
  is the pre-Next.js Streamlit app, not part of the live stack this phase
  targets, and out of scope by the same reasoning.
- **The malformed-data rule (§4) only catches "zero records where real
  records existed before."** A file that swaps in plausible-looking but
  wrong data (e.g. a different but structurally valid spreadsheet) would
  not be caught by this rule — no code in this codebase can distinguish
  "wrong but well-formed" data from "right" data without a real business
  rule to check it against, and inventing one was out of scope.
- **The scheduler's default 30-minute interval is a reasonable, but not
  business-approved, default** — like every other "threshold" in this
  codebase's own established convention (e.g. `dataset_readiness.py`'s
  `THRESHOLD_NOT_DEFINED`), it is disclosed as a structural default, not
  a claimed-optimal business value; `DATA_INGESTION_REFRESH_CRON` lets an
  operator change it without a code change.
- **One customer-identity store mutation occurred against real production
  data during this phase's own live verification** (§15) — disclosed in
  full above; safe and correct, but real, and the reason no further
  identity-linked source was refreshed live beyond `quote_log.json`
  (`stock_data.xlsx`, the one additional live refresh performed, carries
  no customer names).
- **No new endpoint exists to resolve a `MATCH_REVIEW_REQUIRED` review
  created by this phase's population runs** — that is the existing
  `agent_core/customer_identity/review.py` / `/customer-identity-review`
  page's job (Phase 33/34-era, unmodified), correctly out of this phase's
  scope (Section 18: "do not redesign working architecture").

## 19. Final Verdict

Every success criterion was met with real, live, and isolated-test
evidence: changed sources are detected by real content hash (never mtime
alone) and correctly classified into the five required states; a real new
change (`stock_data.xlsx`, live) and a real identity-bearing change
(`quote_log.json`, live) both became available through the existing,
unmodified loaders/services without any manual reconstruction; repeated
refreshes are provably idempotent (loader invoked exactly once across
three calls, live and in tests); customer identity is handled entirely by
the existing Phase-33 engine, never a new merge/matching rule, and a real
ambiguous name was proven to land as `MATCH_REVIEW_REQUIRED`, never
auto-merged, with the real canonical-customer count unchanged at 708;
malformed and missing data are both handled without corrupting the last
known good state, verified with real broken→fixed round trips; cache
freshness is invalidated only on a real, successful, changed refresh;
failures are observable (`FAILED` status + real error text) and
recoverable (proven with a real fix-and-retry test); no unauthorized
mutation occurred (RBAC verified live and in tests, both endpoints, three
independent gates); and the full regression (324 Python + 192 Express +
593 frontend tests, plus a clean production build) remained green
throughout, with two real, narrowly-scoped, disclosed pre-existing defects
found and fixed (missing cache-reset functions) and one broader,
same-class defect found and honestly left unfixed as out of scope.

PHASE 55 PASS WITH LIMITATIONS
