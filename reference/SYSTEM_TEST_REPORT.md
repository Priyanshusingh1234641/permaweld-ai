# Permaweld AI — Full System Test Report

**Test window**: 2026-11-11 → 2026-11-12. **Mode**: TEST + REPORT ONLY — nothing was
fixed except two narrow test-harness unblocks (one Express restart to clear a
self-inflicted rate-limit, one re-plan after a session-level API rate limit reset) and
cleanup of this test's own disposable artifacts. **Full detail, methodology, and
evidence for every item below**: `reference/SYSTEM_TEST_PROGRESS.md` (13 section logs).
**Safety**: full `data/` backup taken before testing
(`data/_backup_before_system_test/20261111_185843/`); final diff reviewed line-by-line
— no real business record was corrupted, deleted, or incorrectly mutated; Tally was
read-only throughout; `LIVE_SEND_ENABLED`/`WHATSAPP_ENABLED` stayed off; no real
approval was ever approved-and-executed by this test; no commit was made.

## Summary scorecard

| # | Section | Pass | Fail / Finding | Blocked | Notes |
|---|---|---|---|---|---|
| 0 | Inventory | 60 pages, 66 Express routers, ~290 FastAPI routes, 28 JARVIS tools, 20 agents, 14 jobs, 6 integrations, 5 scheduled tasks catalogued | 2 (dead `/purchase-history` route, both layers) | — | Complete |
| 1 | Infrastructure | 8/8 checks | 1 (tallyIngestion catch-up gap — root cause already known) | — | |
| 2 | Auth & roles | 9/9 checks + full role×route matrix | 1 (login rate limit tight) | — | |
| 3 | Data sources & freshness | 7/8 checks | 1 escalated (Tally slowness), 1 new (journal_detail never synced) | — | |
| 4 | Number accuracy | Golden eval 70/70 (100%, 2 env-skips) | 1 new (stock-loader Excel-fallback crash); 3 re-confirmed known discrepancies | — | |
| 5 | Every page (UI) | 54/60 pages clean (source+API audit) | 1 confirmed live regression, 3 inconclusive | Visual/console/responsive (no browser extension) | |
| 6 | JARVIS | 28/28 tools | 2 findings (by-design RBAC note, empty invoice store) | — | |
| 7 | Every agent | 15/20 fully exercised, all pass | 1 finding (cross-agent total mismatch) | 2 (Challan Intake, Tender Parser — no safe sample) | 3 already covered elsewhere |
| 8 | Approvals, firewall, audit | 6/6 checks | 1 finding (stale orphaned duplicate files) | — | |
| 9 | Security | 7/7 checks | 2 minor (upload error codes) | — | |
| 10 | Integrations | 4/4 checks | 0 | — | |
| 11 | Performance | 13/15 routes healthy | 1 broken route, 1 severely slow route, 4 unconfirmed outliers | — | |
| 12 | Automated suites | pytest 3597P, server-vitest 628P, next-app-vitest 1182P, tsc clean×2 | 17+3+1 pytest/vitest failures (1 self-inflicted→fixed, rest pre-existing), 5 eslint errors (pre-existing) | — | |

## Findings table

| ID | Area | Test | Expected | Actual | Result | Severity | Evidence |
|---|---|---|---|---|---|---|---|
| F1 | Performance | `/api/pattern-intelligence` live load | Page loads with real/honest data | **HTTP 500 after 60.0s, 3/3 reproducible** | FAIL | **High** | Progress §5, §11 |
| F2 | Performance | `/api/data-accuracy/report` live load | Loads in a few seconds | 11–25s+, sometimes exceeds 25s with no response | FAIL | **High** | Progress §11 |
| F3 | Data freshness | Tally connectivity, single attempt | Responds promptly or fails cleanly once | Needs up to 4+ consecutive 10s timeouts, or a 60s hang, before succeeding — 4th+ independent confirmation | FAIL (intermittent) | **High** | Progress §1, §3, §4 |
| F4 | Number accuracy | `check_stock()` app-side stock source | Reads a real fallback sheet | Crashes: `Worksheet named 'Stock' not found` in `utils/stock_loader.py`'s Excel fallback | FAIL | Medium | Progress §4 |
| F5 | Routing | `/purchase-history` page + API | Loads real purchase history | Dead at both layers — Express route never mounted, FastAPI route never registered | FAIL | Medium | Progress §0, §5 |
| F6 | Number accuracy | Outstanding receivables, cross-source | Ledger total ≈ bill-wise total | Ledger ₹2.41Cr/₹2.19Cr(snapshot) vs bill-wise ₹2.00Cr — ~17–20% apart; **already known, tracked in `SPOT_CHECK_SHEET.md`** | FAIL (known) | Medium | Progress §4 |
| F7 | Number accuracy | Sales month 2026-06, app vs Tally | Match | App ₹22.23L vs Tally ₹64.01L; **already known, tracked** | FAIL (known) | Medium | Progress §4 |
| F8 | Number accuracy | Stock-manager report vs Tally qty | Match | Several products differ (e.g. OMEGA 77: 520 vs 20); **already known, tracked** | FAIL (known) | Medium | Progress §4, §7 |
| F9 | Every agent | BusinessMonitoringAgent vs OutstandingAgent total | Same figure | ₹245.0L vs ₹202.8L — different methodology, never reconciled | FAIL | Medium | Progress §7 |
| F10 | UI | `/predictions`, `/presentation` synthetic-payload probes | 200 with real data | Timeout / HTTP 500 on synthetic probes — **inconclusive, needs real browser pass** | UNCONFIRMED | Medium | Progress §5 |
| F11 | Number accuracy | Sundry Debtors/Creditors per-FY date-scoping | Date-scoped figure available | `NOT_AVAILABLE` — no date-scoping capability; **already known limitation** | KNOWN GAP | Low | Progress §4 |
| F12 | Data freshness | `journal_detail` sync entity | Synced like every other entity | Cursor `None` — never successfully synced | FAIL | Low | Progress §3 |
| F13 | JARVIS | Invoice-lookup tools happy path | Returns a real invoice | `load_sales_invoices()` store is empty — only the honest-NOT_AVAILABLE path was exercisable | GAP | Low | Progress §6 |
| F14 | JARVIS | Tool-schema RBAC | Offered tools ⊆ executable | Schema filtering is channel-only; role enforcement is execution-time only (by design, not a bug) | NOTE | Low | Progress §6 |
| F15 | Every agent | Challan Intake, Tender Parser | Live-exercised like the other 18 | Correctly wired, but **not run** (would trigger a real paid OCR/LLM call with no safe sample) | NOT RUN | Low | Progress §7 |
| F16 | Security | Doc-reader upload validation | Clean 400/413 on bad content / oversized file | Both correctly rejected, but surfaced as generic HTTP 500 | FAIL (cosmetic) | Low | Progress §9 |
| F17 | Approvals/firewall | Duplicate `approval_records.json`/`safe_action_records.json` | One canonical copy | A second, stale, unwritten copy exists at `fastapi_service/data/agent_reports/` | FINDING | Low | Progress §8 |
| F18 | Auth | `/api/auth/login` rate limit | Reasonable team usage never blocked | 5 genuine logins in 15 min fully exhausts it — correct behavior, but tight | NOTE | Low | Progress §2 |
| F19 | Automated suites | ~12 pytest files' hardcoded tool-count/registry baselines | Match current code | Stale (e.g. asserts 14 tools, real count is 28) — pre-existing test debt | FAIL (pre-existing) | Low | Progress §12 |
| F20 | Automated suites | next-app eslint | Clean | 5 `no-require-imports` errors in `server.js` + 1 warning — pre-existing | FAIL (pre-existing) | Low | Progress §12 |
| F21 | UI | Section 5 visual/console/responsive checks | Verified in a real browser | **Not verified at all** — Claude-in-Chrome extension not connected in this environment | BLOCKED | — | Progress §5 |
| F22 | Automated suites | `test_phase73a_cwd_path_hardening.py` (5 tests) | Pass | Failed; not individually root-caused this run | UNCONFIRMED | Low | Progress §12 |
| F23 | Automated suites | `app.cors.test.ts`/`app.integration.test.ts` (3), `voice-transcript-suggestions.test.tsx` (1) | Pass | Fail — matches already-documented pre-existing flakes | FAIL (pre-existing) | Low | Progress §12 |

Every other tested item not listed above (role×route matrix, approve/reject/execute
state machine, dedupe, forbidden-action/kill-switch blocks, audit chain, secrets/CORS/
upload/webhook/rate-limit security checks, GeM matcher, IMAP read-only, Sarvam cap,
P&L provisional labeling, multi-company merge, analytics rebuild, email-ingest dry run,
`tsc` on both apps) **PASSED cleanly** — see the relevant section log in
`SYSTEM_TEST_PROGRESS.md` for full evidence.

## Top 10 issues to fix first

1. **F1 — `/api/pattern-intelligence` is broken** (100% reproducible 500/60s timeout). Highest-confidence, highest-impact fix target.
2. **F2 — `/api/data-accuracy/report` is unacceptably slow** (11–25s+, sometimes doesn't return at all). Add caching or make it async with a cached-last-result fallback.
3. **F3 — Tally connectivity is intermittently unreliable enough to need retries.** Any single-attempt caller (several exist) should get retry-with-backoff, not just the ones that already have it.
4. **F4 — `utils/stock_loader.py`'s Excel-fallback crashes** on a missing "Stock" worksheet — either fix the fallback or remove the dead code path if `stock_item_current` (Tally-sourced) is now the only real source.
5. **F5 — `/purchase-history` is dead end-to-end** (Express route unmounted, FastAPI route unregistered) — either wire it up or remove the page.
6. **F6/F7/F8 — The 3 already-known numeric discrepancies (outstanding sources, one month's sales, several stock-manager-report quantities) remain open.** Not new, but still unresolved — worth a dedicated reconciliation pass.
7. **F9 — BusinessMonitoringAgent and OutstandingAgent report different outstanding totals** (₹245.0L vs ₹202.8L) with no documented reason for the gap.
8. **F21 — Section 5's entire visual/console/responsive layer is unverified.** Install/enable the Claude-in-Chrome extension and re-run Section 5 for real browser coverage before trusting the UI is visually sound.
9. **F10 — `/predictions` and `/presentation` need a real browser-driven re-test** (this run's synthetic-payload probes were inconclusive, not confirmed failures).
10. **F17 — Delete the 2 stale orphaned `fastapi_service/data/agent_reports/*.json` files** before they cause real confusion for a future debugging session (low effort, low risk, worth doing now).

## What the owner must verify by hand

- **Section 5's visual, console, and responsive behavior for all 60 pages** — this test could not verify any of it (no browser tool available). Install the Claude-in-Chrome extension, log in, and re-run Section 5, or do a manual pass yourself.
- **F10**: open `/predictions` and `/presentation` in a real browser with real inputs and confirm they work — this run's synthetic API probes were inconclusive.
- **F6/F7/F8/F11**: the accountant should resolve the standing outstanding-sources disagreement, the 2026-06 sales mismatch, the stock-manager-report quantity gaps, and the per-FY Sundry Debtors/Creditors date-scoping gap — all pre-date this test and need a human financial decision, not a code fix.
- **F9**: confirm with the team which of BusinessMonitoringAgent's or OutstandingAgent's outstanding-total methodology is the one that should be treated as authoritative.
- **F12**: confirm whether `journal_detail` vouchers are expected to be in scope for sync at all — if yes, something is silently stuck; if no, this is a non-issue.
- **F13**: confirm whether `load_sales_invoices()` is expected to be populated — if yes, JARVIS's invoice-lookup tools have never been verified on a real happy path.
- **F15**: Challan Intake and Tender Parser were never live-exercised in this test (to avoid an unnecessary real paid OCR/LLM call) — do one real manual test of each when convenient.
- **F18**: be aware the login rate limit (5/15min) can lock out a whole team logging in around the same time — expected behavior, just worth knowing before it surprises someone.
- **Confirm this report's own safety claims** by reading `reference/SYSTEM_TEST_PROGRESS.md`'s final "data/ diff" section yourself if you want independent reassurance that nothing real was touched.
