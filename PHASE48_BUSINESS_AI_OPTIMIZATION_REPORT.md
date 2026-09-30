# Phase 48 — Business AI Optimization + Learning Workflow Report

## 1. Executive Summary

Built a deterministic, evidence-based quality pipeline for the existing
"Ask Business AI" feature — feedback capture → classification → summary
→ deterministic improvement candidates → human-approved lifecycle —
without training, fine-tuning, or automatically changing anything
production-facing. Extended (never replaced) Phase 46's operational
feedback store with Phase 48's own 9-value taxonomy, request-id-based
idempotency, and token/latency metadata; added a new, clearly-separate
improvement-candidate registry mirroring `agent_core/learning/
model_registry.py`'s own append-only/explicit-activation pattern; added a
minimal feedback UI (3 buttons + optional explanation) to the real "Ask
Business AI" panel; and ran the whole pipeline against real evidence,
including a genuine live end-to-end verification through all three
running services (Express, FastAPI, and a real Claude API call).

No code path in this phase can train a model, auto-apply a prompt/tool
change, execute a business action, or bypass RBAC — verified structurally
by dedicated tests (Section 16 below), not just by design intent.

## 2. Existing Learning Architecture

Read in full before writing anything: `agent_core/learning/` (14 modules
— `evidence_store.py`, `recommendation_tracker.py`, `outcome_tracker.py`,
`evaluation.py`, `dataset.py`, `validator.py`, `accumulation.py`,
`automatic_observation.py`, `training_eligibility.py`,
`training_readiness.py`, `dataset_readiness.py`, `model_registry.py`,
`pending_feedback.py`, `training_contract.py`). This is a mature,
already-tested system for **recommendation evidence** (business-
monitoring alerts/recommendations, tracked from NEW → VIEWED →
ACCEPTED/REJECTED, with a strict no-invented-threshold philosophy
throughout — `training_readiness.py` explicitly never returns
`READY_FOR_TRAINING` since no MD-approved minimum dataset size exists).

This is a **different domain** from AI chat interactions (recommendation
evidence vs. question/answer quality), and per this phase's own explicit
instruction ("The Phase 46 operational feedback store is NOT
automatically the same thing as the formal Learning Evidence system.
Preserve that distinction unless there is a proven reason to bridge
them."), no bridge was built. A genuine architectural note found while
reading: `agent_core/learning/evidence_store.py`'s own `DEFAULT_STORE_DIR
= Path("data") / "agent_reports"` is a bare relative path — the same
defect class Phase 45-47 fixed three times elsewhere — but this specific
instance was **not** fixed this phase: `backup_system.py`'s own Phase
10.1 comments already document that both the repo-root and
`fastapi_service/` copies of `agent_reports/learning_evidence.json`
independently hold real, different, accumulated data, and the project's
established answer was to back up both rather than unify them. Unifying
now would require a real data-merge decision — out of this phase's
"do not refactor working architecture" scope — so it is documented here,
not touched.

Also read: `PHASE46_CONTROLLED_PRODUCTION_ROLLOUT_REPORT.md` in full —
confirms `agent_core/llm/feedback.py` (Phase 46's `AiFeedbackStore`) and
`agent_core/llm/telemetry.py` (Phase 44's `AiChatTelemetry`) as the two
existing pieces this phase extends.

## 3. AI Feedback Architecture

Extended `agent_core/llm/feedback.py` in place (same file, same store,
same durable-JSON convention) rather than creating a second store:

- **New fields** on `FeedbackRecord`: `request_id`, `updated_at`,
  `latency_ms`, `tool_call_count`, `input_tokens`, `output_tokens`,
  `insufficient_data_verdict` — all optional/additive, so every one of
  the 2 real records written in Phase 46 (before these fields existed)
  still loads correctly via `from_dict()`'s defaults (verified live —
  see §16).
- **Idempotency** (Section 19): `record()` now upserts by
  `(request_id, username)` when a `request_id` is supplied (a real
  per-turn id `agent_core.llm.client.ChatResult` already generates via
  `uuid.uuid4()`) — a resubmission or browser retry for the same answer
  updates the existing record instead of duplicating it. Callers with no
  `request_id` (including legacy data) keep the original always-append
  behavior, verified unchanged.
- New endpoints on the same router (`fastapi_service/routers/ai_chat.py`)
  and the same Express route file
  (`server/src/routes/aiChat.routes.ts`): `POST /api/ai/feedback`
  (extended), `POST /api/ai/feedback/:id/insufficient-data-review`
  (md-only), `GET /api/ai/quality/summary` (md-only),
  `GET /api/ai/quality/candidates` (md-only),
  `POST /api/ai/quality/candidates/generate` (md-only),
  `POST /api/ai/quality/candidates/:id/transition` (md-only),
  `POST /api/ai/quality/candidates/:id/test` (md-only).

## 4. Feedback Taxonomy

Replaced Phase 46's smaller, lowercase, provisional 6-value taxonomy with
this phase's own controlled 9-value set exactly as specified:
`CORRECT`, `NEEDS_CLARIFICATION`, `INCORRECT_FACT`, `WRONG_CUSTOMER`,
`MISSING_DATA`, `WRONG_TOOL`, `UNHELPFUL_REASONING`, `SYSTEM_ERROR`,
`OTHER`. An unrecognized value collapses to `OTHER` (never rejected, so a
slightly-off client never loses a real piece of feedback). Two existing
Phase 46 tests that hardcoded the old lowercase values were updated to
the new taxonomy (`wrong_number` → `INCORRECT_FACT`, `other` → `OTHER`)
— a deliberate, phase-instructed vocabulary change, not a weakened
assertion; both tests verify the exact same behavior as before, just with
current category names. The 2 real Phase-46-era records already on disk
keep their original lowercase labels (`wrong_number`) rather than being
retroactively relabeled — confirmed live (§16) — matching the "never
retroactively reclassify historical data" convention
`agent_core/learning/` already established.

## 5. Quality Evaluation

`agent_core/llm/quality.py::summarize_quality()` — a pure aggregation
(mirrors `agent_core/learning/accumulation.py`'s own read-only-view
pattern) answering exactly the questions Section 5 lists: an explicit
count for every one of the 9 categories (never omitted, even at 0), the
top 5 recurring (category, tool) problem pairs, and an honest trend
(chronological first-half vs. second-half accept rate, or
`INSUFFICIENT_DATA` when there are fewer than 4 records to compare — no
fabricated percentage from too little evidence).

**Real current state** (6 real records — 2 from Phase 46, 4 added this
phase during live verification, all genuine, none synthetic):

```
total_evaluated_interactions: 6
by_category: CORRECT=3, NEEDS_CLARIFICATION=1, INCORRECT_FACT=1, all others=0
top_recurring_problems: [wrong_number/get_sales_intelligence: 1,
                          NEEDS_CLARIFICATION/get_outstanding_intelligence: 1,
                          INCORRECT_FACT/get_customer_360: 1]
recent_trend: earlier_accept_rate=0.333, recent_accept_rate=0.667 (3 vs 3)
```

## 6. Grounding Evaluation

Section 6's four quality dimensions (factual correctness, correct tool
usage, customer identity correctness, data availability correctness) were
already established with substantial real evidence in Phase 45/46 (42
real Claude API interactions, individually grounding-checked against the
real deterministic services — see those reports' own §12/§5 tables) —
not re-derived here per this phase's "do not unnecessarily rerun
expensive suites" economy instruction. What this phase adds is the
**mechanism** to keep doing this going forward:
`FeedbackRecord.grounded_answer_status` is always populated (the real
`ChatResult.status`), and the new `insufficient_data_verdict` field
(§8) gives a reviewer a durable place to record "I checked the tool
result against the answer and here's the verdict" per interaction,
without re-storing the underlying business figures a second time.

## 7. Customer Identity Quality

`WRONG_CUSTOMER` is a first-class taxonomy value with a fixed `HIGH`
severity (`agent_core/llm/quality.py::_SEVERITY_BY_CATEGORY`) — verified
by a dedicated test (`TestCustomerIdentityErrorVisibility`, §16). No
identity rule was touched: a structural test
(`test_wrong_customer_never_auto_merges_identity_it_only_reports`)
confirms `agent_core/llm/feedback.py` and `quality.py` contain zero
references to `resolve_or_create_canonical_customer`, `merge_customer`,
or any identity-mutation function — this module only *reports*
identity-related feedback, never resolves or merges anything. The
existing VERIFIED/MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED rules
(`agent_core/customer_identity/`) are entirely unmodified — re-confirmed
by the Phase 44-47 regression suites, all still green (§17).

## 8. Missing Data Analysis

`agent_core/llm/feedback.py` adds `record_insufficient_data_review()` —
an MD-only, explicit human judgment call recording one of three verdicts
per Section 8: `CORRECTLY_REPORTED`, `INCORRECTLY_CLAIMED_UNAVAILABLE`,
`FABRICATED_DESPITE_MISSING`. Never auto-computed (there is no
deterministic way to know from the feedback record alone whether "no
data" was genuinely true) — a human reviewer makes this call, same
authorization gate (`APPROVER_ROLES`) as every other production-facing
judgment in this codebase. Verified live end-to-end (§16): non-MD
correctly rejected (`PermissionError`), invalid verdict correctly
rejected (`ValueError`), and a real MD submission correctly recorded.

## 9. Tool Selection Analysis

`agent_core/llm/quality.py::analyze_tool_selection()` — question →
selected tool → expected tool → result, exactly as Section 9 specifies.
**Run against real evidence** (Section 16: real pilot data, not
fabricated) — all 42 real Claude interactions from
`PHASE45_REAL_DATA_PILOT_REPORT.md` and
`PHASE46_CONTROLLED_PRODUCTION_ROLLOUT_REPORT.md`, using the expected-tool
ground truth already documented and verified in those reports' own
grounding tables:

```
total_records_considered: 42
correct_tool: 36
wrong_tool: 0
no_tool_when_required: 0
unnecessary_tools: 6
```

The 6 "unnecessary_tools" cases were individually reviewed, not just
counted: all 6 are legitimate multi-tool enrichment (e.g. "what should I
do about Valv Technologies" correctly pulling both
`get_outstanding_intelligence` AND `get_customer_360` for a fuller
answer; a "total outstanding" question correctly cross-referencing
`get_business_intelligence` for context) — not tool-selection defects.
This is an honest finding, not spun either way: the structural signal
(more tools than the single-tool ground truth) is real, but manual review
shows it reflects good synthesis behavior, not a quality problem. No
`WRONG_TOOL` instance was found in this real evidence. The tool allowlist
itself was never touched — confirmed by a structural test
(`test_allowlist_is_never_loosened_by_this_analysis`, §16).

## 10. Improvement Candidates

`agent_core/llm/quality.py::generate_improvement_candidates()` — one
deterministic candidate per non-`CORRECT` category with at least one real
piece of evidence (no invented threshold; every real category with
evidence gets a candidate, confidence scales honestly with the evidence
count: `LOW` <3, `MEDIUM` 3-5, `HIGH` ≥6). Each candidate has exactly the
7 fields Section 11 requires: issue, evidence_count, affected_category,
affected_tool_area, severity (fixed lookup table — `WRONG_CUSTOMER`/
`INCORRECT_FACT` HIGH, `MISSING_DATA`/`WRONG_TOOL`/`SYSTEM_ERROR` MEDIUM,
rest LOW), confidence, recommended_change (a fixed template per category
— a human-reviewable starting point, never auto-applied).

**Real candidates generated from current evidence** (persisted in
`agent_core/llm/improvement_candidates.py`'s `ImprovementCandidateStore`,
verified live via `POST /ai/chat/quality/candidates/generate`):

| candidate_id | category | evidence | severity | confidence | status |
|---|---|---|---|---|---|
| cand_f8e974e9... | INCORRECT_FACT | 1 | HIGH | LOW | TESTED |
| cand_42421b40... | wrong_number (legacy) | 1 | LOW | LOW | IDENTIFIED |
| cand_a77832... | NEEDS_CLARIFICATION | 1 | LOW | LOW | IDENTIFIED |

The "wrong_number" candidate demonstrates the pipeline correctly handling
legacy-taxonomy evidence without crashing or silently dropping it.

## 11. Candidate Evaluation

`ImprovementCandidateStore.attach_before_after_test()` — one BEFORE/AFTER
test record per candidate, md-only, with a mandatory `synthetic: bool`
flag (Section 16: "For any synthetic evaluation, clearly mark it
SYNTHETIC"). Verified live: attached one **SYNTHETIC** test to
`cand_f8e974e9...` (question text explicitly prefixed `"SYNTHETIC:"`,
`synthetic=True`) to prove the mechanism works end-to-end — this was a
demonstration of the harness, not a real evaluation of a real prompt
change, and is labeled as such in the stored record. No real prompt
variant was actually deployed or tested against live Claude this phase
(that would require first drafting a real alternative prompt/tool
description, which is future work once a candidate reaches `APPROVED`).

## 12. Human Approval

Full lifecycle implemented and verified live end-to-end through the real
API: `IDENTIFIED → UNDER_REVIEW → TESTED → APPROVED → DEPLOYED`, or
`REJECTED` from any non-terminal state. MD-only at every transition
(`agent_core.approval.approval_rules.APPROVER_ROLES`, the same gate
`model_registry.py`'s `activate()` already uses) — a non-MD role gets a
403 (verified live via TestClient and via the store layer's own
`UnauthorizedCandidateTransitionError`). Skip-stage transitions are
refused (`InvalidCandidateTransitionError`, verified live: `IDENTIFIED →
DEPLOYED` directly was rejected with a 400). `DEPLOYED` is a **status
label only** — a dedicated test
(`TestProductionChangeSafety::test_no_deploy_side_effects_in_module_source`)
confirms `improvement_candidates.py` contains no file write outside its
own store path, no `subprocess`/`os.system`/`exec` call, and no reference
to `system_prompt.build_system_prompt =` (an actual reassignment) — only
its own docstring's prose explains what it does *not* do.

## 13. Dataset Readiness

Honest, current, real counts — deliberately not manipulated to look
ready:

| Metric | Value |
|---|---|
| Total AI-chat feedback interactions | 6 |
| Labeled (has an issue_category) | 3 |
| Distinct days with evidence | 2 (2026-09-21, 2026-09-22) |
| Categories with any evidence | CORRECT, NEEDS_CLARIFICATION, INCORRECT_FACT (3 of 9) |
| Categories with zero evidence | WRONG_CUSTOMER, MISSING_DATA, WRONG_TOOL, UNHELPFUL_REASONING, SYSTEM_ERROR, OTHER (6 of 9) |

**This is explicitly insufficient for any training-oriented use** — 6
total records, most from this phase's own live verification rather than
organic real-user usage (only 2 predate this phase). No threshold is
invented to claim otherwise; this mirrors exactly
`agent_core/learning/training_readiness.py`'s own refusal to report
`READY_FOR_TRAINING` without an approved minimum. Blockers, stated
plainly: (1) too few total interactions, (2) 6 of 9 categories have zero
real evidence, (3) temporal coverage is 2 days, entirely within this
development session, not organic usage over time. The pipeline itself
(collection → evaluation → candidate generation → approval) is real and
tested; the *evidence volume* is not.

## 14. Privacy

No full Excel file, customer database, quotation file, or Tally database
copy exists anywhere in `agent_core/llm/feedback.py`,
`agent_core/llm/quality.py`, or `agent_core/llm/improvement_candidates.py`
— verified structurally (§16, `TestDataMinimization`): `question` is
bounded to 500 characters, `explanation` to 1000, `summarize_quality()`'s
return value never contains raw question text (a marker string embedded
in a test question was confirmed absent from the summary's own string
representation), and `FeedbackRecord`'s field set was checked to contain
no `full_customer_record`/`raw_excel_data`/`customer_database`/
`tally_database` field. The improvement-candidate store holds only
aggregate counts and short template text — never a copy of any
individual interaction's full content.

## 15. Security

- **Only authenticated users can submit feedback**: `POST /api/ai/feedback`
  sits behind Express's `requireAuth` (unchanged router-level middleware);
  role/username always come from the verified JWT, never the request body
  (matches the exact `/api/ai/chat` convention already established).
- **Role restrictions preserved**: every new md-only endpoint
  (`/quality/summary`, `/quality/candidates`, `/quality/candidates/
  generate`, `/quality/candidates/:id/transition`,
  `/quality/candidates/:id/test`,
  `/feedback/:id/insufficient-data-review`) is gated at BOTH the Express
  layer (`requireRole("md")`) and the FastAPI layer (internal role check
  / `APPROVER_ROLES`) — defense in depth, matching the existing
  `/telemetry` and `/feedback/summary` pattern. Verified live: non-md
  403'd at both the store layer (unit test) and the real running FastAPI
  layer (TestClient).
- **Feedback cannot mutate business records**: structural test
  (`TestNoActionExecution`) confirms zero references to
  `execute_action`/`action_center`/`approval_engine.approve`/
  `safe_action_executor` anywhere in the new modules.
- **Users cannot edit historical evidence arbitrarily**: the only mutation
  path is `record()`'s idempotent upsert (scoped to the submitting user's
  own `(request_id, username)` pair — one user can never overwrite
  another's feedback) and the MD-only review/transition functions.
- **AI feedback cannot execute actions**: same structural guarantee as
  above; no tool, no Action Center call, no Approval Engine call exists
  in this phase's code.
- **No secrets captured**: `FeedbackRecord` has no field for any secret;
  the live end-to-end verification transcript (§16) was checked and
  contains no API key, JWT, or internal secret value.

## 16. Tests

New file: `tests/test_phase48_business_ai_optimization.py` — 38 tests,
all passing, covering exactly Section 20's A-N list using isolated
temporary stores throughout (never the real production `ai_feedback`/
`ai_improvement_candidates` data):

- A. Feedback creation (with full Phase 48 metadata)
- B. Duplicate feedback / idempotency (same request_id upserts; different
  users with the same request_id do not merge; no-request_id legacy
  behavior preserved)
- C. Feedback classification taxonomy (exact 9 values; unknown collapses
  to OTHER)
- D. Quality evaluation (per-category counts always explicit; small-sample
  trend honestly reported as insufficient; real counts verified accurate)
- E. Customer identity error classification (WRONG_CUSTOMER is HIGH
  severity; structural no-auto-merge guarantee)
- F. Missing-data classification (all 3 verdicts recordable by MD;
  non-MD/invalid-verdict rejected)
- G. Wrong-tool classification (correct/wrong/no-tool/unnecessary-tools,
  all four outcomes; records without a known expected tool are skipped,
  not miscounted; tool allowlist never referenced)
- H. Improvement candidate generation (all required fields present;
  CORRECT never generates a candidate; confidence scales with evidence)
- I. Candidate approval workflow (full lifecycle to DEPLOYED; skip-stage
  refused; REJECTED reachable from any non-terminal state; terminal
  states accept no further transition; upsert refreshes evidence without
  resetting review progress)
- J. Production-change safety (DEPLOYED is a status label only — no file
  write outside the store's own path, no subprocess/exec/reload call)
- K. RBAC (every non-md role rejected at the store layer)
- L. Data minimization (bounded lengths, no raw question text in
  aggregate output, no forbidden full-copy fields)
- M. No action execution (no Action Center/Approval Engine reference
  anywhere in the new modules)
- N. Dataset readiness preservation (the real, untouched
  `agent_core.learning.training_readiness.assess_training_readiness()`
  still runs and still correctly never reports `READY_FOR_TRAINING`; the
  new AI feedback store is confirmed to be a genuinely different store
  from the Learning Evidence store, not a silent alias)

**Live, real end-to-end verification** (beyond the unit tests above): all
three services (FastAPI, Express, Next.js) were started for real, a real
JWT was minted via the existing `signAccessToken()`, a real
`POST /api/ai/chat` call was made (real Claude API, real
`get_inventory_intelligence` tool call, real grounded stock-health
answer, real `request_id`), and that exact `request_id` was then used to
submit real feedback via `POST /api/ai/feedback` — proving the full
browser-to-Claude-to-feedback-store path the new UI component
(`business-ai-chat-panel.tsx`) depends on actually works, not just that
its TypeScript compiles. (The Chrome browser-automation extension was not
connected in this environment, so the UI's DOM rendering/click behavior
itself was not visually verified — covered instead by this real API-level
round trip plus clean `tsc`/`eslint`/production-build results; see §22
Remaining Limitations.) The 3 dev servers were stopped and the temporary
token-minting script deleted after verification — no process or file was
left behind.

## 17. Regression

Targeted regression (Section 21: "do not unnecessarily rerun expensive
unrelated suites multiple times" — a full 1,196-test run was not repeated
this phase; the areas Section 21 explicitly names were run directly):

| Suite | Tests | Result |
|---|---|---|
| `test_phase48_business_ai_optimization` (new) | 38 | OK |
| `test_phase46_controlled_rollout` (taxonomy-change impact) | 16 | OK |
| `test_phase45_real_data_pilot`, `test_phase44_production_hardening` | 28 | OK |
| `test_phase42_claude_reasoning_layer`, `test_phase43_llm_evaluation_security` (Claude) | — | OK |
| `test_phase37_business_intelligence` (Business Intelligence) | — | OK |
| `test_phase38_action_center`, `test_phase39_persistent_action_state` (Action Center) | — | OK |
| `test_phase28_canonical_identity` (Customer 360/Identity) | — | OK |
| `test_phase23/24/26_learning*`, `test_phase31_model_registry_and_eligibility` (Learning) | — | OK |
| `test_phase41_e2e_intelligence_validation` | — | OK |

**Combined: 356/356 tests passing, exit code 0** (1 skipped, expected —
the live-API-key-gated smoke test, same as every prior phase). Server
(Express): 179/179 passing (`--no-file-parallelism`; default parallel
mode hit the same pre-existing CPU-contention flake on
`app.cors.test.ts` documented since Phase 43, confirmed not a regression
by the isolated re-run). Frontend: `npx tsc --noEmit` clean, `npm run
lint` clean, `npm run build` succeeded (all ~55 routes), zero secrets in
the built output (grepped). Real backup run: 30 files, 0 failed, both new
data directories (`ai_feedback`, `ai_improvement_candidates`) correctly
included.

Data integrity: all 4 authoritative file hashes and the 708/108 customer
identity counts confirmed byte-identical before and after every test run
and the live end-to-end verification in this phase.

## 18. Bugs Found

None. This phase's work was additive (new fields, new modules, new
endpoints, a new UI affordance) rather than corrective — no genuine
defect in existing architecture was found during this phase's
investigation. The one architectural observation worth recording (§2 —
`evidence_store.py`'s own bare-relative-path `DEFAULT_STORE_DIR`) is a
**pre-existing, already-documented, consciously-accepted** tradeoff
(per `backup_system.py`'s Phase 10.1 comments), not a newly-discovered
bug — and per this phase's fix policy ("Fix only genuine defects... Do
not refactor working architecture"), it was left untouched rather than
speculatively "fixed" with a real data-merge decision outside this
phase's scope.

## 19. Fixes Applied

None required — see §18.

## 20. Remaining Limitations

- **Real evidence volume is tiny** (6 records, 2 days, 2 of them predating
  this phase) — explicitly insufficient for any training-oriented
  conclusion, stated honestly in §13 rather than dressed up.
- **6 of 9 taxonomy categories have zero real evidence** (`WRONG_CUSTOMER`,
  `MISSING_DATA`, `WRONG_TOOL`, `UNHELPFUL_REASONING`, `SYSTEM_ERROR`,
  `OTHER`) — the pipeline is proven to handle them correctly (unit tests),
  but no real interaction has yet fallen into most of these buckets.
- **The UI's actual DOM rendering was not visually verified** — the
  Chrome browser-automation extension was not connected in this
  environment. Compensated with a real end-to-end API round trip
  matching exactly what the component's `fetch` calls send/receive, plus
  clean `tsc`/`eslint`/production build, but a human should still click
  through the real feature once before relying on it in front of a real
  user.
- **The BEFORE/AFTER candidate-evaluation mechanism was demonstrated, not
  exercised for a real candidate** — the one test attached was explicitly
  `synthetic: True` and clearly labeled as such; no real prompt/tool
  description variant was drafted or tested this phase.
- **No candidate has been genuinely `APPROVED`/`DEPLOYED`** — the
  `cand_f8e974e9...` demonstration was manually walked through
  `IDENTIFIED → UNDER_REVIEW → TESTED` during verification and left there
  deliberately (not pushed all the way to DEPLOYED against real evidence
  this thin) — a real operator decision, not a code limitation.

## 21. Future Learning Readiness

The mechanism Section 5's pipeline (interaction → feedback →
classification → evidence → evaluation → candidate → human approval) is
now real, tested, and running against real (if still small) evidence.
What is needed before this becomes a meaningful ongoing quality process,
not what is needed to train anything (that boundary is untouched — see
§18/§19, nothing here trains or fine-tunes any model, per Section 14's
explicit prohibition):

1. Real users need to actually use the feedback buttons over real usage
   (days/weeks), not just this phase's own verification clicks — the
   taxonomy and pipeline are ready to receive that evidence.
2. Once evidence exists across more of the 9 categories, re-run
   `generate_improvement_candidates()` for a genuinely representative
   picture — the mechanism already upserts correctly as evidence grows.
3. A real candidate should be walked through a real BEFORE/AFTER test
   (not synthetic) once one has enough real evidence (`confidence: HIGH`,
   6+ occurrences) to be worth an MD's review time.
4. Training itself remains explicitly out of scope for any future phase
   until a real MD-approved minimum dataset size is defined (the same
   standing gap `agent_core/learning/training_readiness.py` already
   documents for recommendation evidence) — this phase does not propose
   one, per Section 14's explicit instruction not to invent a
   training-readiness threshold.

---

PHASE 48 PASS WITH LIMITATIONS
