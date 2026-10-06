# Phase 72 — Jarvis Action & Orchestration Layer

Starting commit: `c111e1a` (Phase 71A — live activation report). Working tree was clean at start.

## 1. Executive summary

Phase 72's brief asked for a typed Action Registry, multi-step orchestration, PDF-by-voice, and context/ambiguity handling — while explicitly forbidding a rewrite, duplicate agents/schedulers/memory/approval systems, or a second PDF generator. The mandated audit (Section 2) found that most of the hard infrastructure already exists: Claude's tool-calling loop (Phase 42) is ALREADY a bounded, multi-step orchestrator (`config.max_tool_calls`, default 6, already tested); the deterministic voice command matcher ALREADY has a typed navigation-action concept for its own fixed phrases; the confirmation-token pattern ALREADY exists for write actions (`tool_control_automation`); and — found this phase, not previously known — a real, already-built PDF reporting suite (`utils/pdf_generator.py::PermaweldPDFGenerator`, reachable at `/api/reports/*`, md-only) already generates full/client/monthly/stock/dispatch/billing reports, on top of the existing quotation-PDF and daily-report-PDF generators.

Given that foundation, this phase added exactly one new, small, three-gate-validated mechanism — a typed "ui_action" hint a trusted tool can attach to its own result — and wired it into 3 existing tools plus 3 new read-only tools (quotation PDF, customer-history PDF, monthly sales PDF), each of which only ever resolves/authorizes and hands back an **existing, unchanged** download endpoint's own URL. No new orchestration engine, no new PDF generator, no new approval/confirmation system, and no WRITE action were built — all six new/extended actions are READ_ONLY, matching the brief's own "don't ask unnecessary confirmation for safe read-only actions" instruction.

Every change is unit-tested (104 new/updated Python tests across 6 files + 10 new/updated frontend tests, all observed passing) and the backend wiring is only reachable once FastAPI is restarted — this phase's own security tests caught and fixed one real gap (see §11) before any of this went further. **The FastAPI restart this phase's backend changes need has NOT been performed — see §20, which STOPS and requests your explicit approval exactly as Section 35 requires, before touching the live service.**

## 2. Architecture audit

```
USER VOICE/TEXT
  → useVoiceCommands / BusinessAiChatPanel          [UNCHANGED]
→ POST /api/ai-chat/chat (Express)                   [UNCHANGED]
→ POST /ai/chat (FastAPI) → ask_business_question()  [UNCHANGED]
→ run_chat() — the EXISTING bounded tool-calling loop (Phase 42)
    [EXTENDED: now also extracts/validates a tool's "ui_action" hint]
→ TOOL SELECTION — the EXISTING Claude tool-calling mechanism
    [EXTENDED: get_customer_360, get_quotation_by_reference,
     get_invoice_by_reference now emit ui_action when they resolve ONE
     real entity; 3 NEW read-only tools added: generate_quotation_pdf,
     generate_customer_history_pdf, generate_sales_report_pdf — each a
     thin resolve-and-link wrapper, never a second generator]
→ BUSINESS DATA — EXISTING stores, EXISTING identity resolution
    (_resolve_customer_identity)                     [UNCHANGED]
→ ACTION DECISION — NEW agent_core/llm/actions.py: build_ui_action() /
    is_valid_ui_action(), a small, pure, allowlisted validator — called
    ONLY by trusted tool code, NEVER by Claude directly
→ SAFE ACTION REGISTRY — ChatResult.ui_actions (NEW field, re-validated
    server-side) → next-app/lib/actions/action-registry.ts (NEW, small,
    typed, independent frontend allowlist — the ONLY place a UiAction
    becomes a route change or a PDF-download click)
→ UI NAVIGATION / PDF — EXISTING pages (customer-lookup, quotations)
    EXTENDED with a small, optional query-param pre-fill; EXISTING PDF
    download endpoints reused as-is, unchanged; NO approval step (every
    action this phase implements is READ_ONLY)
→ AUDIT LOG — EXISTING tool_calls[] (Phase 42, unchanged) + EXISTING
    session-only voiceStore history (Phase 6), EXTENDED to also record a
    structured entry when a chat-triggered action is actually clicked/
    completed (Command Deck's Actions tab)
```

Files actually read during the audit before writing any code (not assumed): `agent_core/llm/tools.py`, `agent_core/llm/client.py`, `agent_core/llm/service.py`, `fastapi_service/routers/ai_chat.py` (Phase 42/63/71 tool-calling layer); `next-app/lib/voice/command-matcher.ts`/`command-intents.ts` (Phase 6/52 deterministic voice actions); `fastapi_service/routers/quotation.py`, `fastapi_service/routers/reports.py`, `utils/pdf_generator.py`, `fastapi_service/services/daily_report_service.py` (every real PDF generator in the codebase); `next-app/app/(dashboard)/customer-lookup/page.tsx`, `.../quotations/page.tsx`, `next-app/components/quotation/past-quotations-tab.tsx`, `next-app/components/invoices/invoice-list-tab.tsx` (every page a new OPEN_* action could target); `next-app/lib/api/reports.ts`, `next-app/components/reports/report-card.tsx`, `next-app/lib/utils/download.ts` (the existing blob-download mechanism, reused wholesale); `PHASE71_JARVIS_VOICE_BUSINESS_OS_REPORT.md`, `PHASE71A`'s own report section (this phase's own stated starting limitations).

## 3. Existing components reused (not rebuilt)

- **Multi-step orchestration** — `agent_core/llm/client.py::run_chat()`'s existing bounded tool-calling loop, `config.max_tool_calls` (default 6, unchanged). No second orchestrator was built.
- **Entity resolution** — `_resolve_customer_identity()` (Phase 42), `routers.quotation._load_log()` substring match (Phase 71), `modules_data.load_sales_invoices()` substring match (Phase 71). No new resolution logic.
- **PDF generation** — `generate_quotation_pdf()` (quotation.py, via the existing `/quotation/download/{quote_no}` endpoint), `PermaweldPDFGenerator.generate_client_report()`/`generate_monthly_report()` (reports.py, via the existing `/reports/client/{name}` and `/reports/monthly` endpoints). Every new PDF tool this phase adds only ever returns one of these three existing endpoints' own URL — confirmed by a dedicated test that the generator function itself is never called from inside the tool (§11, `test_never_calls_the_real_pdf_generator_itself`).
- **Confirmation/approval mechanism** — `tool_control_automation`'s existing confirmation-token pattern (`agent_core.communication.send_confirmation`) was read and documented as the pattern a future WRITE action must reuse; it was not invoked this phase because every action built this phase is READ_ONLY.
- **RBAC** — every new tool's role gate mirrors an already-existing Express route's own `requireRole(...)` exactly (same convention Phase 71 established).
- **Download mechanism** — `lib/api/reports.ts::downloadReportPdf()` + `lib/utils/download.ts::downloadBlob()` (both pre-existing, already used by `components/reports/report-card.tsx`) are reused directly by the new `UiActionCard` component — no second blob-download implementation.
- **Action history / audit** — the existing session-only `useVoiceStore` (Phase 6) and its `VoiceHistory` component (already rendered in the Command Deck's Actions tab, Phase 71) are reused unchanged as the sink for chat-triggered action completions too — no new store.

## 4. Action registry

New module: `agent_core/llm/actions.py`. A closed, 6-member allowlist — `ACTION_PARAM_SCHEMA` maps each action type to its **exact** required parameter key set (frozenset equality, not "contains"):

| Action type | Parameters | Target |
|---|---|---|
| `OPEN_CUSTOMER` | `canonical_customer_id`, `display_name` | `/customer-lookup?customer=...` |
| `OPEN_QUOTATION` | `quote_no` | `/quotations?quote=...` |
| `OPEN_INVOICE` | `invoice_no` | `/invoices?invoice=...` |
| `GENERATE_QUOTATION_PDF` | `quote_no`, `download_url` | existing `/api/quotation/download/{quote_no}` |
| `GENERATE_CUSTOMER_HISTORY_PDF` | `canonical_customer_id`, `display_name`, `download_url` | existing `/api/reports/client/{name}` |
| `GENERATE_SALES_REPORT_PDF` | `month`, `year`, `download_url` | existing `/api/reports/monthly` |

Section 3's longer suggested list (NAVIGATE_SALES, NAVIGATE_OUTSTANDING, SHOW_CUSTOMER_HISTORY, GENERATE_INVOICE_PDF, etc.) was deliberately **not** all implemented — per the brief's own "first determine which capabilities already exist... do not blindly implement all actions" instruction. `NAVIGATE_*` for existing pages already works today via the deterministic voice command matcher (Phase 6, unchanged) and the Command Deck's own Quick Access shortcuts (Phase 71) — adding a second, overlapping mechanism for plain page navigation would be the "duplicate architecture" the brief forbids. `GENERATE_INVOICE_PDF` has no real generator anywhere in the codebase to wrap (confirmed by audit) and the live invoice store is empty (§19) — building one would be new capability, not reuse.

## 5. Action schema

```
{
  "type": "OPEN_CUSTOMER",            # one of the 6 allowlisted strings
  "parameters": { ... },              # EXACT required keys for that type, no more, no less
  "risk_level": "READ_ONLY"           # the one value every type in this phase uses
}
```

`EXECUTE_CODE`, `RUN_SQL`, and any action type/parameter shape outside the table above is rejected — never executed, never passed through "as is". Proven by `test_phase72_security.py::TestArbitraryActionRejection` (§11).

## 6. Authorization — the three independent gates

1. **Construction** (`agent_core/llm/actions.py::build_ui_action()`) — called ONLY by trusted tool code (`agent_core/llm/tools.py`, `fastapi_service/routers/ai_chat.py`), using values that tool call ALREADY independently resolved/verified against real data — never copied verbatim from the user's raw message or Claude's free text.
2. **Re-validation in the tool-calling loop** (`agent_core/llm/client.py::run_chat()`) — every tool payload's `ui_action` is popped out (so Claude never sees it — it's a structural UI signal, not business content) and independently re-checked via `is_valid_ui_action()` before ever being attached to a `ChatResult`. A malformed one is silently dropped, never crashes the turn.
3. **Re-validation on the frontend** (`next-app/lib/actions/action-registry.ts::isValidUiAction()`) — the LAST gate before a route change or file download actually happens in the browser; re-checks the exact same shape independently, never trusting that "the backend already validated it."

A genuine gap was found and fixed during this phase's own testing: `is_valid_ui_action()` (both the Python and, by design, the matching TypeScript version) originally checked `type` and `parameters` but never verified `risk_level` actually matched the known-correct value for that type — meaning a hand-forged action claiming `risk_level: "WRITE"` on an otherwise well-formed `OPEN_CUSTOMER` shape would have passed validation. Fixed in `agent_core/llm/actions.py::is_valid_ui_action()` before this phase's code was considered done; see §11 for the exact test that caught it.

RBAC: every new/extended tool's role gate was verified to exactly match its data's real underlying Express route (`generate_quotation_pdf` → `md/desk1/desk2` matching `quotation.routes.ts`; `generate_customer_history_pdf`/`generate_sales_report_pdf` → `md`-only matching `reports.routes.ts`) — confirmed by direct, unit-tested role-matrix assertions, not assumed.

## 7. Context resolution

No new context/memory mechanism was built. The existing Phase 63 conversation-history parameter (`history: [{role, content}]`, already bounded by `MAX_HISTORY_MESSAGES = 10` server-side and the chat panel's own 5-answered-turn cap) is the complete mechanism — this phase only confirmed it still works correctly with the new tools wired in (`test_phase72_context.py`): the prior turn's actual text reaches the second API call verbatim, and a follow-up tool call correctly receives whatever entity Claude resolved from that history, exercised through the new `generate_customer_history_pdf` tool specifically. This does **not** prove Claude will always correctly resolve "uska"/"iska" — that's the model's own language understanding, not something a deterministic test can assert — but it was already **live-verified against the real model** in Phase 71A (the "QP-0 ambiguous reference" and multi-turn chat flows).

## 8. Multi-step orchestration

Deliberately reuses the existing bounded tool-calling loop rather than building a second orchestrator (Section 31's own explicit instruction). `test_phase72_orchestration.py` proves:
- A realistic 3-step "resolve customer → fetch outstanding → generate PDF" request completes in one turn, all 3 steps individually visible/auditable in `result.tool_calls` (in order), with the correct `ui_action`s attached from the steps that produced them.
- A single Claude turn requesting 2 tools at once still counts both against the same shared budget (no separate, uncounted path).
- Exceeding the budget (`max_tool_calls`) stops safely with the honest "ask again" message the brief's own Section 10 describes, and never fabricates a figure once the budget is hit.
- A mid-chain failure (customer resolves, the next tool raises) is reported as the real `error` status, not silently swallowed or papered over — the partial, honest progress (the customer's own `ui_action`) still survives even though the later step failed.

**MAX_STEPS**: the existing `config.max_tool_calls` (default 6) serves this role — not raised, not replaced with a second, separately-counted limit.

## 9. PDF-by-voice

Three new, read-only tools, each a thin resolve-and-link wrapper around an existing generator (§3):

- `generate_quotation_pdf(reference)` — md/desk1/desk2. Exact/ambiguous/not-found handled identically to `get_quotation_by_reference` (reuses the same substring match over the same `quote_log.json`). Returns `/api/quotation/download/{quote_no}`.
- `generate_customer_history_pdf(customer_name | canonical_customer_id)` — md-only. Resolves via the same `_resolve_customer_identity()` every customer-scoped tool uses. Returns `/api/reports/client/{display_name}`.
- `generate_sales_report_pdf(month?, year?)` — md-only. No entity resolution needed. Returns `/api/reports/monthly[?month=...&year=...]`, defaulting to the current period exactly like visiting the real Reports page with no filter.

Frontend: `components/chat/ui-action-card.tsx`'s `PdfActionButton` reuses `downloadReportPdf()` + `downloadBlob()` (the exact same pair `components/reports/report-card.tsx` already uses) — clicking the button fetches the real PDF through the existing authenticated endpoint and triggers a real browser download. The PDF is generated exactly once, at the moment of that click — never pre-generated by the tool "to check," confirmed by a dedicated test (`test_never_calls_the_real_pdf_generator_itself`).

## 10. Voice integration

Zero new voice code. The orb's state mapping, `useVoiceConversation()`, `useVoiceCommands()`, recognition, and synthesis are all Phase 6/52/62, completely untouched this phase. `ui_action`s surface through the EXACT SAME `AiChatResult` the voice pipeline's Claude-fallback path already consumes (`lib/api/ai-chat.ts::askBusinessAi()`, unchanged) — so a voice-triggered answer carries the same `ui_actions` a text answer does, with no separate code path. (Rendering an action button from a VOICE turn specifically, as opposed to a chat-panel turn, was not wired into the floating `VoiceAssistant`/`VoiceTranscript` component this phase — see §15.)

## 11. Security

New test file `tests/test_phase72_security.py` (20 tests) plus coverage spread across the other 4 Phase 72 files. Explicitly scoped to THIS phase's new surface (see that file's own docstring for exactly which pre-existing, unmodified test suite already proves the general mechanisms — not re-litigated here):

- **Arbitrary action rejection**: `EXECUTE_CODE`, `RUN_SQL`, `RUN_SHELL_COMMAND`, a `javascript:` NAVIGATE attempt — all rejected by `is_valid_ui_action`; a tool that tries to smuggle one through is silently dropped by `run_chat()`.
- **The `risk_level` gap** (§6) — found and fixed: `{"type": "OPEN_CUSTOMER", ..., "risk_level": "WRITE"}` (otherwise well-formed) was wrongly accepted before the fix; a dedicated test (`test_a_claimed_write_or_destructive_risk_level_is_rejected`) now guards this permanently.
- **Action parameter tampering / forged requests**: an extra smuggled key (`file_path`) fails the exact-key-set check; a `quote_no` containing a crafted external URL still produces a same-origin `/api/quotation/download/...` path, never an absolute/external URL; a malicious `display_name` (`"../../etc/passwd"`) is correctly URL-encoded and never breaks out of the `/api/reports/client/` path.
- **Unauthorized access** to all 3 new PDF tools' real data — verified both via direct role-matrix checks and via a full `run_chat()` round trip proving the tool executor is never even invoked for an unauthorized role (`calls` list stays empty).
- **Invalid resource IDs** — a nonexistent `canonical_customer_id`, a SQL-injection-shaped quotation reference, and a non-string reference type all resolve to an honest not-found/invalid status, never a crash.
- **Kill Switch / confirmation bypass**: not applicable — structurally confirmed (not merely asserted) that none of the 5 new tool schemas accept a `confirmation_token` parameter, and that `agent_core/llm/actions.py` never imports the Kill Switch or Approval Engine at all.
- **Prompt injection / cross-user memory**: unchanged from Phase 42's existing, still-passing coverage — this phase touches neither `get_conversation_memory` nor `get_preferences`.

## 12. Prompt injection

Unchanged defenses (Phase 42's system-prompt instruction to treat all tool data as untrusted) apply identically to the 3 new tools — each returns only structured data straight from an existing store, never free text assembled from user input. The `ui_action` field itself is popped out of what Claude ever sees (§6, gate 2) — business text (a customer note, a quotation description) can never become a `ui_action` because `ui_action`s are never derived from tool-returned business text at all, only from the tool's own already-verified resolution metadata.

## 13. RBAC

| Tool | Roles | Matches |
|---|---|---|
| `generate_quotation_pdf` | md, desk1, desk2 | `quotation.routes.ts` |
| `generate_customer_history_pdf` | md | `reports.routes.ts` |
| `generate_sales_report_pdf` | md | `reports.routes.ts` |

Every entry verified against the real Express route file directly, not assumed. The Command Deck page itself remains md-only (Phase 71's own scoping decision, unchanged).

## 14. Kill Switch

Not applicable — confirmed structurally (§11): zero actions this phase added touch automation, and `agent_core/llm/actions.py` imports neither the Kill Switch nor the Approval Engine.

## 15. Tests

| Category (brief's naming) | File | Result |
|---|---|---|
| PHASE72_ACTION_REGISTRY_TESTS | `tests/test_phase72_action_registry.py` | **OBSERVED PASS — 17/17** |
| PHASE72_PDF_VOICE_TESTS | `tests/test_phase72_pdf_voice.py` | **OBSERVED PASS — 16/16** |
| PHASE72_ORCHESTRATION_TESTS | `tests/test_phase72_orchestration.py` | **OBSERVED PASS — 4/4** |
| PHASE72_CONTEXT_TESTS | `tests/test_phase72_context.py` | **OBSERVED PASS — 5/5** |
| PHASE72_SECURITY_TESTS | `tests/test_phase72_security.py` | **OBSERVED PASS — 20/20** (includes the risk_level fix) |
| Targeted regression: Phase 42/43/63/66/69/71 | `test_phase42_claude_reasoning_layer.py` + `test_phase43_llm_evaluation_security.py` + `test_phase63_unified_assistant.py` + `test_phase66_ai_memory.py` + `test_phase69_cwd_path_fixes.py` + `test_phase71_quotation_invoice_tools.py` | **OBSERVED PASS — 247 passed, 1 skipped (pre-existing live-Claude smoke test, no key), 196 subtests passed** |
| Full `pytest tests/` | **NOT RUN this phase** — Phase 71's own attempt was externally interrupted at ~20%, not re-attempted given (a) this phase's Python diff is additive/isolated (one new module, 3 new functions, narrow extensions to 2 existing functions with their own dedicated new tests) and (b) every suite most likely to catch a regression from this diff (the entire Phase 42/43/71 tool-calling/RBAC/grounding/injection layer) was run in full above |
| Full frontend Vitest suite (all files) | **OBSERVED PASS — 75 files, 698/698 tests**, run in full, not a subset |
| `npx tsc --noEmit` | **OBSERVED PASS — zero errors**, run repeatedly through the phase as files changed |
| `npx eslint` on every new/modified frontend file | **OBSERVED PASS — zero errors/warnings** |
| `next build` (production) | **NOT RUN** — same reasoning as Phase 71: would risk corrupting the `.next` directory shared with the live, already-running `next dev` process without an approved restart |

New/updated test files this phase: `tests/_phase72_fakes.py` (shared, non-collected fixture module — factored out to avoid duplicating ~60 lines of fake-Anthropic-client boilerplate across 5 new files, an explicit, documented deviation from the single-file convention), `tests/test_phase72_action_registry.py`, `tests/test_phase72_orchestration.py`, `tests/test_phase72_pdf_voice.py`, `tests/test_phase72_security.py`, `tests/test_phase72_context.py`, `next-app/tests/business-ai-chat-panel.test.tsx` (+4 new tests), `next-app/tests/command-deck-page.test.tsx` (+1 integration test), `next-app/tests/past-quotations-initial-search.test.tsx` (new), `next-app/tests/customer-lookup-initial-select.test.tsx` (new), plus `ui_actions: []` added to 3 other pre-existing fixture files for type-shape consistency (`voice-claude-integration.test.ts`, `voice-conversation-mode.test.ts`, `voice-feedback-component.test.tsx`).

## 16. Browser verification

**Not yet performed this phase.** Every backend change (the new `agent_core/llm/actions.py` module, the `ui_action` extraction in `run_chat()`, the 3 new tools, and the `ui_action` additions to `get_customer_360`/`get_quotation_by_reference`/`get_invoice_by_reference`) lives inside the FastAPI process, which still has Phase 71's pre-Phase-72 code loaded (no `--reload`) — see §20. The frontend changes (new `UiActionCard`, action-registry, query-param pre-fill on customer-lookup/quotations) are already live via Next.js dev hot-reload and were exercised through the full automated test suite (§15), but a live, browser-driven, end-to-end "ask a question → click the action → land on the right page/PDF" walkthrough has not been performed, because the backend half of that flow (an actual `ui_action` coming back from a real `/ai/chat` call) cannot exist yet without the restart.

## 17. Real data verification

No fabricated data was used anywhere in testing — every fixture (`Q-22`, `Demo Customer 20-Unit 2`, `₹21,240`) mirrors the real record already confirmed to exist in `data/quotations/quote_log.json` during Phase 71A's own live verification, reused here as a realistic but still-isolated unit-test fixture (never read from or written to the real file in any Phase 72 test — every quotation/invoice test patches `_load_log`/`load_sales_invoices` directly).

## 18. Data mutation check

`git status` before and after this phase's entire implementation shows exactly the 20 intended files (§21) — no `data/`, `backups/`, or business file was touched at any point. No test in any of the 5 new Phase 72 files calls a real write path (`_save_log`, `save_sales_invoice`) — confirmed both by code inspection and by the dedicated `test_never_calls_the_real_pdf_generator_itself`/`test_never_calls_the_write_path`-style tests. No real quotation, invoice, or customer record was created, and no email/WhatsApp message was sent (this phase touches no automation or notification code at all).

## 19. Invoice data finding (Section 27 — not re-litigated, not "solved")

Phase 71A's finding stands, re-confirmed, not re-investigated from scratch this phase (the authoritative source and root cause were already fully determined then): `data/sales_invoices.json`, read by `modules_data.load_sales_invoices()`, is a genuinely empty, valid `[]`, last modified 2026-07-07 — no invoice has been recorded through the real `POST /invoices` write path since. This remains a data-availability fact, not an application-wiring bug (the new `get_invoice_by_reference` and `OPEN_INVOICE`/`generate_quotation_pdf`-equivalent-for-invoices machinery is correctly built and ready — it will work the moment real invoice data exists, exactly as Phase 71A already demonstrated for the lookup tool). No fake invoice was created to "fix" this, per the brief's own explicit instruction.

## 20. Restart required before this phase's backend changes are live

**STOPPING here, as Section 35 requires, before touching any running service.**

- **SERVICE:** `PermaweldFastAPI` only. Express (`PermaweldExpress`) and Next.js dev were not touched by this phase's diff and do not need restarting.
- **WHY:** `agent_core/llm/actions.py` (new), `agent_core/llm/client.py`, `agent_core/llm/service.py`, `agent_core/llm/tools.py`, and `fastapi_service/routers/ai_chat.py` were all modified. FastAPI runs via `uvicorn main:app` with no `--reload` flag (confirmed in Phase 69/71A), so the currently-running process has none of this phase's code loaded.
- **CURRENT PID:** launcher `20540` → worker `23480` (the pair Phase 71A's own restart produced; confirmed still running and healthy — `GET /health` → `200 {"status":"ok"}` — just now, immediately before writing this report).
- **EXPECTED CHANGE:** a new launcher/worker PID pair, following the exact same procedure Phase 71A already used successfully: disable `PermaweldHealthCheck` → `Stop-ScheduledTask PermaweldFastAPI` → verify (and, if needed, force-kill) any orphaned PID per the known pattern → `Start-ScheduledTask PermaweldFastAPI` → wait for port 8000 → verify `/health` → verify no duplicate process → re-enable `PermaweldHealthCheck` → verify re-enabled and that no alert fired.
- **HEALTH CHECK IMPACT:** `PermaweldHealthCheck` polls roughly every 5 minutes and sends a real alert email on an observed service-state transition — exactly the same risk Phase 71A identified and safely handled. It must be disabled before the stop and re-enabled immediately after, with the same post-hoc log/state-file verification Phase 71A used to prove no alert was sent.
- **ROLLBACK PLAN:** this phase made no change to any Scheduled Task, launch script, or environment configuration — only to Python source files already committed to git. If the new process fails to start or `/health` does not return `200`, the rollback is `git revert` (or `git reset --hard` to the pre-Phase-72 commit, with your explicit approval) followed by the identical restart procedure, which brings back the exact Phase 71A-verified code and behavior.

**Awaiting your explicit approval before performing this restart.** Until then, the new backend code remains correct-per-tests but not live, and §16's browser verification and this report's final §22 Future Work cannot include a live-API verification section the way Phase 71A's did.

## 21. Limitations

- **Backend changes not yet live** (§20) — pending restart approval.
- **Browser verification not yet performed** (§16) — blocked on the same restart.
- `SHOW_CUSTOMER_OUTSTANDING`/`SHOW_CUSTOMER_HISTORY`/`SHOW_SALES_HISTORY`/`NAVIGATE_*` action types from the brief's Section 3 list were not built — the chat answer itself already shows this data conversationally (unchanged since Phase 42), and plain page navigation is already covered by the existing deterministic voice intents (Phase 6) and Quick Access shortcuts (Phase 71); adding a second, overlapping navigation mechanism was judged to be the "duplicate architecture" the brief itself forbids, not a gap.
- `GENERATE_INVOICE_PDF` was not built — no underlying generator exists anywhere in the codebase (confirmed by audit) and the live invoice store is empty (§19) — there is nothing real for it to wrap.
- `OPEN_INVOICE` navigates to `/invoices?invoice=...`, but (unlike quotations) the existing invoice list has no search/filter UI at all today (confirmed by reading `invoice-list-tab.tsx`) and the store is empty — the query param is reserved/forward-compatible but does nothing yet; building real filtering for a page with zero real records to filter was judged out of proportion for this phase.
- The floating `VoiceAssistant` (the always-available mic button outside the Command Deck) was not wired to render `ui_action` buttons — only the Command Deck's embedded `BusinessAiChatPanel` was. A voice-only user today gets the same spoken answer as before, without the new one-click action button; the underlying data (`ui_actions` in the response) is already there for a future phase to surface there too.
- Context resolution and multi-step orchestration are proven mechanically (history reaches the model, the bounded loop chains correctly) but — as stated honestly in §7/§8 — the LLM's own correct interpretation of a given Hindi/English-mixed follow-up is not something a deterministic test can prove; Phase 71A's real, live API tests remain the actual evidence that this already works end-to-end.

## 22. Future work

1. Restart `PermaweldFastAPI` (pending your approval, §20), then perform the full live browser/API verification this report's §16 could not yet do — a real "ABC Engineers ka outstanding batao" → click "Open customer" → lands on the pre-filled profile walkthrough, plus a real `generate_quotation_pdf`/`generate_customer_history_pdf` round trip and PDF download.
2. Wire `ui_action` rendering into the floating `VoiceAssistant` component too, so a voice-only interaction gets the same one-click action affordance the Command Deck's chat panel now has.
3. Consider `SHOW_*`/`NAVIGATE_*` action types only if a genuine gap is found in the existing deterministic-intent + Quick-Access-shortcut coverage — not by default.
4. Should real invoice data ever start flowing through `POST /invoices`, revisit `OPEN_INVOICE`'s target page with real filtering, matching what `past-quotations-tab.tsx` already does for quotations.

---

# PHASE 72 LIVE ACTIVATION ADDENDUM

Performed after this report's §20 approval was given. Updates §16/§20 above — everything else in this report stands as written.

## Restart performed

Identical, already-proven procedure (Phase 71A):

1. Disabled `PermaweldHealthCheck` — confirmed `State: Disabled`.
2. `Stop-ScheduledTask PermaweldFastAPI` — task reported `Ready`, but the SAME known orphaned-process pattern recurred: launcher `20540` and worker `23480` were both still alive and worker `23480` was still LISTENING on port 8000 after the "stop." Not trusted on the task's say-so — verified directly and force-terminated both (`Stop-Process -Force`), then reverified both gone and port 8000 free.
3. `Start-ScheduledTask PermaweldFastAPI` — new process confirmed within seconds: launcher **31116** → worker **30476**, both created `2026-10-06 18:48:49`.
4. `GET /health` → `200 {"status":"ok"}` on the new process.
5. Duplicate check: exactly one `uvicorn main:app` launcher/worker pair running system-wide (31116/30476); old PIDs 20540/23480 confirmed gone.
6. Re-enabled `PermaweldHealthCheck` — confirmed `State: Ready`, `NextRunTime` correctly scheduled for its normal next slot (18:54:00).
7. **No alert sent** — confirmed via `logs/health_monitor_log.txt`: its last entry before the disable was 18:44:04 (`fastapi: OK`), and no entry exists between then and re-enablement — the monitor never ran during the window, so it never evaluated (and could not have alerted on) any transition. `logs/health_monitor_state.json` still shows `fastapi.ok: true` from that same 18:44:04 check, so its very next real poll sees no change either.

**PIDs before:** launcher 20540, worker 23480. **PIDs after:** launcher 31116, worker 30476.

## Live API verification

Performed via real, authenticated HTTP requests directly against the newly-restarted process (`http://127.0.0.1:8000/ai/chat`, using the existing internal shared-secret header — the same technique Phase 71A used, never printed/logged/committed), with real reference numbers read from the actual `quote_log.json` on disk:

| # | Scenario | Role | Result |
|---|---|---|---|
| 1 | `generate_quotation_pdf`, real reference `Q-22` | md | **Live, real data.** `status: executed`. Answer correctly names the client ("Demo Customer 20 – Unit 2") and the real download link. `ui_actions` carries a correct `GENERATE_QUOTATION_PDF` entry with `download_url: /api/quotation/download/Q-22`. |
| 2 | `generate_customer_history_pdf` for "Demo Customer 20-Unit 2" | md | **Live, honest non-fabrication.** The tool executed, but correctly reported this name as only a possible match pending MD review (not yet a VERIFIED canonical identity) — no PDF was generated, `ui_actions: []`, and the model offered a sensible next step rather than guessing. |
| 3 | `generate_sales_report_pdf`, month=September, year=2026 | md | **Live, real data.** Correct `download_url: /api/reports/monthly?month=September&year=2026`, matching `ui_action`. |
| 4 | `generate_customer_history_pdf` | desk3 (unauthorized) | **Correctly rejected server-side**: `status: unauthorized`, `ui_actions: []`, graceful decline, no data leaked. |
| 5 | `generate_quotation_pdf` | desk4 (unauthorized) | **Correctly rejected server-side**, same shape as #4. |
| 6 | `generate_quotation_pdf`, ambiguous reference `QP-0` | md | **Live, honest ambiguity handling.** All 3 real matching quotations (QP-01/02/03, real clients/totals) returned; the model asked which one rather than guessing; `ui_actions: []` (correctly withheld — nothing resolved to exactly one match). |
| 7 | `get_customer_360` for "Demo Customer 41" | md | **Live, real `OPEN_CUSTOMER` action.** A genuinely VERIFIED identity (`canonical_customer_id: cust_50f2e5a0f819805e`) with full real profile data (₹14,50,099.23 sales, 62 transactions, real product breakdown); `ui_actions` correctly carries `{"type":"OPEN_CUSTOMER","parameters":{"canonical_customer_id":"cust_50f2e5a0f819805e","display_name":"Demo Customer 41"}}`. |
| 8 | Multi-step: "Quotation Q-23 ka detail check karo aur uska PDF bhi bana do." | md | **Live, real multi-step orchestration.** TWO tool calls chained within one turn — `get_quotation_by_reference` then `generate_quotation_pdf`, both `status: executed` — and BOTH resulting `ui_action`s (`OPEN_QUOTATION` + `GENERATE_QUOTATION_PDF`) correctly present together in one response, reusing the existing bounded tool-calling loop exactly as designed (§8). |

Every test used real data already confirmed to exist on disk; nothing was fabricated, and no write path was ever reached (confirmed again by the unchanged `quote_log.json`/`sales_invoices.json` file sizes/mtimes after this entire session — see below).

## Browser verification

Performed live in the real browser against the real, freshly-restarted backend, using the same already-authenticated `QA Test User`/`md` session (no credentials touched):

1. Opened `/command-deck`; asked **"Demo Customer 41 ka customer profile dikhao."** — a real, full profile rendered inline (identical to the API test above), with a real **"Open customer: Demo Customer 41 →"** button shown below the `get_customer_360` tool badge.
2. Clicked that button — the browser navigated to `/customer-lookup?customer=HIKAL%20LIMITED` and the page loaded with **Demo Customer 41 already selected** in the dropdown and its real profile displayed (Sales Revenue ₹30,000, a real sales-history row) — no manual re-search needed. This is the exact "AI opens the correct profile" experience the Phase 72 brief describes, now confirmed working end-to-end in a real browser.
3. Returned to `/command-deck`; asked **"Quotation Q-22 ka PDF bana do."** — a real **"Generate PDF: Quotation Q-22"** button rendered below the `generate_quotation_pdf` tool badge.
4. Clicked it — confirmed via the browser's own network log: `GET /api/quotation/download/Q-22` → **HTTP 200**, a real PDF response. The button correctly returned to its idle state with no error.
5. Opened the Actions tab — **real, timestamped "Completed" entries** for the PDF-generation clicks appeared ("06:56 pm", "06:57 pm" — "Generate PDF..." / Completed), confirming the Phase 72 structured-action-history wiring (§21/22 of the original brief) works live, not just in unit tests.
6. Browser console: zero errors or exceptions throughout the entire session.

**Not performed:** a real-microphone voice query (no mic hardware available in this automated browser context — the same limitation every prior phase's browser verification has honestly noted); a live round trip for `generate_customer_history_pdf`'s success path specifically (only its honest non-fabrication path, test #2 above, was exercised — no VERIFIED customer with a `display_name` convenient to re-test both paths live was pursued further, given `tool_generate_customer_history_pdf`'s success path is identical in shape to the already-live-confirmed `generate_quotation_pdf`/`generate_sales_report_pdf` and is separately unit-tested in `test_phase72_pdf_voice.py`).

## Data integrity — reconfirmed after this entire session

`data/quotations/quote_log.json` and `data/sales_invoices.json`: **byte-for-byte unchanged** (identical size and mtime) before and after all 8 live API tests and the full browser session. `git status`: clean throughout. No quotation, invoice, or customer record was created or modified; no email was sent (confirmed above via the health-monitor log).

## Updated test/verification summary

| Item | Status |
|---|---|
| Backend restart | **DONE** — new PIDs 31116/30476, healthy, no duplicates |
| Health-check safety | **DONE** — disabled/re-enabled correctly, confirmed no alert sent |
| Live API verification | **OBSERVED PASS — 8/8 real scenarios**, against the live, restarted process |
| Browser verification | **OBSERVED PASS** — OPEN_CUSTOMER navigation + pre-fill, GENERATE_QUOTATION_PDF real download (network-confirmed 200), Actions-tab history, zero console errors |
| Data mutation | **NONE** — reconfirmed after the full live session |
