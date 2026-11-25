# Permaweld AI — JARVIS Voice Assistant Functional Audit and Implementation Roadmap

**Scope:** Audit and planning only. No code was changed as part of this document (two tiny curl-only test artifact files were written to the session scratchpad, not the repo, and deleted from the HTTP layer's perspective — nothing in `next-app`, `server`, `fastapi_service`, or `agent_core` was modified). No production services were restarted. No business transactions were executed. Tally connectivity was checked via its existing read-only `GET /status` endpoint only.

**Method:** Two independent code-reading audits (frontend voice stack, backend AI orchestration) plus direct live calls against the real `POST /api/ai/chat` endpoint (the same endpoint both the Voice Assistant and the text "Ask Business AI" panel call) with a legitimately minted QA JWT (`signAccessToken()`, per this project's own established non-destructive verification practice — no password touched). All findings below are backed by `file:line` citations or an actual request/response transcript, not assumption.

---

## Executive summary

The voice *mechanism* (microphone capture, wake word, local intent matching, speech output, the orb UI) is a genuinely working, fairly sophisticated piece of engineering — not a mockup. The *brain* behind it (Claude via the shared `/api/ai/chat` endpoint) is excellent: it answers real business questions with real tool calls, handles Hindi and Hinglish fluently despite no explicit instruction to, resolves pronoun references across turns, and can emit real navigation actions.

The gap is almost entirely at the **boundary** between those two halves, not within either one:

1. **Speech recognition is hardcoded to `en-IN`.** The backend brain understands Hindi/Hinglish beautifully, but the microphone can only ever transcribe English phonemes — a Hindi utterance will be captured as English-sounding gibberish before it ever reaches Claude. This is the single highest-leverage fix.
2. **"Male Indian English" TTS is a best-effort heuristic**, not a guaranteed voice, because the Web Speech API has no structured gender field. A real fix needs a generative TTS provider (explicitly deferred by the user — not started here).
3. **Voice/chat navigation only reaches 13 of the app's 52 real pages.** The other 39 — including Approvals, Data Entry, Admin, Reports, P&L, GST, Salary, Cash Flow, Working Capital — have no `UI_ACTION` mapping at all.
4. **Write-capable AI actions use a separate, parallel confirmation mechanism** (`send_confirmation.py`, built originally for the Email Copilot) rather than the real Approval Center / Safe Action Framework the rest of the app uses for consequential actions.
5. **No streaming anywhere** — every chat/voice turn is a single request that returns only once fully done. One live test took **28.6 seconds**. That is a real obstacle to "natural two-way conversation."
6. **Tally is live right now** (verified, not assumed) but **company-name resolution is silently failing** despite a documented prior fix for exactly that failure mode.

None of this requires rewriting anything. Every fix below is additive or narrowly scoped to one file/concern.

---

## TASK 1 — Voice Assistant Audit

### 1.1 Speech-to-text (STT)
- **File:** `next-app/hooks/use-voice-recognition.ts`
- Uses the browser's native `SpeechRecognition`/`webkitSpeechRecognition` (`:81,85`). No server-side STT fallback exists; if neither API is present, `isSupported=false`.
- `recognition.lang = "en-IN"` is **hardcoded** (`:108`). No config parameter, no runtime override, no language picker anywhere in the hook or its callers.
- `interimResults=true` (`:116`), `maxAlternatives=1` (`:117`). `continuous` is never set (defaults `false`) — the "continuous conversation" feel is simulated by `use-voice-conversation.ts` restarting `start()` after every utterance (`:181-183`).
- **Hindi/Hinglish input: not supported at the recognition layer.** There is no `hi-IN` language mode and no way to switch one on. A handful of Hinglish *trigger phrases* exist in the local intent matcher (`command-intents.ts:194,210-211,254`), but they are matched against the same English-only recognizer output — so a genuinely Hindi-spoken phrase won't reliably produce a matching transcript in the first place.

**Test performed:** read the hook in full; confirmed no language branching exists anywhere in the call chain from `VoiceCommandButton` → `useVoiceConversation` → `useVoiceRecognition`.
**Result:** CONFIRMED — English-only capture, by hardcoded design, not a bug.

### 1.2 Wake word
- **File:** `next-app/hooks/use-wake-word.ts`
- Phrases: `"hey permaweld"`, `"wake up permaweld"` (`:41`) — substring match on the normalized transcript (`:96-97`). Older phrases `"hey jarvis"/"ok jarvis"` were deliberately retired.
- Reuses the *same* `useVoiceRecognition` hook as a second instance, restarted every 500ms while active (`:42,141-151`) — not a native continuous mode, but a polling-restart pattern.
- Real safeguards, not decorative: default **off** (`use-voice-preferences.ts:25,77`), a shared `recognitionOwnerId` lock in `voice-store.ts` prevents two concurrent live mic sessions (`:33-59`), sticky `deniedThisSession` stops retrying after a permission denial (`:68,122-125`).

**Test performed:** code read; the locking mechanism was cross-checked against `voice-assistant.tsx`'s own comment describing a real, previously-reproduced race condition this locking fixed.
**Result:** CONFIRMED genuinely working, with real reliability engineering behind it — not UI-only.

### 1.3 Text-to-speech (TTS)
- **Files:** `next-app/hooks/use-speech-synthesis.ts`, `next-app/lib/voice/speech-utils.ts`
- Browser-only: `window.speechSynthesis`/`SpeechSynthesisUtterance` (`use-speech-synthesis.ts:21,49`). No server-side TTS exists anywhere in the codebase today.
- "Male Indian English" selection (`speech-utils.ts:40-98`) is a **documented heuristic**: name-substring matching against `["ravi","hemant","prabhat","madhur","male"]`, because — the code's own comment says — the Web Speech API "has no standard, structured gender field." For Hindi text (detected via >50% Devanagari character ratio, `:65-70`), it separately tries to pick a male-named `hi-*` voice.
- User-configurable: **only volume** (persisted). Rate is a fixed constant (`DEFAULT_VOICE_RATE = 0.95`); pitch is never set; the voice itself is algorithmically chosen, not user-selectable.

**Test performed:** code read; this matches the user's own prior framing of the problem exactly (natural male Indian English voice output requires a real provider).
**Result:** CONFIRMED — works, but is a best-effort guess on every browser/OS, never a guarantee. **A generative TTS provider (ElevenLabs or similar) is the only way to make this reliable — explicitly deferred, not started.**

### 1.4 Orchestration (recognition → intent → backend → speech)
- **Files:** `next-app/hooks/use-voice-commands.ts`, `use-voice-conversation.ts`
- Flow: final transcript → local intent match (`matchIntent()`) → if `unknown`, calls the **same** `askBusinessAi()` the text chat panel uses → response spoken via `synthesis.speak()`.
- **Multi-turn history is real**, client-side: `voiceStore.history` (session-only, max 20 entries) is converted to the last 5 `{role,content}` turns (`use-voice-commands.ts:179-190`) and sent with every request, alongside an optional `conversationId` and the current screen name.
- Barge-in (interrupting the assistant while it's speaking) is implemented via interim-result cancellation, not just a UI affordance.

**Test performed:** live API test reproducing exactly this history-replay pattern (see TASK 2.4 below).
**Result:** CONFIRMED working end-to-end.

### 1.5 Intent matching
- **Files:** `next-app/lib/voice/command-matcher.ts`, `command-intents.ts`
- **Purely local, deterministic** regex/keyword matching — zero AI/LLM involvement at this layer. Word-boundary regex, longest-match-wins. Only a transcript that matches nothing locally (`status:"unknown"`) is sent to Claude.
- Covers: pure navigation (dashboard, sales, quotations, tally pages, reports, forecasting, analytics, command deck, admin, etc.), hybrid query+navigate (stock, outstanding, daily summary, sales summary, quotation intelligence, follow-up priority, alert history), and a deliberately **blocked** category (payment, invoice modification, Tally writes, balance modification, WhatsApp/email) that is recognized specifically to return an honest refusal rather than attempt the action.

**Result:** CONFIRMED working, well-designed defense-in-depth layer.

### 1.6 UI components
All of `components/voice/*.tsx` (voice-assistant, voice-welcome, ai-orb, voice-command-button, voice-transcript, voice-feedback, voice-history, voice-help, voice-conversation-panel) are **genuinely functional**, driven by real state — no decorative/placeholder components were found.

### 1.7 State & preferences
- `voice-store.ts`: assistant open/closed, session-only history (max 20), mic ownership lock.
- `use-voice-preferences.ts` (localStorage): auto-greeting (off), voice responses (on), wake word (off), volume. **No language preference exists anywhere** — language is inferred per-utterance from text content, on the TTS output side only, never saved as a setting.

### 1.8 Streaming
**None found anywhere.** `askBusinessAi()` is a single `apiPost` call; the backend returns one complete JSON object only once its entire tool-calling loop has finished. No SSE, no chunked response, no partial read. One live test below took **28.6 seconds** end-to-end for a single turn.

### 1.9 Voice path vs. text path
They are **the same backend call**, differentiated only by a `channel: "text"|"voice"` field the backend uses for a brevity instruction and telemetry — not a different Claude client, different tools, or different data. Confirmed in both `business-ai-chat-panel.tsx` and `use-voice-commands.ts`, both calling `askBusinessAi()` → `POST /api/ai/chat`.

---

## TASK 2 — JARVIS Capabilities Audit

### 2.1 Can it understand business questions? — YES, live-tested
**Test:** `POST /api/ai/chat` — `"What is my total outstanding amount?"`
**Result:** Real tool call (`get_outstanding_intelligence`, 493ms), a correctly-sourced top-7 table, and an honest refusal to fabricate a single "total" figure the tool doesn't actually return — explicitly explained why. This is the same grounded-honesty pattern that runs through the rest of this codebase.

### 2.2 Can it fetch real business data? — YES, live-tested, cross-validated
**Test:** Hinglish — `"Demo Customer 30 ka outstanding kitna hai aur unka recent sales kaisa raha hai?"`
**Result:** Two real tool calls (`get_outstanding_intelligence` + `get_customer_360`), returned ₹16,95,046 outstanding (CRITICAL risk) and a full sales history (27 transactions, ₹85,02,694 lifetime, DECREASING trend, 178 days inactive) — then **explicitly cross-checked the two sources against each other and confirmed no discrepancy** before presenting a single answer. This exactly matches the real figures already verified live on the Customer Lookup page during the earlier UI visual audit.

### 2.3 Can it navigate to the correct page? — YES, but only for 13 of 52 pages
**Test:** multi-turn follow-up — `"Open their customer profile page for me"` (no name repeated).
**Result:** Correctly resolved "their" to Demo Customer 30 from history, and the response payload contained a real, correctly-shaped navigation action:
```json
"ui_actions":[{"type":"OPEN_CUSTOMER","parameters":{"canonical_customer_id":"cust_61e9e0596ed98fe4","display_name":"Demo Customer 30"},"risk_level":"READ_ONLY"}]
```
**One real inconsistency found:** the answer's own prose said *"I'm not able to literally open or navigate to a screen"* — the model mis-describes its own capability in words, even though the mechanism underneath it worked correctly. This is a minor system-prompt wording issue, not a functional break — worth a one-line prompt fix.

**Bigger gap:** `next-app/lib/actions/action-registry.ts` defines only 15 `UI_ACTION` types, reaching ~13 unique real pages (customer lookup, quotations, invoices, outstanding, sales intelligence, stock intelligence, automation, purchase history, recommendations, command center, tally, forecasting, ai-memory). The app has 52 real page routes. **39 pages have no voice/chat navigation path at all**, including entire functional areas: Approval Center, Data Entry, Admin (Users/Settings), Reports, P&L, GST, Salary, Cash Flow, Working Capital, Tender, Visits, Learning Review, Action Center, Daily Report.

### 2.4 Can multi-turn context be maintained? — YES, live-tested
Already demonstrated by 2.3 above: a pronoun reference ("their") across a 2-turn history correctly resolved to the right customer with no re-statement needed. Mechanism: client replays the last 5 turns verbatim with every request (`use-voice-commands.ts:179-190`); nothing is silently lost or assumed server-side. A separate, optional `conversation_id`-keyed entity-context store exists server-side (`agent_core/llm/conversation_context.py`) for cases where the client can't practically replay everything, but wasn't needed for this test and returned `active_context: null` since no `conversation_id` was supplied — expected behavior, not a bug.

### 2.5 Are consequential actions protected by confirmation and the existing approval workflow? — PARTIALLY
Two write-capable tools exist: `record_payment_received` (md, desk3) and `control_automation` (md). Both use a genuine two-step propose→confirm pattern (a `confirmation_token` is issued on the first call and must be echoed back to actually execute) — **this was verified by reading the code only; no write was attempted, per instructions.**

**Finding worth flagging plainly:** this confirmation mechanism is `agent_core/communication/send_confirmation.py`, a separate module originally built for the Email Copilot's confirm-before-send gate — **it is not the Approval Center / Safe Action Framework** (`agent_core/approval/`) the rest of the app uses for every other consequential action. It is explicitly documented as process-local/in-memory, resetting on every server restart. This is a real architectural fork that should be unified, not two parallel "are you sure?" systems.

### 2.6 Does RBAC apply to voice-triggered actions? — YES, defense-in-depth, verified by code
- The `/api/ai/chat` endpoint itself has no role gate beyond authentication (any logged-in role can ask a question) — this is deliberate; the real enforcement is per-tool.
- Every tool is checked centrally against `TOOL_ROLE_REQUIREMENTS` before it can even be called (e.g., `get_customer_360` and `get_business_intelligence` are `md`-only).
- Several tools **also** re-check role themselves inside their own executor, explicitly commented as defense-in-depth ("must not rely solely on that earlier check holding") — e.g. `record_payment_received`.
- Role/username always come from the verified JWT, never from the request body, at every layer (Express, FastAPI, tool level).

### 2.7 Tally connectivity — verified live, not assumed
`GET /api/tally-connect/status` (role: `md`, called with a legitimate minted token):
```json
{"connected":true,"config":{"host":"localhost","port":9000},"company_name":"Unknown Company"}
```
Traced to source: `connected` is a **genuine live HTTP check** (`is_tally_running()` pings `http://localhost:9000` with a 3s timeout) — not a cached flag. **Tally is actually running and reachable right now.** However, `company_name` resolution silently failed (caught exception swallowed to `None`) — **despite a code comment documenting this exact failure mode was already fixed once**, with a specific TDL Collection pattern replacing a broken `REPORTNAME` query. Not further diagnosed here (out of scope for a voice audit), but worth a dedicated look: either no company is currently open inside the Tally desktop app, or the documented fix has a remaining edge case.

---

## TASK 3 — Implementation Plan

Ordered by leverage (impact ÷ risk), smallest safe change first. **None of these require rewriting the orchestration, the tool system, or the RBAC model — all are additive.**

### 3.1 Hindi/English/Hinglish *understanding* (recognition side)
The backend already understands all three fluently (verified live, §2.1-2.2). The only real gap is capture.
- **Smallest safe change:** make `recognition.lang` switchable, default to a mode that captures Hinglish/Hindi phonemes acceptably. Chrome's `SpeechRecognition` doesn't support genuinely "mixed" recognition in one session, so the practical options are (a) let the user pick `en-IN` vs `hi-IN` in Voice preferences, defaulting to `en-IN` (status quo) but making it real, not hardcoded; or (b) always request `hi-IN` and rely on Claude's already-proven fluency to handle the Romanized/English words that come through imperfectly. Needs a short, cheap live trial of both against real Hinglish speech before picking — this is a UX judgment call, not a technical blocker.
- **Files:** `hooks/use-voice-recognition.ts` (make `lang` a parameter, not hardcoded), `use-voice-preferences.ts` (add a `recognitionLanguage` preference), `voice-help.tsx`/settings UI (expose the toggle).
- **Effort:** small (hours, not days). No backend change needed at all — §2.1/2.2 already prove the backend side works today.

### 3.2 Natural male Indian English spoken responses
Already correctly scoped by the user as a later phase (no paid API yet). When undertaken:
- **Smallest safe change:** add a server-side TTS proxy endpoint behind the existing auth, call it from `use-speech-synthesis.ts` as an alternative backend to `window.speechSynthesis` (keep the browser path as an automatic fallback when the new endpoint fails or isn't configured) — preserves the existing hook's public interface so no caller changes.
- **Files:** new route (Next.js API route or FastAPI), `hooks/use-speech-synthesis.ts`.
- **Dependencies:** an API key for the chosen provider (user decision, not started here).
- **Effort:** small-medium once a key exists; the hook's interface is already clean enough that this is a backend swap, not a rewrite.

### 3.3 Universal page/dashboard navigation
- **Smallest safe change:** extend `action-registry.ts`'s `UI_ACTION` enum and `buildNavigationHref()` to cover the remaining ~39 pages, mirroring the exact pattern already used for the 13 that work. Mechanical, repetitive, low-risk — same three-gate trust chain (server builds it, client re-validates twice) stays untouched.
- **Files:** `next-app/lib/actions/action-registry.ts`, `agent_core/llm/actions.py` (server-side builder), `agent_core/llm/system_prompt.py` (so Claude knows the new destinations exist).
- **Effort:** medium — mechanical but there are ~39 pages to add, each needs its own action type + a one-line test.

### 3.4 Real business-data question answering
**Already working** (§2.1-2.2). No change needed for the 18 existing tools. If new business questions surface that none of the 18 tools answer, add a new tool following the exact pattern of the 18 (dispatch to a real existing function, never a new calculation) — same effort model as any other tool addition in this codebase.

### 3.5 Context-aware multi-turn conversation
**Already working** (§2.4). No change required. Optional enhancement: have the frontend always pass a stable `conversation_id` per session (it already can; just confirm every caller does), so the richer server-side entity-context store (`conversation_context.py`) engages consistently rather than only when a caller happens to supply one.

### 3.6 Safe action execution with confirmation
- **Smallest safe change:** do NOT build a third confirmation mechanism. Point `record_payment_received` and `control_automation`'s confirm step at the real Approval Center (`agent_core/approval/approval_engine.py`) instead of the Email-Copilot-era `send_confirmation.py` — i.e., the AI's "propose" step creates a real `ApprovalCandidate` the same way every other consequential workflow in this app already does, and the "confirm" step is the user approving it through the same Approval Center UI/flow that already exists and is already tested.
- **Files:** `fastapi_service/routers/ai_chat.py` (`_tool_record_payment_received`, `_tool_control_automation`-equivalent), `agent_core/approval/approval_engine.py` (reuse, not modify).
- **Effort:** medium — this is the one item on this list that touches something load-bearing (the Kill Switch/automation controls), so it needs careful, deliberate verification against the existing Approval Center test suite before shipping, not a quick patch.

### 3.7 Natural two-way voice conversation (latency)
This is the item most likely to undermine the other six if left alone: a 28.6-second single-turn response is not a "conversation." Two independent, additive levers, neither requiring a rewrite:
- **Streaming the response** (SSE/chunked) so the UI can start speaking the first sentence while Claude is still composing the rest — the single biggest perceived-latency win, and doesn't change what gets said, only when the user starts hearing it.
- **Reducing tool-call round-trips** where a question needs 2+ sequential tool calls (as seen in §2.2/2.3) — likely already close to minimal given the `is_tool_allowed` gate runs once per call, but worth profiling before assuming.
- **Files:** `fastapi_service/routers/ai_chat.py`, `agent_core/llm/client.py` (`run_chat()`), `next-app/lib/api/ai-chat.ts`, `hooks/use-voice-commands.ts`/`use-speech-synthesis.ts` (to consume partial text and start speaking incrementally).
- **Effort:** medium-large — this is a genuine architecture addition (the whole pipeline is single-shot today), the one item here closest to "new capability" rather than "fix a gap." Should be scoped as its own phase, not bundled with the others.

---

## TASK 4 — Verification table

| Capability | Existing implementation | Test performed | Result | Missing functionality | Files likely requiring changes | Dependencies / effort |
|---|---|---|---|---|---|---|
| English business Q&A | `POST /api/ai/chat` → Claude + 18 real tools | Live call: "What is my total outstanding amount?" | **Working.** Real tool call, honest data-limit disclosure | None | — | — |
| Hindi understanding | Same endpoint; no language-specific prompt instruction exists | Live call, Devanagari question about stock | **Working** (model-native, not explicitly engineered) | STT can't *capture* spoken Hindi (hardcoded `en-IN`) | `use-voice-recognition.ts`, `use-voice-preferences.ts` | Small — frontend only |
| Hinglish understanding | Same endpoint | Live call, Hinglish question about a named customer | **Working**, cross-validated two data sources | Same STT capture gap as Hindi | Same as above | Small |
| Natural male Indian English voice | Browser `window.speechSynthesis` + name-heuristic voice picker | Code read; heuristic confirmed, no live audio test possible via this session | **Best-effort only**, not a guarantee (documented API limitation) | Real generative TTS | `use-speech-synthesis.ts` + new server route | **Deferred by user** — needs a paid provider key |
| Universal navigation | `action-registry.ts`, 15 `UI_ACTION` types | Live call: multi-turn "open their profile" | **Working for 13/52 pages** | 39 pages unmapped | `action-registry.ts`, `agent_core/llm/actions.py`, `system_prompt.py` | Medium — mechanical, ~39 additions |
| Multi-turn context | Client-replayed history (last 5 turns) + optional server entity-context | Live 2-turn test, pronoun resolution | **Working** | None for the common case | — | — |
| Safe/confirmed actions | Two-step token confirm (`send_confirmation.py`), NOT Approval Center | Code read only — no write attempted | **Working but architecturally forked** from the real approval system | Integration with `agent_core/approval` | `ai_chat.py`, `approval_engine.py` | Medium — touches Kill Switch-adjacent code, needs care |
| RBAC on voice actions | Endpoint-level auth + per-tool role gate (defense-in-depth) | Code read, cross-checked against two tools' own re-check logic | **Working** | None found | — | — |
| Wake word | `"hey permaweld"` / `"wake up permaweld"`, locked, opt-in | Code read; locking mechanism cross-checked | **Working** | None found | — | — |
| Streaming / response latency | None — single request/response | Live call measured: **28.6s** for one multi-tool turn | **Not implemented** — real UX obstacle to "natural conversation" | Full streaming pipeline | `ai_chat.py`, `client.py`, `ai-chat.ts`, voice hooks | Medium-large — own phase |
| Tally connectivity | Real live HTTP check against local TallyPrime | Live `GET /status` call | **Tally IS connected right now**; company-name lookup silently fails | Diagnose `get_company_name()` despite a documented prior fix | `utils/tally_connector.py` | Small, but separate from this audit's scope |

---

## Recommended next implementation phases (in order)

1. **Phase A — Make recognition language real** (§3.1): turn the hardcoded `en-IN` into a real, user-visible preference. Smallest, safest, highest-leverage change on this list — the backend brain already proved it doesn't need anything else to understand Hindi/Hinglish.
2. **Phase B — Extend navigation coverage** (§3.3): mechanically add the missing ~39 `UI_ACTION` mappings, same pattern as the existing 13.
3. **Phase C — Unify the confirmation mechanism** (§3.6): point the two write-capable AI tools at the real Approval Center instead of the Email-Copilot-era token store. Needs the most care of the near-term items (touches automation control).
4. **Phase D — Streaming** (§3.7): its own phase, scoped separately, because it's a genuine pipeline addition rather than a gap-fill, and because it benefits every other phase once done.
5. **Phase E — Generative TTS** (§3.2): only once the user is ready to approve a provider and supply a key, per their explicit instruction not to start this yet.

Each phase above is independently shippable and independently revertible — none depends on another being done first, except that Phase D (streaming) makes every other phase feel better once it lands, so it's worth sequencing early if voice *responsiveness* turns out to matter more than voice *coverage* in practice.
