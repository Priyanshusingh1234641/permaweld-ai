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
