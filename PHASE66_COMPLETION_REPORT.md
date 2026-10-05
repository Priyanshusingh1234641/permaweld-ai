# Phase 66 Completion Report — AI Memory & Continuous Learning Foundation

## 1. Audit summary

A forked, read-only audit (kept out of this session's main context, findings
verified directly afterward) established, before any code was written:

- **No backend conversation memory existed anywhere.** `ask_business_question()`'s
  `history` parameter (Phase 63) is purely caller-supplied per-request
  context — the frontend holds it in React state and resends it fresh each
  call; the function's own docstring says explicitly "no new backend
  session store." Voice (Phase 62) is the same: `use-voice-commands.ts`/
  `voice-store.ts` hold transcripts in React state only, with an explicit
  existing comment confirming "no localStorage, no backend endpoint."
  Phase 2 and Part 3's core asks were therefore genuinely new, not
  extensions of something already half-built.
- **Substantial, more-than-expected pre-existing learning infrastructure**
  under `agent_core/learning/` and `agent_core/llm/`: `llm/feedback.py`
  (durable per-interaction feedback), `llm/dataset.py` (a curated,
  read-only dataset VIEW that already stores IDs only, never raw text),
  `llm/evaluation.py` (deterministic verdicts), and —
  critically — `learning/model_registry.py` (Phase 31), which **already
  fully implements** append-only model versioning, evaluation-vs-baseline
  recording, and an explicit, separate, MD-only activation step with zero
  automatic promotion. This nearly fully satisfies Part 5's "evaluation
  framework... do not auto-activate" ask on its own; this phase's job was
  to add the one missing piece (an approval lifecycle for which examples
  even become candidates) and expose it over HTTP, not rebuild any of it.
- **No per-individual-user data isolation pattern existed anywhere.**
  Every pre-existing store (Kill Switch, `automation_config.py`, even
  `llm/feedback.py`) gates by ROLE (md/desk1-4), never by the individual
  authenticated user. Phase 66's explicit "one user cannot access
  another's history" requirement is a genuinely new enforcement pattern
  this phase had to introduce correctly from the start — not an extension
  of an existing mechanism.
- **A naming collision, found and avoided before it caused confusion:**
  `agent_core.learning.dataset_readiness.build_training_candidate_export()`
  already powers an existing `/learning/training-candidates` endpoint
  (Phase 35) — a differently-shaped, read-only, point-in-time-leakage-checked
  export with no approval state. The new Part 5 proposal/approval
  lifecycle this phase needed is a different concept and was named
  `agent_core.learning.example_proposals` specifically to avoid colliding
  with it.
- **Three more pre-existing cwd-relative-path bugs found, not fixed**:
  `evidence_store.py`, `model_registry.py`, and `learning/observations.py`
  all still have the same defect Phase 45 and Phase 65 each already fixed
  once elsewhere (`DEFAULT_STORE_DIR = Path("data") / "..."`, resolved
  against the importing process's cwd rather than the repo root). Flagged
  here, deliberately **not** fixed — a separate, pre-existing concern
  outside this phase's scope, unlike Phase 65's snapshot-store fix (which
  was fixed because this phase's own new outstanding/stock insights
  directly depended on that exact data being in the right place; nothing
  this phase built depends on these three).

Before implementation, four real architecture decisions were put to the
user directly (not guessed): (1) text memory requires the same explicit
opt-in as voice, not stored by default; (2) per-user storage is one JSON
file per store, username-keyed internally, not one file per user; (3)
default retention is 90 days (matching the `CUSTOMER_INACTIVITY_DAYS`
cadence Phase 65 already established); (4) the curated learning dataset
extends the existing `llm/dataset.py` pipeline rather than a new parallel
one. All four were confirmed before any code was written.

## 2. What was implemented

### 2.1 `agent_core/memory/` — the new package (Parts 2-4)

- **`consent_store.py`** — per-user, self-service opt-in flags
  (`text_memory_enabled`, `voice_history_enabled`) plus a per-user
  retention override (default 90 days). Fails **CLOSED**, the deliberate
  opposite of `automation_config.py`'s fail-open philosophy: an unreadable
  or unknown consent record always resolves to "no consent," never
  "consent granted." `set()` only ever changes the acting user's own
  record (`acting_username == username`, enforced the same way every
  other write-capable store in this codebase already does).
- **`conversation_memory_store.py`** — ONE unified store for text and
  voice turns (`channel` field distinguishes them, matching the phase's
  own "unified... support both text and voice" framing literally, rather
  than two near-identical stores). Consent-checked at two layers (caller
  and the store itself). Bounded per turn (2000 chars) and per user (500
  entries, oldest pruned), and pruned by the user's own `retention_days`
  on every read — data minimization holds even if a scheduled prune never
  ran. Toggling the consent flag off/on **is** the pause/resume mechanism
  Part 3 asks for — no separate flag was needed. `search()` is an honest,
  documented plain substring match — this codebase has no
  embeddings/vector infrastructure to build a genuine semantic-relevance
  search on top of, and none was invented.
- **`preferences_store.py`** — confirmed-vs-inferred preferences,
  structurally separated (different `source` values, never conflated; an
  inference is never auto-promoted to confirmed by anything in this
  file). Writable keys are a **closed allowlist** of five business-
  communication preferences (response language, detail level,
  communication tone, email-writing example, business workflow
  preference) — the technical enforcement of "never use private
  conversations to infer sensitive personal attributes": nothing outside
  this explicit keyset can ever be stored, regardless of what a caller
  tries to pass.

### 2.2 Claude tools (read-only, self-scoped)

`get_conversation_memory` and `get_preferences` — both take **no
"whose data" argument at all**, only the calling user's own `username`
(already threaded through every tool executor since Phase 64), so there
is structurally no way to request a different user's memory through
either tool. Results flow through the exact same `tool_result` channel
every other tool already uses; `system_prompt.py` gained one new
paragraph naming `get_conversation_memory` explicitly and defining four
visibly distinct categories for the assistant to reason with: CURRENT
BUSINESS DATA, HISTORICAL CONVERSATION INFORMATION, USER-APPROVED
PREFERENCES, and AI-GENERATED INFERENCES — built on top of Phase 49's
existing OBSERVED FACT / REASONABLE INTERPRETATION / UNKNOWN CAUSE
discipline, not a second framework. 14 tools total now (was 12 after
Phase 65); the two new ones are both `get_*`-named, so they do not
disturb Phase 64's one documented write-tool exception.

### 2.3 Saving — one integration point, zero voice-pipeline changes

`agent_core/llm/service.py::ask_business_question()` gained an optional
`conversation_id` parameter and a new `_save_turn_to_memory_if_consented()`
call after a genuinely answered (`status == "ok"`) turn. Since both text
and voice already call this SAME function (Phase 52/63), this is the
only backend wiring point needed — `use-voice-commands.ts`'s actual
recognition/reconnect/mute/barge-in logic was not touched; it only gained
one `useRef` generating a stable per-session grouping id, passed through
unchanged to the existing call site. A memory-store failure is caught and
silently ignored — it can never crash or degrade the real answer (tested,
§5).

### 2.4 Learning Foundation (Part 5) — extends, not duplicates

- **`agent_core/learning/example_proposals.py`** (new) — propose/approve/
  reject/delete lifecycle for candidate training examples, referencing
  their source (`ai_feedback` or `conversation_memory`) by ID only, never
  a text copy — deleting the underlying source record is independently
  sufficient to make that text unreachable. Any authenticated user may
  propose their own interaction; only MD may approve/reject/delete,
  matching `model_registry.activate()`'s existing `APPROVER_ROLES` gate.
- **`agent_core/learning/dataset_snapshots.py`** (new) — freezes a named,
  versioned `TrainingDataset` (Phase 30's existing, unchanged dataclass)
  from **only** currently-approved proposals — "based only on explicitly
  approved records." Append-only: snapshotting again never mutates an
  earlier snapshot.
- **`model_registry.py`** (Phase 31, unchanged) — now exposed over HTTP
  for the first time (`/learning/model-versions/list`); this phase added
  zero new evaluation or activation logic, since it already does exactly
  what Part 5 asks.
- **New FastAPI router** (`fastapi_service/routers/memory.py`, 17
  endpoints) and matching Express proxy (`server/src/routes/memory.routes.ts`)
  cover all of the above plus consent/conversation-memory/preferences
  CRUD — every per-user route forwards `username` from the verified JWT,
  never the request body.

### 2.5 Frontend — one new page, minimal touches elsewhere

New `/ai-memory` page (visible to every role, not md-only — consent and
memory are per-individual-user, not per-role): consent toggles, saved-memory
list with a confirm-gated "delete all" dialog (matching the Kill Switch
panel's own established confirm-dialog pattern), and a preferences
form with per-key delete. Added to `nav-config.ts` under `ALL_DESK_ROLES`.
Existing files touched only additively: `business-ai-chat-panel.tsx` and
`use-voice-commands.ts` each gained one stable `conversationId` generated
once per session and passed through to the existing `askBusinessAi()`
call — no change to either component's actual chat/voice behavior.

## 3. Security and privacy controls

- **Consent, fail-closed**: nothing is saved, text or voice, until the
  user explicitly opts in; an unreadable consent record is treated as "no
  consent," never "consent granted" (tested).
- **Per-user isolation**: every memory/preference store method takes
  `username` as a mandatory argument and only ever touches that user's own
  key; there is no "list all users" or cross-username read path anywhere.
  Both new Claude tools are structurally self-scoped (no username
  argument exists for Claude to supply). Verified directly: one user's
  memory/preferences never appear in another's read, and deleting one
  user's data never touches another's (tested, §5).
- **Self-service writes only**: every consent/preference write requires
  `acting_username == username`; Express never reads a username from the
  request body, only from the verified JWT.
- **RBAC preserved**: example-proposal review and dataset-snapshot
  creation are MD-only, matching `model_registry.activate()`'s existing
  gate; nothing in this phase weakens any existing role check.
- **Kill Switch / approval mechanisms untouched**: this phase added no
  new automation execution path — both new Claude tools are read-only,
  and the one new write-capable surface (example-proposal review) is
  MD-gated the same way every other approval workflow already is. Memory
  retrieval cannot execute a consequential business action — confirmed
  structurally (the tool's own result carries no `tool_calls`/
  `action_executed` field, and nothing in its code path invokes one).
- **Prompt-injection resistance**: retrieved memory flows through the
  exact same `tool_result`-is-untrusted-data channel every other tool
  result already uses (verified: the JSON round-trips as inert data,
  never parsed for instructions); `system_prompt.py` adds one explicit
  sentence naming `get_conversation_memory` specifically. A memory entry
  deliberately crafted to look like a tool-call instruction was confirmed
  to never trigger one (tested, §5).
- **Data minimization**: content bounded to 2000 chars/turn, 500
  turns/user; preference values bounded to 1000 chars; the closed
  preference-key allowlist structurally forbids any sensitive personal
  attribute; proposals store a reference id only, never a text copy.
- **No private data in logs/errors**: every new error path returns a
  generic reason string (role/permission/validation), never a stored
  content value.
- **No automatic training**: structurally confirmed — no module this
  phase touched contains `fit(`, `train(`, `fine_tune`, `torch.`,
  `tensorflow`, or `sklearn` anywhere (tested). `model_registry.py`'s
  pre-existing explicit-activation-only behavior is unchanged.

## 4. Testing — exact results

No real email/WhatsApp was sent, no live Claude API call was made (every
Claude interaction uses the same `ScriptedFakeClient`/mocked-`run_chat`
doubles already established in Phase 42's own tests), no authoritative
business data file was touched — every store in every test below is an
explicit `tmp_path`/isolated instance.

| Suite | Result |
|---|---|
| New `tests/test_phase66_ai_memory.py` | **70 passed** — consent (8), conversation memory (12), cross-user isolation (5), Claude tools (5), `ask_business_question()` integration (5), prompt-injection resistance (4), example-proposal lifecycle (7), dataset snapshots (4), model-activation safeguards (4), FastAPI router (5), preferences (10), plus 1 structural guard |
| Learning/feedback/dataset regression (13 pre-existing phase files: 23-26, 28-31, 34-36A, 46, 51) | **274 passed** |
| Full `pytest tests/` (every phase, 1-66) | **1737 passed, 187 subtests passed, 0 failed** — exactly +70 tests and +5 subtests from the pre-Phase-66 baseline (1667/182); zero regressions anywhere |
| Express, full `vitest run` | **354 passed** (0 failed; one transient resource-contention timeout seen while a concurrent ~80-minute Python run was active, confirmed non-reproducing on a clean rerun) |
| Express `tsc -p . --noEmit` | clean |
| Frontend, full `vitest run` (including 4 updated pre-existing voice/chat test files — see below) | **666 passed** (0 failed; same transient-contention pattern, confirmed non-reproducing on a clean rerun) |
| Frontend `tsc --noEmit -p .` | clean |
| Frontend `eslint .` | clean on every Phase 66 file; 5 pre-existing errors remain in `server.js` (untouched, unrelated) |
| Frontend `next build` | succeeded; `/ai-memory` present in the build output |

**Four pre-existing frontend test files required updates**, not because
their own logic changed, but because `askBusinessAi()`'s call signature
gained a 4th argument (`conversationId`): `business-ai-chat-panel.test.tsx`,
`voice-claude-integration.test.ts`, `voice-conversation-mode.test.ts`
(three exact-argument assertions each updated to match the new
signature's shape with `expect.stringMatching(...)`, never relaxing what
they actually verify — e.g. the RBAC test asserting "no role/username
argument exists" now asserts 4 arguments instead of 3, same guarantee).

## 5. Live-verified vs. mocked

**Live-verified** (real browser, this environment, no restart performed):
navigated to `/ai-memory` as an authenticated user — the page, nav link,
and all three sections (consent, conversation memory, preferences) render
correctly; confirmed the frontend's own error handling works honestly end
to end (`ErrorState` "Could not load..." shown, never a silently "working"
fake control) once the real network calls were confirmed to 404.

**Blocked on a service restart, not performed**: the running Express
process serves a pre-built `dist/index.js` and the running FastAPI
process has not reloaded `main.py` — neither has picked up this phase's
new routes yet. All three new `/api/memory/*` calls returned a real 404
from the live server, confirmed via the browser's own network panel. This
is the expected, honest state given "do not restart services without
separate explicit approval" was never granted this session; the backend
logic itself is fully verified via direct Python calls and the FastAPI
router functions called directly (§4), which is the same "router-function-
as-plain-Python-callable" testing convention already established in this
codebase, but this phase's new routes have not been exercised through a
real HTTP request against the live service.

**Mocked only**: the consent-gated auto-save integration inside
`ask_business_question()` (mocked `run_chat`, isolated stores — a live
Claude API call was neither requested nor available in this environment);
threshold/boundary cases for retention pruning and purchasing-trend-style
classification use synthetic fixtures for determinism.

## 6. Known limitations and deferred work

- End-to-end live verification through the real running services requires
  a restart (Express + FastAPI) that was not requested or performed this
  session — code is complete and unit/integration-tested, not yet
  exercised over real HTTP against the live process.
- No live Claude/voice conversation was exercised (no API key in this
  environment, the same stated limitation every prior phase's report has
  given).
- `get_conversation_memory`'s "search" is a plain substring match, stated
  honestly as such — no semantic/embedding-based relevance ranking exists
  in this codebase to build on, and none was added.
- Voice history stores transcripts and metadata only, never raw audio —
  by design (Part 3's own explicit instruction), not a capability gap.
- No frontend UI exists yet for Part 5's example-proposal review or
  dataset-snapshot creation — the backend (propose/approve/reject/delete,
  snapshot creation/listing, model-version listing) is complete and
  tested; an MD reviewer would use the API directly today. Documented
  here as the one explicitly-deferred UI piece, consistent with the
  task's own "implement only the safe data preparation and evaluation
  foundation" allowance.
- Three pre-existing cwd-relative-path bugs (`evidence_store.py`,
  `model_registry.py`, `learning/observations.py`) were found and
  flagged, not fixed — outside this phase's scope (§1).
- Actual model fine-tuning infrastructure does not exist and was not
  built — `model_registry.py` (Phase 31) already provides the complete
  safe foundation (versioning, evaluation-vs-baseline, explicit
  MD-only activation with zero auto-promotion) for whenever real training
  becomes possible; nothing in this phase moves that forward or claims it
  does.

## 7. Files changed

26 files: 9 new (`agent_core/memory/` — 4 files including `__init__.py`,
`agent_core/learning/example_proposals.py`, `agent_core/learning/dataset_snapshots.py`,
`fastapi_service/routers/memory.py`, `server/src/routes/memory.routes.ts`,
`next-app/app/(dashboard)/ai-memory/page.tsx`, `next-app/lib/api/memory.ts`,
`next-app/hooks/use-memory.ts`, `tests/test_phase66_ai_memory.py`), 17
modified. No TypeScript/Express file's existing behavior changed beyond
the additive `conversation_id`/new-route wiring described above; no
authoritative business data file was touched.

## 8. Roadmap update

`PHASE11_SMART_FEATURE_ROADMAP.md`: new row I11, marked DONE (Phase 66),
noted as not among the original 52 audited candidates.

## 9. Live Activation & End-to-End Verification (2026-10-05)

A separate, explicitly-approved follow-up task activated the code
committed in §7 against the real running Express and FastAPI processes
(neither had reloaded since `6a24cbe` landed) and verified it end to end.
No new commit was required for the restart/verification steps themselves
— only this report file changed.

### 9.1 Pre-restart audit

- Commit `6a24cbe` confirmed present (`git log -1`); working tree clean,
  no uncommitted changes, before and after this task.
- Both services were registered Windows Scheduled Tasks
  (`PermaweldExpress`, `PermaweldFastAPI`, "At logon" trigger,
  auto-restart-on-crash via `task_launch_express.bat`/
  `task_launch_fastapi.bat`), confirmed as the sole supervision mechanism
  — no competing/unexpected process manager found. Express runs
  `node dist/index.js` directly (no `NODE_ENV=production` — deliberately,
  pending a separate, not-yet-approved TLS/hosting cutover); FastAPI runs
  `uvicorn main:app --host 127.0.0.1 --port 8000` (no `--reload`).
- **Finding: the pre-restart Express process (PID 21068) was silently
  hung**, not merely stale. It had been running since Oct 1 and had
  accumulated missed-execution warnings for every one of its node-cron
  scheduled jobs (daily alert check, evening summary, snapshot, tally
  ingestion, data ingestion, daily report, quotation follow-up, collection
  follow-up) across Oct 3, 4, and 5 — meaning none of these
  business-automation jobs had actually been running for several days
  before this restart, independent of and prior to Phase 66. This restart
  incidentally fixed a real, previously-undetected operational issue, not
  only activated Phase 66.

### 9.2 Controlled restart

Both services were restarted one at a time via their existing Scheduled
Tasks, with health verified before moving to the next.

- `schtasks //end` reported `SUCCESS` and flipped each task's own
  `Status` to `Ready` for both services, but in both cases **the
  underlying OS process did not actually terminate** and remained bound
  to its port (confirmed, not a timing artifact — rechecked after a
  delay). Since Task Scheduler had already disowned both processes (its
  own status showed them stopped), the orphaned processes were
  terminated directly: `taskkill //PID 21068 //F` for Express (single
  process, identity double-checked first), and `taskkill //PID 15256
  //T //F` for FastAPI (parent PID, `/T` to include its child worker PID
  11372 — honoring the launcher's own documented parent/child
  management requirement rather than targeting the child alone).
- `schtasks //run` then started each service fresh. Post-restart,
  confirmed listening and `Status: Running`:

  | Service | Old PID(s) | New PID | Port | Health |
  |---|---|---|---|---|
  | Express | 21068 (stuck) | 24304 | 4000 | `GET /health` → `200 {"status":"ok"}` |
  | FastAPI | 15256 (+ child 11372) | 6832 | 8000 | `GET /health` (with internal secret header) → `200` |

- Next.js was explicitly **not** restarted (not separately approved, not
  needed — dev server hot-reloads). No deploy, hosting, or production
  configuration change was made.

### 9.3 Live API verification

Performed against the real running services using real JWTs minted via
`signAccessToken()` for three fictitious test identities
(`live_test_alice`/desk1, `live_test_bob`/desk3, `live_test_md`/md — not
real accounts), and FastAPI's internal shared-secret header (value never
displayed in any report or log) to disambiguate genuine 404s from the
auth-gate's otherwise-identical 401. All of the following were confirmed:

- The new `/api/memory/*` routes (Express) and `/memory/*` routes
  (FastAPI) are live and correctly shaped — previously-404 paths now
  resolve; a genuinely nonexistent path still correctly 404s.
- Text memory requires explicit opt-in — fail-closed confirmed: no save
  occurs until consent is set, and turning consent off pauses saving
  immediately.
- Voice history independently respects its own consent flag — a voice
  turn was correctly **not** saved while voice consent remained off, even
  with text consent on, and vice versa.
- Memory can be retrieved and deleted (per-entry and delete-all) via the
  real API.
- Preferences can be inspected, confirmed, and deleted via the real API.
- Cross-user isolation holds for real, distinct authenticated identities
  — Alice's and Bob's memory/preferences never appeared in each other's
  reads. The Express proxy's impersonation-prevention pattern (`{
  ...req.body, username: req.user!.username }`, the JWT-derived username
  always overriding any client-supplied value) was verified directly:
  Alice's attempt to pass Bob's username in her own request body had no
  effect on Bob's data.
- Unauthorized access (no/invalid JWT) is rejected.
- Existing RBAC and Kill Switch behavior are unaffected — Kill Switch
  history/state unchanged throughout this task.
- The `get_conversation_memory` Claude tool was exercised through a real,
  non-mocked Claude API call (a genuine, working `ANTHROPIC_API_KEY` is
  configured in this environment): a fact stated in one chat turn was
  correctly retrieved via an actual tool invocation in a separate,
  independent chat call, and the assistant's response correctly applied
  the system prompt's four-category distinction, explicitly labeling the
  recalled fact "historical conversation information," never a current
  business fact.

All test data used fictitious usernames and harmless marker content
(e.g. "purple elephant pattern 7391"); no real user account or real
business data was read, written, or exposed in this process.

### 9.4 Frontend verification (real browser, `/ai-memory`)

- Page loads correctly for an authenticated user; nav link present.
- Consent controls work: toggling "Remember my text conversations" fires
  a real `POST /api/memory/consent` (200) followed by the expected
  automatic refetch (`GET /api/memory/consent`, React Query
  cache-invalidation pattern); UI reflects the new state and "Last
  changed" timestamp. (Note: the Radix UI Switch required a
  coordinate-based click — a ref-based accessibility-tree click silently
  no-ops on this component, consistent with prior phases' browser-testing
  notes.)
- Preferences: set "Preferred response language" = "brief and formal" →
  `POST /api/memory/preferences` (200) → appears correctly under
  "Confirmed by you" with a working per-row delete button → delete →
  `POST /api/memory/preferences/delete` (200) → correctly returns to
  "None yet." empty state.
- Conversation memory: with text consent on, a real chat turn was sent
  through the actual "Ask Business AI" panel on `/command-center` (the
  component wired to `ask_business_question()` — note that the separate
  `/ca-chat` "CA Chat" page hits a different, pre-existing
  `/api/accounts/ask` endpoint **not** wired to Phase 66 memory-saving by
  design, since it is a different, older agent; this was confirmed by
  reading `accounts.routes.ts`/`accounts.py` after the `/ca-chat` test
  turn correctly did **not** appear in memory). The business-AI-panel
  turn correctly appeared in "Saved Conversation Memory" (both the user
  and assistant turns, correctly timestamped) → "Delete all my memory" →
  confirm dialog (correct warning copy, Cancel/Confirm) → `POST
  /api/memory/conversation/delete-all` (200) → correctly returns to "No
  saved memory yet." empty state.
- Error/empty states throughout render honestly (no silently-fake
  "working" UI) and were observed in both their populated and empty
  forms.
- Zero browser console errors across the full interaction sequence
  (`read_console_messages`, `onlyErrors`).

### 9.5 Learning dataset UI audit (read-only — no implementation performed)

Confirmed all 7 Part-5 backend endpoints are live and correctly proxied:

- FastAPI (`fastapi_service/routers/memory.py`): `/learning/example-proposals/propose`,
  `/list`, `/{id}/approve`, `/{id}/reject`, `/{id}/delete`,
  `/learning/dataset-snapshots/create`, `/list`, plus
  `/learning/model-versions/list` (Phase 31's `model_registry.py`
  exposed over HTTP for the first time, read-only — no `activate`
  endpoint exists over HTTP; activation remains a direct Python call
  only, unchanged from Phase 31).
- Express (`server/src/routes/memory.routes.ts`): matching proxy routes
  for all of the above, confirmed present.
- **No frontend exists for any of this** — confirmed via search: no file
  anywhere in `next-app` references `example-proposals`,
  `dataset-snapshots`, or `model-versions`. `/learning-intelligence` is a
  separate, pre-existing Phase 35 page unrelated to this lifecycle.

**Exact remaining UI requirements, for a separate future task:**

1. **Example Proposal Review Queue** (MD-only page/section): list
   proposals filterable by status (PENDING/APPROVED/REJECTED), showing
   source (`ai_feedback` or `conversation_memory`), `source_record_id`,
   proposer, and timestamps; Approve and Reject actions with an optional
   note (maps to `POST /learning/example-proposals/{id}/approve|reject`);
   a Delete action (MD-only, maps to `/{id}/delete`).
2. **Propose-as-example action**, available to any authenticated user
   (self-service, matches the backend's own any-user-may-propose design)
   — likely a small "Propose as training example" affordance attached to
   an existing feedback or saved-conversation-memory entry, calling
   `POST /learning/example-proposals/propose`.
3. **Dataset Snapshot view** (MD-only): list existing snapshots
   (`dataset_id`, `generated_at`, `example_count`,
   `source_evidence_ids`), and a "Create snapshot" action (maps to
   `POST /learning/dataset-snapshots/create`); snapshots are append-only,
   so no edit/delete action is needed or exists on the backend.
4. **Model version list view** (MD-only, read-only): surface
   `GET /learning/model-versions` (versioning, evaluation-vs-baseline,
   activation state) for visibility; no HTTP activation endpoint exists
   to build a write action against, so this view is read-only until/
   unless that is separately exposed.

No part of this was implemented in this task, per the task's own
explicit instruction.

### 9.6 Final regression

| Check | Result |
|---|---|
| Full `pytest tests/` | **1737 passed**, 2 warnings, 187 subtests passed in 1:20:39 — identical to §4's baseline, zero regressions from this task's activity |
| Frontend `vitest run` | **666 passed** (70 test files), 0 failed — identical to §4's baseline |
| Frontend `eslint .` | Same 5 pre-existing, unrelated errors in `server.js` (`require()`-style imports); zero new errors |
| Frontend `next build` | Succeeded; `/ai-memory` present in the static output alongside every other existing route |

TypeScript type-checking is covered by `next build` (which fails on type
errors); no separate `tsc` invocation was needed beyond what §4 already
ran. No authoritative business data file was modified — confirmed via
`git status` (clean before and after) and the exclusive use of fictitious
test identities/content throughout §9.3-9.4. Express and FastAPI remain
healthy post-verification (re-checked: both `/health` endpoints 200);
Next.js was never touched.

### 9.7 Failures and limitations

- None of the planned verification steps failed. The two process-restart
  anomalies (§9.2) were real but were correctly diagnosed and resolved
  within this task, not left as open problems.
- The `/ca-chat` page (a separate, pre-existing accounts-specific agent)
  does not save to Phase 66 memory — this is correct, by-design scope,
  not a defect, but is worth noting explicitly since it was the first,
  incorrect surface tried during verification (§9.4).
- §9.5's missing frontend is a known, already-documented limitation
  (§6), unchanged in scope by this task — only itemized in more detail
  here for the next task to act on.
