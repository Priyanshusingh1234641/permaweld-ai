# Phase 47 — Live TallyPrime Integration & Validation Report

## 1. Environment

- **Precondition checks (Section 1) — all satisfied before any work began:**
  - `PHASE46_CONTROLLED_PRODUCTION_ROLLOUT_REPORT.md` exists, last line
    `PHASE 46 PASS WITH LIMITATIONS`.
  - Phase 46's regression (1,189/1,189) was already the record of the
    prior phase; this phase's own full regression (§21) independently
    re-confirms a clean baseline.
  - Git working tree: no modified tracked files; 283 untracked files,
    consistent with the standing convention across every phase (report/doc
    artifacts never committed) — documented, not touched.
  - Latest backup confirmed present (`backups/Permaweld_Backup_
    phase46_regression_test_20260921_203127.zip` and earlier), and a new
    real backup was taken during this phase (§18).
  - Authoritative data hashes captured before any work (see §17) — all
    later reconfirmed unchanged.
  - Current Tally-related state understood by reading (not assuming)
    every relevant module: `agent_core/tally_history/` (store + ingestion
    + data_quality), `agent_core/tally_intelligence/` (agent + analytics),
    `utils/tally_connector.py`, `fastapi_service/routers/tally_connect.py`,
    `data/tally_exports/tally_sales.xlsx` (a static export file, unrelated
    to the live connector).

**Environment consistent — proceeded to the Tally connectivity check.**

## 2. Tally Connection

**`TALLY_LIVE_STATUS = NOT_AVAILABLE`**, confirmed via three independent
methods, all agreeing:

1. The application's own connector: `utils.tally_connector.
   is_tally_running("localhost", 9000)` → `False`.
2. A raw HTTP probe: `curl -m 5 http://localhost:9000` →
   `curl: (7) Failed to connect to localhost:9000 ... Could not connect
   to server`.
3. A raw TCP socket connect: `socket.connect_ex(("localhost", 9000))` →
   `10061` (`WSAECONNREFUSED` on Windows — nothing is listening on that
   port at all).

No TallyPrime process is reachable at the expected endpoint in this
environment. Per this phase's explicit instruction, live-sync execution
was **stopped** at this point. No connection test, no historical sync, no
category test, no live record-integrity/idempotency/incremental-sync/
restart-recovery test against real Tally data was performed — none of
those can be honestly claimed without a reachable Tally instance, and
Section 2's instruction is unambiguous: "Do not fake a successful Tally
integration."

### Retry attempt — 2026-09-22

A retry was requested, explicitly scoped to re-checking live connectivity
first (steps 1-2) before repeating any architecture work. Re-verified with
the identical three independent methods:

1. `utils.tally_connector.is_tally_running("localhost", 9000)` → `False`.
2. Raw TCP socket `connect_ex(("localhost", 9000))` → `10061`
   (`WSAECONNREFUSED` — nothing is listening on the port).
3. `curl -m 5 http://localhost:9000` → `curl: (7) Failed to connect ...
   Could not connect to server`.

**Result unchanged: `TALLY_LIVE_STATUS = NOT_AVAILABLE`.** No process is
listening on `localhost:9000` in this environment, so no TallyPrime HTTP/
XML server is running or reachable here — the retry's steps 3-16 (company/
scope identification, controlled sync, record verification, idempotency,
incremental sync, category validation, Tally Intelligence, Claude+Tally
grounding, identity safety, shutdown behavior) all require an actual
reachable Tally instance and were correctly not attempted, per the retry's
own instruction not to fabricate any Tally result.

**This is an environment precondition outside this session's control** —
TallyPrime (with its ODBC/HTTP Server feature enabled, per the setup
already documented in `utils/tally_connector.py`'s own module docstring:
Gateway of Tally → F1/Configure → Connectivity → enable the ODBC server,
port 9000) needs to actually be running and listening on this machine
before any of the retry's remaining steps can be performed honestly.
Nothing further was changed this retry: no code, no data, no regression
re-run (per the retry's own "do not redo unrelated work" instruction).

Everything from this point on is **architecture-level offline
verification only** (explicitly permitted by Section 2's own fallback
instruction), plus one genuine defect found and fixed during that
verification.

## 3. Company/Data Scope

Not established — requires a live connection to identify the actual
Tally company via `utils.tally_connector.get_company_name()`, which
itself requires `is_tally_running()` to be true first. Not attempted,
per §2.

## 4. Historical Sync

Not performed. `agent_core.tally_history.ingestion.run_ingestion()` was
read (not called against live data) and confirmed to already implement
exactly the safe behavior this phase requires: it checks
`is_tally_running()` as its very first action and, when false, returns
immediately with `{"status": "TALLY_UNAVAILABLE", "records_fetched": 0,
"records_added": 0, "errors": ["Tally HTTP server is not reachable — no
data was fetched, nothing was fabricated."]}` — never fabricates a
record, never partially executes. This is pre-existing behavior (not
written this phase), confirmed correct by reading the source.

## 5. Supported Categories

Architecture-level only — **no category can be claimed `AVAILABLE`
without live evidence, per this phase's explicit instruction, so none
are.** Reading `agent_core/tally_history/ingestion.py` confirms all 10
categories Phase 47 asks about are wired into `run_ingestion()`, each
independently try/excepted so one entity's failure never aborts the
others:

| Category | Wired in `run_ingestion()`? | Live status this phase |
|---|---|---|
| sales | Yes (`fetch_sales_live`) | NOT_AVAILABLE (Tally unreachable) |
| purchase | Yes (`fetch_purchases_live`) | NOT_AVAILABLE |
| receipt | Yes (`fetch_receipts_live`, via `_VOUCHER_ENTITY_FETCHERS`) | NOT_AVAILABLE |
| payment | Yes (`fetch_payments_live`) | NOT_AVAILABLE |
| journal | Yes (`fetch_journal_live`) | NOT_AVAILABLE |
| contra | Yes (`fetch_contra_live`) | NOT_AVAILABLE |
| sales returns | Yes (`fetch_sales_returns_live`) | NOT_AVAILABLE |
| purchase returns | Yes (`fetch_purchase_returns_live`) | NOT_AVAILABLE |
| stock | Yes (`fetch_stock_live`) | NOT_AVAILABLE |
| outstanding | Yes (`fetch_outstanding_live`) | NOT_AVAILABLE |

All 10 are architecturally present (code exists and is exercised by the
existing, previously-passing mocked test suite — see §21) — none were
exercised against a real Tally instance this phase, so none can honestly
be marked `AVAILABLE` or `LIMITED`; `NOT_AVAILABLE` is the only accurate
label given zero live evidence, and `FAILED` would be inaccurate (nothing
was attempted and failed — the connector correctly declined to attempt
anything once `is_tally_running()` returned false).

## 6. Record Integrity

Not testable without live data. No sampled records exist to compare.

## 7. Idempotency

Not testable without a live sync to run twice. Pre-existing architecture
(`TallyHistoricalStore.append_records()`'s stable-key duplicate-skip logic,
unchanged this phase) was previously verified by the existing
`test_phase27_tally_ingestion.py` suite (re-run clean this phase, §21) —
that is mocked/offline evidence, not live evidence, and is reported as
such.

## 8. Incremental Sync

Not testable without live data, for the same reason as §7.

## 9. Restart Recovery

Not testable against live Tally data (nothing was synced to recover).
Restart-safety of the store *itself* (as opposed to live Tally
connectivity) was verified at the architecture level: the exact defect
found this phase (§19) was specifically a restart/cwd-safety defect for
`TallyHistoricalStore`'s default location, now fixed (§20) and confirmed
cwd-independent via a real subprocess test (§21).

## 10. Tally Intelligence

Not testable with real Tally data. `agent_core.tally_intelligence.agent.
answer_tally_question()` was confirmed (via the existing test suite, §21)
to correctly report unavailability rather than fabricate a sales
summary/top-customers/trend/outstanding answer when no real Tally records
exist — this is the same safe behavior every prior phase's testing has
already established and this phase's regression re-confirms unchanged.

## 11. Customer Identity Safety

No live Tally customer names were ever fetched this phase, so no linking
decision was made. Read the existing linking code
(`_attach_canonical_identity()` in `ingestion.py`) to confirm it already
follows the required rule: it calls the same `match_customer()` engine
used everywhere else, attaches `canonical_customer_id` only on an exact
`VERIFIED` match, and leaves it `None` otherwise — never fuzzy-merges,
never auto-verifies. Unchanged this phase; confirmed by reading, not by a
live exercise.

## 12. Customer 360

Not testable with linked Tally history (none exists). `build_customer_360()`
already includes a Tally-sourced timeline slot
(`agent_core/customer_history/timeline.py::_tally_history_events()`,
reading from the now-correctly-anchored `TallyHistoricalStore`) that
returns an empty list when the store has no data for a customer — verified
by reading, not exercised with real data this phase.

## 13. Claude + Tally

Not tested via `/api/ai/chat` this phase. Per Section 14's own explicit
gate ("ONLY after direct Tally data validation succeeds"), and given
direct Tally data validation did not succeed (Tally was unreachable), no
Claude+Tally live question was asked. The `get_tally_intelligence` tool's
behavior when Tally is disconnected was already exercised extensively in
Phase 45 (5 real Claude API calls, e.g. "Is Tally connected?") and this
phase's regression (§21) re-confirms the underlying
`answer_tally_question()` behavior is unchanged.

## 14. Numerical Grounding

Not applicable — no live Tally numbers exist this phase to ground against.

## 15. Failure Handling

The one failure mode actually available this phase — **Tally
unreachable** — was exercised for real, repeatedly, throughout:

- `run_ingestion()` (read, not called live, but its unreachable-Tally
  branch is exercised by the existing offline test suite): returns
  `TALLY_UNAVAILABLE`, zero records, an honest error message.
- `is_tally_running()`: returns `False` without raising (confirmed live,
  §2, and by a new regression test, §20).
- `management_business_intelligence(role="md")`: confirmed live this
  phase — `tally_status: "TALLY_NOT_CONNECTED"`, while `status: "OBSERVED"`
  and `total_insights` stayed populated (13, unchanged from Phase 45/46) —
  **the rest of Permaweld AI continues working** while Tally is down,
  exactly as required.

Malformed response, timeout, and partial-category-failure could not be
exercised (they require either a live-but-misbehaving Tally instance, or
mocking — the latter already covered by the existing, unchanged
`test_phase27_tally_ingestion.py`/`test_tally_ai_agent.py` suites, re-run
clean this phase).

## 16. Security

Architecture-level checks (no live connection was open to inspect
in-flight traffic):

- `utils/tally_connector.py` targets `localhost:9000` by default
  (configurable, but never a public address by default) and holds no
  password/token/credential field at all — grepped and confirmed; the
  standard TallyPrime local HTTP/XML server this integration targets has
  no app-level credential to leak.
- The Tally connection is made **server-side only**, from within the
  already `127.0.0.1`-bound FastAPI process (confirmed in Phase 44) — it
  is an outbound connection the server makes to Tally, never something
  reachable from the browser or the public internet.
- No secrets were logged this phase (nothing was logged at all, since no
  live connection was made).
- Claude was not exercised against Tally data this phase (§13); its
  existing tool boundary (`get_tally_intelligence`, one of exactly 7
  read-only tools, no direct Tally or database access, confirmed
  unchanged in Phase 44-46) was not touched.
- RBAC and AI-chat authentication: unchanged this phase, not touched.

## 17. Data Integrity

Captured before any work this phase and re-verified identical after the
full 1,196-test regression run (§21):

| File | Before | After | Match |
|---|---|---|---|
| `sales_data.xlsx` SHA-256 | `2ec2231172aee0ee` | `2ec2231172aee0ee` | Unchanged |
| `billing_data.xlsx` SHA-256 | `ca06c5d88aed58cd` | `ca06c5d88aed58cd` | Unchanged |
| `outstanding_data.xlsx` SHA-256 | `35b2933385090bcf` | `35b2933385090bcf` | Unchanged |
| `customer_identity_store.json` SHA-256 | `8b18f9f7ff0933b1` | `8b18f9f7ff0933b1` | Unchanged |
| `quote_log.json` SHA-256 | `bc1c493d1c4e0372` | `bc1c493d1c4e0372` | Unchanged |
| `stock_data.xlsx` SHA-256 | `ac0ee4acf2d50142` | `ac0ee4acf2d50142` | Unchanged |
| Canonical customers | 708 | 708 | Unchanged |
| Pending reviews | 108 | 108 | Unchanged |
| `data/tally_history/` | Does not exist | Does not exist | Unchanged (no live sync ever ran) |
| Action Center records | none | none | Unchanged |
| Approval state | none (in-memory only) | none | Unchanged |
| Learning evidence files | pre-existing only | pre-existing only | Unchanged |

**No business-data mutation occurred. No Tally-specific state was created
either, since no live sync was ever performed — this is the expected,
correct outcome given `TALLY_LIVE_STATUS = NOT_AVAILABLE`.**

## 18. Backup

Ran the existing, unmodified `backup_system.run_backup()` for real this
phase: `status: success`, `29 files backed up`, `0 failed`, `5 skipped
(not found)` — additive only (a new timestamped zip;
`Permaweld_Backup_phase47_regression_test_20260922_010350.zip`), no prior
backup overwritten. `data/tally_history/` was registered in
`AGENT_REPORTS_DIRS` *before* this phase's first (never-attempted) live
sync, so the very first real Tally history this system ever ingests will
be covered by backup from day one; this run correctly recorded it as
`"dynamic/tally_history/ (directory not present)"` in `skipped` — an
honest, non-fabricated result, not a silent omission (confirmed by
reading `manifest.json`'s own `skipped_not_found` list, matching the
existing convention for a store with no data yet).

## 19. Bugs Found

### Bug — CRITICAL (pre-emptive, live-integration-blocking) — Tally historical store resolved via a stale, cwd-dependent path

- **Symptom**: none observed against live data (no live sync occurred) —
  found via a proactive audit, prompted directly by Phase 45/46 already
  finding the identical defect class twice in adjacent modules
  (`agent_core/customer_identity/store.py`, `agent_core/customer_history/
  timeline.py`, `agent_core/customer_identity/population.py`).
- **Root cause**: `agent_core/tally_history/store.py`'s
  `DEFAULT_STORE_DIR = Path("data") / "tally_history"` — a bare relative
  path, resolved against the importing process's cwd. The real FastAPI
  service runs with `cwd=fastapi_service/`, where no
  `fastapi_service/data/tally_history/` directory exists at all. Had this
  not been fixed before this phase's (ultimately unreachable) live sync
  attempt, a real ingestion run through the actual app would have written
  Tally history to a location the store's own reads would not reliably
  find again, and — since neither directory currently exists — the very
  first real sync's records could plausibly have appeared to vanish on
  the next read from a different process/cwd.
- **File**: `agent_core/tally_history/store.py`.
- **Fix**: anchored to this file's own location
  (`Path(__file__).resolve().parents[2] / "data" / "tally_history"`),
  the identical fix pattern already applied and regression-tested in
  Phase 45/46.
- **Regression test**:
  `tests/test_phase47_tally_live_integration.py::
  TestTallyHistoryStorePathIsCwdIndependent` (3 tests — absolute-path
  assertion, exact-path assertion, a real subprocess-level reproduction
  from `cwd=fastapi_service/`).
- **Re-run of affected tests**: `test_phase27_tally_ingestion.py`,
  `test_phase28_customer_history.py`, `test_phase31_tally_customer_
  history_linkage.py`, `test_tally_ai_agent.py`,
  `test_tally_intelligence_layer.py` — 103/103 passing after the fix
  (every one of these already passed its own explicit `store_dir=` in
  every test, confirmed via grep before the fix, so this carries zero
  regression risk).
- **Impact**: this was found and fixed *before* it could ever corrupt or
  misplace real TallyPrime data, since Tally happened to be unreachable
  this phase. It would otherwise have been the third occurrence — after
  customer identity data (Phase 45) and quotation history data (Phase
  46) — of the exact same defect class silently breaking real production
  behavior the moment it was first exercised through the real app.

## 20. Fixes Applied

See §19 for the complete root-cause/fix/regression-test/impact record.
Additionally (not a "fix", a preparatory registration matching the
existing convention): `data/tally_history` was added to
`backup_system.py`'s `AGENT_REPORTS_DIRS`, confirmed working via a real
backup run (§18).

## 21. Regression Results

- **New Phase 47 test file**: `tests/test_phase47_tally_live_integration.py`
  — 7 tests, all passing (cwd-independence of the fixed store path,
  backup registration, and 3 offline-safe-failure checks against the
  real, unreachable Tally state).
- **Targeted Tally + Phase 44-47 suite**:
  `test_phase44_production_hardening`, `test_phase45_real_data_pilot`,
  `test_phase46_controlled_rollout`, `test_phase47_tally_live_integration`,
  `test_phase27_tally_ingestion`, `test_phase28_customer_history`,
  `test_phase31_tally_customer_history_linkage`, `test_tally_ai_agent`,
  `test_tally_intelligence_layer` — **154/154 passing**.
- **Full Python suite** (run as 4 sequential batches — `unittest
  discover` as one long-lived process was repeatedly stopped by what
  appears to be a session/environment constraint unrelated to test
  correctness, the same issue observed in Phase 46; every batch ran to
  completion with a real exit code this time):

  | Batch | Tests | Result |
  |---|---|---|
  | 1 | 183 | OK, exit 0 |
  | 2 (includes the real-data Pattern Intelligence/population tests) | 250 | OK, exit 0 (~29 min) |
  | 3 (includes this phase's own new test file) | 387 | OK, exit 0 (1 skipped, expected) |
  | 4 | 376 | OK, exit 0 |

  **Total: 1,196/1,196 tests passing, exit code 0 in every batch.**
- **Server (Express/TypeScript)**: `npm test -- --run` → **179/179
  passing**, 21/21 files, no `--no-file-parallelism` workaround needed
  this run.
- **Frontend**: not rebuilt this phase — zero frontend files were
  touched (only `agent_core/tally_history/store.py`, `backup_system.py`,
  and the new test file), and Phase 46 already confirmed a clean
  production build/lint/typecheck with no frontend changes since.
- **Data integrity**: §17 — all hashes and counts unchanged across the
  full regression run.

## 22. Remaining Limitations

- **The entire live-Tally validation (Sections 2-15's actual live
  requirements) could not be performed** — TallyPrime is not running in
  this environment. Nothing in this report about live connectivity,
  historical sync, category availability, record integrity, idempotency,
  incremental sync, restart recovery with real data, Tally Intelligence
  with real data, Customer 360 with linked Tally history, or Claude+Tally
  grounding should be read as tested; every such section explicitly
  states `NOT_AVAILABLE` / not performed, per this phase's own
  instruction not to fake results.
- The one fix applied this phase (§19) is verified structurally
  (cwd-independence, backup coverage, no regression) but has **not** been
  exercised against a single real Tally record, since none exists in this
  environment. The next attempt at this phase's objective, once
  TallyPrime is reachable, should re-verify this fix's behavior under
  real ingestion load as its first live check.
- Company/data scope (§3), record integrity (§6), idempotency (§7),
  incremental sync (§8), and numerical grounding (§14) are entirely
  unaddressed and must be the first things re-attempted once Tally is
  available — this report establishes only that the architecture is
  ready and one real defect has been removed from its path, not that live
  integration has been proven to work end-to-end.

## 23. Phase 47 Conclusion

TallyPrime was confirmed unreachable via three independent methods before
any live-sync work was attempted, and per this phase's explicit
instruction, no live integration was faked. What could honestly be done
within that constraint was done: a full precondition/architecture audit,
which surfaced and fixed one genuine, real, live-integration-blocking
defect (the third instance of a now well-understood defect class from
Phase 45/46) before it could ever corrupt real Tally data; a complete
category-level architecture review confirming all 10 required voucher
types are wired into the existing ingestion pipeline; a security-posture
review of the connector; and a full 1,196-test regression plus a real
backup run, both clean. No authoritative business data was touched. The
system is architecturally ready for the first real live sync attempt,
but that attempt itself did not and could not happen this phase.

---

PHASE 47 BLOCKED — TALLYPRIME NOT AVAILABLE
