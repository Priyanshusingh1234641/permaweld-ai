# Smart Features Phase 6 — Voice Command & Personalized Voice Assistant

**Implementation Report**

## 1. What was built

A fully client-side (`next-app/` only) Voice Command System and Personalized Voice Assistant:

- **Voice Command UI** — a floating "Ask Permaweld" mic button (`components/voice/voice-command-button.tsx`) opening a dialog panel (`components/voice/voice-assistant.tsx`) with a live status/transcript view (`voice-transcript.tsx`), a session command history (`voice-history.tsx`), and settings toggles.
- **Deterministic (non-LLM) intent matcher** (`lib/voice/command-matcher.ts` + `command-intents.ts`) — 24 intents covering navigation, read-only business queries, and structurally blocked business-execution commands.
- **Role-based voice permissions** (`lib/voice/voice-permissions.ts`) reusing `lib/domain/roles.ts`'s existing role arrays exactly — the same arrays `RequireRole` uses and `tests/role-permissions.test.ts` already verifies against the real backend `requireRole()` calls.
- **Read-only voice business queries** (`lib/voice/query-responses.ts`) for Outstanding, Stock, Daily Business Summary, and Quotation Intelligence — every number is read off an already-fetched, already-authoritative API response; nothing is recalculated.
- **Personalized voice welcome** (`hooks/use-voice-welcome.ts`, `components/voice/voice-welcome.tsx`) — greets the real authenticated user's own name, once per session, with a user-controlled auto-greeting toggle.
- **Voice output** via the native `speechSynthesis` API, preferring an `en-IN` voice when the OS/browser provides one, with an honest "text-to-speech not available" fallback.

## 2. Systems reused (nothing duplicated)

| Concern | Reused from |
|---|---|
| Roles | `lib/domain/roles.ts` (`SALES_ROLES`, `ACCOUNTS_ROLES`, `STOCK_ROLES`, `QUOTATION_ROLES`, `TALLY_ROLES`, `INTELLIGENCE_ROLES`, `ADMIN_ROLES`) |
| Route gating pattern | `components/shared/auth-guard.tsx`'s `RequireRole` (UX gate; backend `requireRole()` remains the real boundary — unchanged) |
| Outstanding data | `lib/api/outstanding-intelligence.ts::getOutstandingIntelligence` — same function, same `["outstanding-intelligence"]` query key as `hooks/use-outstanding-intelligence.ts` |
| Stock data | `lib/api/stock-intelligence.ts::getStockIntelligence` — same function, same `["stock-intelligence"]` query key as `hooks/use-stock-intelligence.ts` |
| Daily summary | `lib/api/daily-intelligence.ts::getDailySummary` — same function, same `["daily-summary"]` query key as `hooks/use-daily-intelligence.ts`; the spoken text reuses the backend's own pre-composed `briefing.sections` lines (Phase 1), not a new sentence |
| Quotation intelligence | `lib/api/quotation.ts::getQuotationIntelligenceSummary` — same function, same `["quotation-intelligence-summary"]` query key as `hooks/use-quotation.ts` |
| Global overlay UI precedent | `components/layout/command-bar.tsx` / `stores/ui-store.ts` pattern (own `stores/voice-store.ts` mirrors it) |
| User identity for the greeting | `stores/auth-store.ts`'s `user.name` — the same field `TopBar` already renders |

No backend file was created or modified. No new API endpoint was added. Every voice data source is a `GET` through an existing, already-shipped Phase 1/3/4/5 endpoint.

## 3. Data authority rules enforced

- **Outstanding**: only `outstanding_agent_result.data.total_outstanding` (the OutstandingAgent pipeline) is spoken, and only when `data_quality === "real"`. The Forecasting SQLite figure and any "₹2.45 crore"-style alternate figure are never read by this code at all — see `lib/voice/query-responses.ts::buildOutstandingResponse`.
- **Stock**: reports `health_summary` counts from Smart Stock Intelligence (live). It never merges this with the SQLite-derived stock *value* used elsewhere; the voice layer does not read that field at all.
- **Daily Business Summary**: joins the backend's own already-composed briefing lines; computes nothing new.
- **Quotation Intelligence**: reports `total_quotations` and `possible_duplicates.count` verbatim; invents no discount logic, no draft-quotation count (the backend's `draft_quotations` is itself `DATA_NOT_AVAILABLE` and is correctly never spoken), and no trend.

Verified structurally (see §6) and by `tests/voice-query-responses.test.ts`.

## 4. Role permission rules

`checkVoicePermission(intent, role)` returns `allowed: intent.roles.length === 0 || intent.roles.includes(role)`, evaluated against the exact same role arrays `RequireRole` uses for the destination page — byte-for-byte the same check, so a voice "allowed" can never diverge from what clicking the equivalent sidebar link would allow. See `VOICE_PERMISSION_MATRIX.md` for the full per-intent table. The backend's own `requireRole()` remains the actual authorization boundary; this is a UX-layer mirror only, unchanged from how `RequireRole` already worked before Phase 6.

## 5. Browser limitations (honest disclosure)

- **Speech recognition** (`SpeechRecognition`/`webkitSpeechRecognition`): reliable in Chrome/Edge, unsupported in Firefox, inconsistent in Safari. HTTPS required in production (the dev server's `localhost` origin is exempt). The `isSupported` flag and `"unsupported"` UI state are real, not decorative — confirmed by code inspection of `hooks/use-voice-recognition.ts`.
- **Speech synthesis** (`speechSynthesis`): broadly supported; the installed voice list (and whether an `en-IN` voice exists) is OS/browser-dependent and populated asynchronously via the `voiceschanged` event — handled in `hooks/use-speech-synthesis.ts`.

## 6. Microphone / browser / live-session testing status

**NOT LIVE VERIFIED.** This environment's Claude-in-Chrome browser extension was not connected when live verification was attempted (`tabs_context_mcp` returned "Browser extension is not connected"), so no real microphone input, no real `speechSynthesis` audio output, and no authenticated in-browser click-through of the Voice Assistant panel could be performed in this session. This is disclosed honestly per the explicit instruction not to claim microphone/browser verification that did not happen.

What **was** verified live in this session, with fresh servers already running (Next.js :3000, Express :4000, FastAPI :8000):

- `GET /login` (Next.js) → `200`.
- `GET /api/sales` (Express, no token) → `401`.
- `GET /outstanding-intelligence/current` (FastAPI, no token) → `401`.
- `GET /stock-intelligence/current` (FastAPI, no token) → `401`.

These confirm the real authentication boundary Phase 6 relies on is intact and unmodified. A fully authenticated end-to-end request (confirming the exact live authoritative outstanding figure, e.g. that it is *not* ₹17,534,732.53 hardcoded but whatever the pipeline currently returns) was not performed, because doing so would have required either guessing real account credentials against the login endpoint's 5-requests/15-minutes rate limiter, or reading credentials from a password store — both outside what this session should do. Instead, data authority was verified structurally (§3, §7): the voice query functions call the identical, already-shipped API client functions and TanStack Query cache keys the existing authoritative pages already use, so by construction the voice path cannot diverge from what those pages already correctly show.

## 7. Structural (code-level) proof of data authority

Confirmed by direct inspection that `hooks/use-voice-commands.ts` imports and calls:

```
getOutstandingIntelligence  (same fn as hooks/use-outstanding-intelligence.ts)
getStockIntelligence        (same fn as hooks/use-stock-intelligence.ts)
getDailySummary              (same fn as hooks/use-daily-intelligence.ts)
getQuotationIntelligenceSummary (same fn as hooks/use-quotation.ts)
```

with `queryClient.fetchQuery({ queryKey: [...] })` using the **identical** query key strings each corresponding page's own hook already uses (`"outstanding-intelligence"`, `"stock-intelligence"`, `"daily-summary"`, `"quotation-intelligence-summary"`) — verified via `grep` across `hooks/`. This means navigating to the target page after a voice query reuses the same warm cache rather than issuing a second, potentially-diverging fetch.

## 8. Safety boundaries

No voice intent can trigger a payment, Tally write, invoice modification, outstanding/balance modification, purchase execution, or external WhatsApp/email send. Eight intents (`blocked_payment`, `blocked_invoice`, `blocked_tally_write`, `blocked_balance`, `blocked_purchase`, `blocked_whatsapp`, `blocked_email`) are recognized on purpose so the user gets an honest, specific refusal instead of a generic "I didn't understand" — none of them carry a `route`, and `hooks/use-voice-commands.ts::handleTranscript` returns immediately on `intent.kind === "blocked"`, before any navigation or data mutation could occur. See `VOICE_PERMISSION_MATRIX.md` for the full command matrix (Part 10 format) and `SMART_PHASE6_TEST_REPORT.md` §Safety Tests.

## 9. Tests passed

- 6 new Phase 6 test files, 73 new tests (intent matching, permissions, data-authority response building, welcome behavior, safety refusals) — all passing.
- Full existing regression suite: **33 files / 276 tests, all passing** (no regressions in any prior-phase test).
- `npx tsc --noEmit` — clean.
- `npx eslint .` — clean.
- `npm run build` — succeeds; all 45 routes generate (44 static + 1 dynamic, unchanged from before Phase 6 aside from no new routes being added by this phase).

See `SMART_PHASE6_TEST_REPORT.md` for the full breakdown.

## 10. Known limitations / documented design decisions

1. **Microphone/speech-synthesis audio was not live-tested** (§6) — browser automation was unavailable in this session.
2. **Hybrid query+navigate design**: Stock, Outstanding, Daily Business Summary, and Quotation Intelligence are each both a spoken data answer *and* a navigation to the relevant page — see `VOICE_COMMAND_IMPLEMENTATION.md` §Design Decisions for the reasoning (this reconciles overlapping example phrases across Part 2 and Part 5 of the original spec).
3. **"Open Admin" resolves decisively to Admin Users**, not a forced disambiguation prompt — per the spec's own explicit example ("Navigate only if the authenticated user has permission"), taken as more authoritative than a generic "don't guess" ambiguity demo.
4. **Error-state wording is split, not combined**: the spec's example combined "Voice recognition is not available or microphone permission was denied" into one string; this implementation reports the two as distinct, more actionable UI states (`unsupported` vs `mic-permission-denied`) — see `VOICE_COMMAND_IMPLEMENTATION.md` §Design Decisions.

## 11. File safety confirmation

`web/` (the legacy Vite/React app) was not opened, read, or modified by any tool call in this implementation session. Every file created or edited lives under `next-app/`. No backend file (`server/`, `fastapi_service/`, `agent_core/`) was created or modified — Phase 6 required no backend change, since every data need was already served by an existing Phase 1/3/4/5 endpoint.
