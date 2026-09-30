# Voice Intelligence — Phase 8 Report

Extends Phase 6/7's deterministic voice pipeline (`lib/voice/command-matcher.ts`, unmodified this phase — same longest-match-wins algorithm, no LLM anywhere).

## New intent

| Intent id | Label | Route | Roles | Triggers |
|---|---|---|---|---|
| `sales_summary` | Sales Attention Summary | `/command-center` | `["md"]` | "how are sales", "how is sales", "sales summary", "how are sales doing" |

`sales_summary` is md-only because its data source (`["daily-summary"]`) is md-only server-side — mirroring, not inventing, the real backend gate (same reasoning already documented for the pre-existing `daily_summary` intent).

## New trigger phrases on existing intents (Part 7's example phrases)

| Phrase | Resolves to (existing intent) |
|---|---|
| "how is business today", "how is business" | `daily_summary` |
| "show low stock items", "low stock items" | `stock` |
| "show critical alerts", "what needs my attention", "what needs attention" | `critical_issues` |
| "what is today's outstanding" | `outstanding` (already existed, unchanged) |
| "any duplicate quotations" | `quotation_intelligence` (already existed, unchanged) |

Every one of Part 7's example phrases now resolves to a real, existing intent — none required inventing a new destination.

## Collision safety (no ambiguity introduced)

- `"how are sales"` contains the bare `"sales"` navigation trigger (5 chars) as a substring, but `sales_summary`'s own triggers are all longer (13–20 chars) — longest-match-wins resolves it decisively to `sales_summary`, never a false ambiguity with the Sales nav page. Verified by test (`"'how are sales' resolves decisively to sales_summary...via longest-match-wins"`).
- `"show low stock items"` does not collide with the shorter `"show stock"` trigger (the word "low" breaks the contiguous substring match) — both, in any case, belong to the same `stock` intent.
- `"show critical alerts"`/`"what needs my attention"` do not collide with any other intent's triggers — confirmed by the existing "every intent id in VOICE_INTENTS is unique" + full regression suite.

## Data authority (Part 7's explicit instructions — all satisfied)

- **Never fetches the Forecasting SQLite outstanding figure**: `sales_summary`'s handler (`fetchAndBuildQueryResponse`'s `"sales_summary"` case) calls only `getDailySummary()` — the same function/query-key `daily_summary` and the Command Center already use. `buildSalesResponse()` reads only `sales.most_recent_day` and `sales.findings[0]` — real, already-computed fields (see `SALES_ALERT_RULES.md`).
- **No new financial calculation**: `buildSalesResponse()` performs no arithmetic beyond `toSpokenInr()` (Phase 6's existing crore/lakh formatter, unmodified).
- **Never bypasses role permissions**: `sales_summary` is gated `roles: ["md"]` through the same unmodified `checkVoicePermission()`. "Show critical issues" (`critical_issues`, Phase 7) now additionally fetches sales — gated `role === "md"` inside `fetchCriticalIssuesResponse()`, identical to how it already gated automation/data_quality.
- **Never executes actions**: both new/extended intents are `kind: "query"` — navigate + speak only, exactly like every other query intent.

## Blocked intents remain structurally blocked

No blocked intent (`blocked_payment`, `blocked_invoice`, `blocked_tally_write`, `blocked_balance`, `blocked_purchase`, `blocked_whatsapp`, `blocked_email`) was touched this phase. Their triggers, `roles: []`, and `blockedReason` fields are byte-for-byte unchanged from Phase 6. Verified by the full existing `tests/voice-safety.test.ts` suite still passing unmodified.

## Voice Response Personalization (Part 8) — confirmed preserved, not touched

`hooks/use-voice-welcome.ts`, `components/voice/voice-welcome.tsx`, and `lib/voice/speech-utils.ts::pickVoicePreference()` were not modified this phase. Re-verified this session:

- The greeting still uses only `useAuthStore((s) => s.user)?.name` — the real authenticated session's own name field, never a hardcoded person.
- No name is hardcoded anywhere in the diff introduced by Phase 8 (confirmed by `git diff` review of every changed file).
- The once-per-session `sessionStorage` gating, the user-controlled auto-greeting toggle (default off), and the honest "Text-to-speech is not available in this browser" fallback are all unchanged.
- `tests/voice-welcome.test.ts` and `tests/voice-welcome-component.test.tsx` (11 + 6 tests) continue to pass unmodified as part of this phase's full regression run.

## Tests added

- `tests/voice-command-matcher.test.ts`: +3 tests (new phrase resolution, longest-match-wins collision proof, bare "sales" unaffected).
- `tests/voice-permissions.test.ts`: +1 test (`sales_summary` md-only).
- `tests/voice-query-responses.test.ts`: +5 tests (`buildSalesResponse` — real revenue, is_today label, real finding appended, real freshness warning appended, honest "not available" fallback).

## Not live-tested

Real microphone input, real `speechSynthesis` audio output, and any in-browser click-through of the new voice phrases were not performed — no browser automation tool was available/connected in this session, consistent with Phase 6/7's own documented limitation. All verification above is via the deterministic unit-test suite against real (mocked) data, not a live spoken utterance.
