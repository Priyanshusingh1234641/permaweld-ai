# Generative JARVIS Voice — Plan

Branch: `feat/dashboard-3d-redesign`. Status: **approved, Phase 1 in progress**. Sourced from a direct audit of the real codebase (two research passes: backend `agent_core`/FastAPI, frontend voice pipeline) plus live verification of Sarvam AI's current official docs. Every claim below is either a direct code citation (`file:line`) or explicitly marked as a vendor claim / estimate / decision — nothing is guessed and presented as fact.

## Decisions (resolved 2026-11-01, supersede the original "open questions")

1. **Write actions in voice mode: read-only.** The 2 write-capable tools (`control_automation`, `record_payment_received`) are excluded from the tool list offered to Claude whenever `channel == "voice"` — Claude cannot call them at all for a voice turn, not merely instructed not to. If the user asks for a write action by voice, the spoken/shown reply says it will surface in the panel, and the **existing UI confirmation card must be tapped** — never a spoken "haan"/"yes" alone. `send_confirmation.py` and the Approval Engine are **not** touched by this project — noted as a follow-up in §7's risks.
2. **Hinglish: no transliteration in either direction.** Claude returns a structured dual-field response for every voice turn (all languages, not just Hinglish): `display_text` (Roman-script, English business words kept in English) and `speech_text` (Devanagari for Hindi content, Indian comma-grouped numerals). Validated on arrival; if `speech_text` is missing/empty, speech falls back to `display_text`.
3. **Sarvam data sharing: approved.** Real answer text (customer names, amounts) may be sent to Sarvam for TTS. See the retention/training note added to §4b. The `ttsEngine` setting **defaults to `"browser"`** and only switches to Sarvam when explicitly changed.
4. **Speakers**: real candidate IDs with gender/style added to §4b's table; the Settings picker plays a short sample before committing (browser voices: Phase 1, trivial — `speechSynthesis.speak()` needs no network; Sarvam voices: Phase 3, needs a real TTS call to preview).

---

## 1. Audit (facts only)

### Current STT
- `hooks/use-voice-recognition.ts` wraps the native `SpeechRecognition` API directly. `lang` is a single value per session (`language: string = "en-IN"`, line 53) — the Web Speech API has no "auto-detect" or mid-session language switch; you pick one language before `start()`.
- `interimResults` is always on (line 130): live partial results update the visible transcript and feed a barge-in heuristic, but only a final result (`isFinal !== false`) ever triggers a command.
- A 1500ms silence-nudge timer stops recognition on silence (`SILENCE_TIMEOUT_MS`, line 18).
- A shared Zustand lock (`acquireRecognitionLock`/`releaseRecognitionLock`, `stores/voice-store.ts`) prevents two concurrent real `SpeechRecognition` sessions anywhere in the app — important: this lock is shared across `VoiceAssistant` (global panel), `VoiceConversationPanel` (Command Deck's "Voice" tab), and `useWakeWord`'s passive listener.

### Transcript flow today
`hooks/use-voice-commands.ts`'s `handleTranscript(transcript)`:
1. `matchIntent(transcript)` (deterministic, `lib/voice/command-matcher.ts`) — word-boundary substring match against `VOICE_INTENTS`.
2. **Matched** → navigate and/or fetch via the existing real endpoint for that intent (`fetchAndBuildQueryResponse`), speak the result.
3. **Unmatched (`status === "unknown"`)** → **already falls through to `askBusinessAi(transcript, "voice", buildVoiceHistory(voiceHistory), conversationId, currentScreen)`** — the exact same Claude-backed endpoint the text panel uses (line 328). This is the critical finding: **the generative fallback already exists today.** What's missing is a voice-tuned system prompt, streaming, sentence-by-sentence speech, and better number formatting — not the fallback itself.
4. Response → `finish()` → added to `useVoiceStore().history`, and if `voiceResponseEnabled`, `toSpokenText(result.answer)` is spoken as **one whole-utterance** `speechSynthesis.speak()` call.

### Current TTS
- `hooks/use-speech-synthesis.ts` wraps `window.speechSynthesis`. **"Auto-pick best voice" logic already exists** in `lib/voice/speech-utils.ts`'s `pickVoiceForText()`: detects the text's language via `detectSpokenLanguage()` (Devanagari-char ratio >50% → `"hi"`, else `"en"`), then prefers a voice whose **name** matches a small hint list — but that list is currently **male**-name-hinted (`ravi`, `hemant`, `prabhat`, `madhur`). The examples in this request (Swara, Neerja — both female "Natural" voices) mean **this preference list needs updating**, not just reusing (see §4a).
- `rate = 0.95` fixed; `volume` from the persisted preference; `speak()` always `cancel()`s first — **no queueing, no partial/sentence playback, one shot per turn.**
- `toSpokenText()` (`lib/voice/speech-utils.ts:187-198`) already strips markdown and converts **₹-prefixed amounts only** to crore/lakh wording — but in **decimal form** (`"1.75 crore rupees"`), not the integer-split word form this plan wants (`"1 crore 75 lakh"`). A plain number not preceded by `₹` is spoken as-is, unconverted. **New work needed**, building on an existing, working foundation — not from scratch.

### Command Deck's `askBusinessAi` (the Claude brain)
- **Endpoint**: `POST /ai/chat` (FastAPI, `fastapi_service/routers/ai_chat.py:779-781`, mounted at `/ai/chat` in `main.py:143`), reached via Express `POST /api/ai/chat`. Request: `{message, role, username, channel="text", history[] (≤40), conversation_id, current_screen}`. `channel` is **already** a real field — "voice" is already a distinct value passed today, just not yet branched on differently in the prompt (confirmed the parameter exists; whether `system_prompt.py` does anything with it yet is unconfirmed — a Phase 1 discovery item, not assumed).
- **Model**: `claude-sonnet-5` (`agent_core/llm/config.py:22`), `max_tokens=1500`, `max_tool_calls=6` (env `AI_CHAT_MAX_TOOL_CALLS`), `timeout_seconds=30.0`, `max_retries=2`. No `temperature` override.
- **Not streamed**: `client.messages.create(...)` (`agent_core/llm/client.py:231`) has no `stream=True` — the full response is awaited, then returned as one JSON block. Confirmed: **zero streaming anywhere** in the current pipeline, front or back.
- **27 registered tools** (`agent_core/llm/tools.py:41-68`), exactly **2 write-capable**: `control_automation`, `record_payment_received`.
- **Memory is already hybrid**: client sends the last ~10 turns fresh each call (`service.py:46,49-79`, server caps what it actually uses even though up to 40 are accepted), **and** a server-side `agent_core/llm/conversation_context.py` store tracks structured entity state (active customer/document) keyed by `(username, conversation_id)` — real multi-turn memory exists today, nothing new needed structurally.
- **Approval Engine exists** (`agent_core/approval/approval_engine.py` + REST surface in `agent_core_approvals.py`: create/begin_review/approve/reject/execute), but **confirmed still true today**: both write-capable tools (`tools.py:913,941`, `ai_chat.py:614,646`) still call the older, separate `agent_core/communication/send_confirmation.py` propose/confirm mechanism instead — `pending_business_action_store.py` still has zero callers anywhere in the repo. This is a pre-existing, already-documented gap (JARVIS Phase C, paused). **This plan does not attempt to fix it** — voice reuses whatever confirmation mechanism is actually live today, exactly as text already does, never a third path.
- **No real latency or token numbers exist anywhere in the codebase** — every `duration_ms`/`input_tokens`/`output_tokens` value found is a synthetic test mock (e.g. `duration_ms=100`, `input_tokens=10`). The cost/latency figures in §7 below are therefore explicitly labeled estimates, not measurements — Phase 2's live test is the first real data point.
- **Activity logging**: `persist_activity_log()` (`agent_core/integrations/activity_logging.py:83-95`) is shaped for agent-dispatch events (agent_name/trigger/action/result/tools_used), a poor fit for "characters sent to TTS." The closer existing pattern is `agent_core/llm/telemetry.py`'s `AiChatTelemetry` singleton (`record(status, duration_ms, tool_call_count, input_tokens, output_tokens, channel)`) — §4b proposes a small sibling module following the same pattern, not force-fitting into either existing mechanism.

---

## 2. Brain

**Core insight: hybrid routing already exists** (matcher-first, Claude-fallback). The real work is making the fallback voice-appropriate, not building a new routing layer.

- **Voice system prompt**: extend `build_system_prompt()`'s existing `channel` parameter with a `channel == "voice"` branch: short answers (1–3 sentences unless the user asks for detail), no markdown/tables in the generated prose, and (decision 2) an instruction to close every voice reply with a delimited two-field block the backend parses into `display_text`/`speech_text` (see §3). Comma-grouped Indian numerals (e.g. "₹1,75,000") go in `speech_text` — this satisfies Sarvam's own documented pronunciation requirement (numbers >4 digits need commas) for free, and the existing client-side `toSpokenText()` stays as the fallback cleanup path for the rare case `speech_text` is missing and `display_text` needs stripping before being spoken.
- **Multi-turn memory**: already real (client history + server `conversation_context.py`) — no new mechanism needed, just confirm it stays wired through the new streaming path (§5).
- **Write actions — read-only by decision 1**: the tool list passed to Claude for a `channel == "voice"` request excludes `control_automation` and `record_payment_received` entirely (filtered alongside the existing role-based `is_tool_allowed()` check, so Claude physically cannot call them for a voice turn — not merely told not to). If the user asks for a write action by voice, the reply says it will show it in the panel; the **existing text-channel UI confirmation card is what gets tapped** to actually proceed — voice never accepts a spoken "haan"/"yes" as a confirmation. `send_confirmation.py` and the Approval Engine are untouched by this project (that gap is the separately-scoped, already-paused JARVIS Phase C) — **follow-up note for that effort**: once it lands, voice's read-only restriction should be revisited, since a real Approval Engine flow might make a safe spoken-confirmation path possible later.

---

## 3. Languages

- **Setting**: English / Hindi / Hinglish / Auto, default Auto, remembered per user. Extends `RecognitionLanguage` (`stores/voice-store.ts:36`, currently `"en-IN" | "hi-IN"` only — confirmed, no Hinglish/Auto exists today) to add `"hinglish" | "auto"`, same localStorage persistence pattern.
- **STT language mapping** — the browser API forces one language per session, so "Hinglish"/"Auto" must map to a real STT locale:
  - **Recommendation: `en-IN` for both Hinglish and Auto.** Reasoning (industry-known pattern, not independently benchmarked by me): Chrome's `en-IN` locale tolerates code-switching and tends to romanize mixed speech into readable Latin-script text the downstream matcher/Claude can both handle; `hi-IN` forces Devanagari output and tends to mangle English words embedded in Hindi speech. **This is unverified for this specific app and must be the first thing checked in Phase 1's live 3-languages test** (per your own STEP C instructions) — if `hi-IN` actually performs better for Hinglish here, swap the default.
  - Explicit "Hindi" selection still uses `hi-IN` (unchanged, already works).
- **Auto mode's reply-language decision**: reuses the **already-existing** `detectSpokenLanguage()` (Devanagari-ratio heuristic, `lib/voice/speech-utils.ts`) on the *recognized text* after STT returns, to decide which language to request the reply in and which TTS voice to use. No new detection logic needed — same function `pickVoiceForText()` already calls.
- **Hinglish script handling — decided**: no transliteration in either direction (decision 2). Claude itself produces two fields per voice turn: `display_text` (Roman script, e.g. "Aapka outstanding 1,75,000 rupees hai") and `speech_text` (Devanagari for Hindi words + comma-grouped numerals, e.g. "आपका outstanding ₹1,75,000 है" — English business terms like "outstanding" stay in Latin script even inside `speech_text`, since that's how a Hindi TTS voice correctly pronounces a borrowed English word anyway). Zero transliteration library, zero extra API call — one structured response per turn. The frontend validates both fields exist; if `speech_text` is empty/missing, it speaks `display_text` instead (handles English-only turns too, where the two fields may be identical).
- **TTS voice selection per language**: see §4.

---

## 4. Voice output — two engines

### 4a. Browser (free, fallback)
Current auto-pick logic (`pickVoiceForText()`) already exists but prefers **male**-named voices — your examples (Swara, Neerja, both female "Natural" voices) mean the hint list needs updating, not just reuse. **Recommendation**: rather than hardcoding a new preference list that will drift as OS voice packs change, update the heuristic to prefer any voice whose name contains `"Natural"`/`"Online"` (Edge's own quality marker) regardless of gender, **and** add an explicit voice picker in Settings populated live from `speechSynthesis.getVoices()` (real, enumerated voices only — never a fabricated list) so you can override the auto-pick with whatever is actually installed (Swara/Neerja/Google हिन्दी/etc.), solving the preference question by letting you choose rather than guessing a single "best" voice that will vary by OS/browser.

### 4b. Sarvam AI (primary once key is set)
Verified live against Sarvam's current official docs (not training-data memory) on 2026-11-01. Citations included; anything I couldn't confirm is marked UNVERIFIED.

| Claim | Verified fact | Source |
|---|---|---|
| Non-streaming endpoint | `POST https://api.sarvam.ai/text-to-speech` | docs.sarvam.ai/api-reference-docs/text-to-speech/convert |
| Streaming endpoint | `POST https://api.sarvam.ai/text-to-speech/stream` | docs.sarvam.ai/.../convert-stream.md + search confirmation |
| Auth header | `api-subscription-key` (both endpoints) | both pages above |
| Response (non-stream) | JSON `{request_id, audios: [base64 WAV string, ...]}` | convert page |
| Response (stream) | raw binary audio stream (`audio/mpeg` etc, not JSON) | convert-stream page |
| Model id | `bulbul:v4-flash` is real and current ("Latest model"); `bulbul:v2`, `bulbul:v3` also exist, `v3` is the API default if `model` is omitted | convert page |
| `language_code` | `en-IN`, `hi-IN` (+ 9 other Indian languages) | convert page |
| Speaker format | `<name>_<lang>_<style>`, lowercase. Real catalog confirmed much larger than first estimated: **116 Hindi + 62 English voice entries** (verbatim-requested re-fetch of the voices page, `docs.sarvam.ai/.../voices.md`) | voices.md |
| `pace` | 0.5–2.0 for `bulbul:v4-flash` | convert page |
| `output_audio_codec` — **non-streaming** | `opus` is listed in the schema but **currently returns a validation error** (non-functional); use `wav`, `mp3`, `aac`, `flac`, or `linear16` | convert page (quoted directly) |
| `output_audio_codec` — **streaming** | `opus` **does** work here (along with `mp3`, `linear16`, `mulaw`, `alaw`, `flac`, `aac`, `wav`) — confirms the asymmetry this plan originally assumed, now precisely verified | convert-stream.md |
| Char limit — non-streaming | 2500 chars (`bulbul:v4-flash` and `v3`) | convert page |
| Char limit — streaming | 1–3500 chars | search result + convert-stream.md |
| 429 | Quota-exceeded, with `insufficient_quota_error` / `rate_limit_exceeded_error` error codes | convert-stream.md |
| Number formatting | Numbers >4 digits need commas for correct pronunciation (e.g. "10,000" not "10000") — a real input-formatting requirement on our side | streaming-api doc (search result) |
| Pricing | **Re-verified against the official page only, per your instruction**: `bulbul:v4-flash` pay-as-you-go = **₹1.00 per 1,000 characters** (same rate shown for real-time/streaming/WebSocket variants; Pro ₹0.925, Growth ₹0.85, Business ₹0.80); free signup credits exist, amount unspecified. The earlier third-party aggregator figure (₹2/1,000) is **disregarded** — official page wins, as instructed. No date/version stamp is shown on the pricing page itself, so this should still be spot-checked again right before anything billing-sensitive ships. | sarvam.ai/api-pricing (official, fetched twice, consistent both times) |
| Data retention / training | Sarvam's Trust Center states plainly: *"We don't share data across tenants"* and *"Customer data is never used to train models for other customers. Ever."* **Unclear** from that page specifically: the default retention period for your own account's requests, and whether your own data is used to improve/train models for your own account (their separate Privacy Policy and a configurable workspace retention setting are referenced but not read in full here — would need a dedicated pass if this becomes decision-relevant). | sarvam.ai/trust-center, sarvam.ai/privacy-policy |

**Candidate `bulbul:v4-flash` speakers (decision 4)** — picked for conversational/customer-service style (not sales/ads/sports), gender inferred from the name (not Sarvam-labeled) and flagged accordingly. Cross-checked across 3 separate fetches of the voices page; `ishita_en_customer`/`simran_en_customer` appeared consistently each time, the Hindi picks only once (verbatim-requested fetch) — **recommend a final live listen via the Settings picker's sample-play before you pick, not just this table**, since different fetches of the same page returned different subsets and this is an automated read, not a hand-verified one.

| Language | Speaker ID | Gender (inferred) | Style |
|---|---|---|---|
| Hindi (hi-IN) | `aayan_hi_conversational` | male | conversational |
| Hindi (hi-IN) | `kavya_hi_conversational` | female | conversational |
| Hindi (hi-IN) | `aparna_hi_customer` | female | customer-service |
| Hindi (hi-IN) | `rahul_hi_conversational` | male | conversational |
| English (en-IN) | `dev_en_conversational` | male | conversational |
| English (en-IN) | `ishita_en_customer` | female | customer-service |
| English (en-IN) | `simran_en_customer` | female | customer-service |
| English (en-IN) | `roopa_en_conversational` | female | conversational |

**FastAPI endpoint**: new `POST /api/voice/tts` (Express passthrough → FastAPI `POST /voice/tts`, mirroring the existing `/api/ai/chat` → `/ai/chat` pattern). Auth + RBAC identical to the existing voice-adjacent endpoints (any authenticated role, matching `ai_chat.py`'s own gate — confirm exact role list at Phase 3). `SARVAM_API_KEY` read server-side only via `fastapi_service/core/config.py`'s existing `load_dotenv()` pattern, **never** returned to the frontend, **never** logged (the key itself — character *counts* are logged, not content).

**Streaming architecture decision**: rather than relaying Sarvam's own binary `/stream` endpoint through FastAPI (real complexity: a true server-to-server audio relay), **recommend calling Sarvam's plain (non-streaming) endpoint once per completed sentence** as the agent's text streams in sentence-by-sentence (§5) — each sentence is well under the 2500-char REST limit, and the frontend queues/plays each returned short audio clip in sequence. This satisfies "sentence-by-sentence speech" without needing full binary-stream relay plumbing. The true Sarvam `/stream` endpoint is a possible **future** optimization if even lower latency is needed later — not required for this plan's phases.

**Auto-fallback to browser TTS**, each with a small non-blocking notice: missing key → silent fallback (no key configured yet, no need to alarm); Sarvam HTTP error or 429 → fallback + notice; daily cap exceeded (tracked server-side, see below) → fallback + notice.

**Logging**: new small module `agent_core/integrations/sarvam_telemetry.py` (or similar), same singleton pattern as `agent_core/llm/telemetry.py` — per-request character count + running daily total, written to its own data file (e.g. `data/agent_reports/sarvam_tts_usage.json`), read back by the FastAPI endpoint to decide whether the daily cap has been hit. **Not** shoehorned into `persist_activity_log()` (wrong shape for this) or `AiChatTelemetry` (different concern) — a small sibling module following the same established pattern.

---

## 5. Speed — streaming

- **Target**: first spoken words audible well before the full answer has finished generating.
- **Backend**: add streaming support to `agent_core/llm/client.py`'s `run_chat()`, but **only for the final text-generation turn**, after all tool calls (if any) have already resolved — streaming through intermediate tool-call round-trips is real added complexity (Anthropic's streaming API supports it via content-block deltas, but it's non-trivial with up to 6 tool-call round-trips) and isn't needed for the latency goal, since tool calls are typically fast internal round-trips relative to final answer generation. **New endpoint** `POST /ai/chat/stream` (SSE), used only by the voice pipeline — the existing, already-tested `/ai/chat` endpoint stays completely untouched, so the text panel and `VoiceConversationPanel` (which shares the same hooks, confirmed — any change to `use-voice-commands.ts`/`use-voice-conversation.ts` already reaches both Command Deck's Voice tab and the global panel automatically) are not put at risk.
- **Frontend**: read the SSE stream, buffer tokens, split on sentence boundaries (., !, ?, and Hindi ।), fire one Sarvam/browser-TTS call per completed sentence while later sentences continue generating.
- **Measurement**: extend the **existing** `[voice:latency]` `console.debug` convention already present in `use-voice-commands.ts` (recognition-end, request-sent, request-resolved timestamps already logged there) with two more checkpoints: first-stream-chunk-received, first-TTS-audio-actually-playing. No new logging convention invented.
- **Target latency (estimate, not measured — flagged explicitly)**: rough goal of first audio within 2–4 seconds of the user finishing speaking for a single-tool-call query, breaking down as: STT finalize (~200–500ms, browser-dependent) + tool-call round-trip (unmeasured today) + model's own time-to-first-token (typically a few hundred ms for Sonnet) + Sarvam's own vendor-claimed sub-250ms time-to-first-audio for `bulbul:v4-flash` (a marketing claim, not independently verified by me). **Phase 2's live test is the first real measurement** — these numbers may be wrong in either direction.

---

## 6. Barge-in

**Good news: this mostly already works today.** `use-voice-conversation.ts` already keeps the mic live during "speaking" and immediately `synthesis.cancel()`s in-progress TTS the instant a new recognition result arrives, *before* processing it (existing barge-in, Phase 62). Tap-to-stop already exists (`Stop Speaking` button → `conversation.stopSpeaking`). Closing the panel already calls `endConversation()` → `stopSpeaking()` (`voice-assistant.tsx`'s `handleOpenChange`). **All three triggers (speak-over, tap, close) are already real today.**

The actual work for this plan: when streaming + a Sarvam audio queue are added (§4b, §5), the **same** cancel path must also clear any queued-but-not-yet-played sentence clips and abort any in-flight Sarvam request — this is a **regression-prevention** item (don't let the new queued-playback mechanism bypass the existing single `stopSpeaking()` call path), not a net-new feature.

---

## 7. Plan details

### Files to create/change

**Frontend (`next-app/`)**
| File | Change |
|---|---|
| `stores/voice-store.ts` | Extend `RecognitionLanguage` to include `"hinglish" \| "auto"`; add `ttsEngine: "browser" \| "sarvam"`, speaker/pace preferences |
| `hooks/use-voice-preferences.ts` | Expose the new preferences (same pattern as existing ones) |
| `lib/voice/speech-utils.ts` | New `toSpokenIndianNumberWords()` (integer-split "X crore Y lakh" style) alongside the existing decimal-style `toSpokenText()` — keep both, used in different contexts if needed |
| `lib/api/voice-tts.ts` *(new)* | Thin client for `POST /api/voice/tts`, mirrors `lib/api/ai-chat.ts`'s pattern |
| `hooks/use-speech-synthesis.ts` | Add engine selection (browser vs. Sarvam), update browser voice auto-pick heuristic (§4a), sentence-queue playback |
| `hooks/use-voice-commands.ts` | Wire the new streaming endpoint for the Claude-fallback branch; sentence-splitting as text arrives |
| `components/voice/voice-assistant.tsx` | Language setting (English/Hindi/Hinglish/Auto), TTS engine + voice picker + pace slider in Settings, sentence-by-sentence bubble updates as the stream arrives |
| `server/src/routes/*` | New Express passthrough route for `/api/voice/tts` (exact existing file to mirror — a Phase 1 discovery item, likely alongside wherever `/api/ai/chat` is defined) |

**Backend (`fastapi_service/`, `agent_core/`)**
| File | Change |
|---|---|
| `fastapi_service/routers/voice_tts.py` *(new)* | `POST /voice/tts` — RBAC + rate-limit mirroring `ai_chat.py`, calls Sarvam, returns audio bytes or a typed `{unavailable: true, reason: "no_key"\|"rate_limited"\|"daily_cap"\|"error"}` response so the **frontend** decides the browser-TTS fallback (FastAPI doesn't need to know about browser voices) |
| `agent_core/integrations/sarvam_telemetry.py` *(new)* | Daily character counter + per-request log, same singleton pattern as `agent_core/llm/telemetry.py` |
| `agent_core/llm/system_prompt.py` | Extend `build_system_prompt()`'s existing `channel` param with a `"voice"` branch: short answers, no markdown/tables, Devanagari-native Hindi (§3) |
| `agent_core/llm/client.py` | Add streaming support to the final text-generation turn only (new capability, opt-in) |
| `fastapi_service/routers/ai_chat.py` (or a new sibling file) | New `POST /ai/chat/stream` (SSE) — existing `/ai/chat` untouched |

### Env vars
`SARVAM_API_KEY`, `TTS_DAILY_CHAR_LIMIT` — added to `.env.example` (empty/50000, with comments); real values go in the real `.env` (not touched by me). `TTS_DAILY_CHAR_LIMIT` is deliberately engine-neutral (master task Part 1 item 4) — the same budget applies to whichever server-side TTS engine is active (Sarvam now, Google Chirp 3 HD or another engine later), never a second per-engine variable.

### Dependencies
- Frontend: none required for basic Sarvam audio playback (native `fetch()` + `<audio>`/`Audio()` suffices for short per-sentence clips); a Devanagari→Roman transliteration library only if you choose option (b) in §3's Hinglish-display question.
- Backend: an HTTP client to call Sarvam from FastAPI — likely `httpx` is already a dependency given the FastAPI stack, but **this needs confirming at Phase 3 build time, not assumed**.
- No speech SDK needed anywhere — Sarvam is plain REST, browser STT/TTS are native Web APIs.

### Tests (repo convention: `tmp_path`, monkeypatched stores, never real `data/`, never real external calls)
- Python: new tests for `voice_tts.py` — Sarvam HTTP calls mocked (never live), `tmp_path`-isolated telemetry file, RBAC allow/deny per role, correct fallback-reason per failure mode, daily-cap enforcement arithmetic.
- Frontend: new vitest coverage for the language setting, TTS-engine switch + fallback behavior, sentence-chunking logic, and a **regression test that barge-in still stops everything** (queued Sarvam clips included) when streaming/Sarvam are added.

### Risks
- **Claude cost per conversation**: no real token numbers exist anywhere in this codebase to extrapolate from (confirmed — only tiny synthetic test mocks). I can only offer a **method**, not a number: estimate input tokens as (system prompt + up to ~10 history turns + tool results) and output as (≤1500 token cap, typically far less for a short voice answer), then apply Anthropic's current published Sonnet pricing (not checked in this research pass — a quick separate lookup, not blocking this plan). Treat any dollar figure stated before that lookup as a placeholder, not a commitment.
- **Latency**: unmeasured today; Phase 2's live test is the first real data.
- **Hinglish accuracy**: the `en-IN` vs `hi-IN` STT choice for Hinglish is an informed guess, not a benchmark — Phase 1's live 3-language test is where this actually gets decided (and the default may need to change based on it). The Devanagari-ratio language-detection heuristic (reused, not new) can misclassify genuinely mixed sentences — mitigated by letting you override via explicit language selection rather than relying on Auto alone.
- **Safety — voice is now MORE restricted than text, by decision**: voice reuses the same read-only tool/RBAC pipeline `askBusinessAi` already uses, minus the 2 write-capable tools (decision 1) — voice's capability surface is a strict subset of text's, never equal or greater.
- **Safety — one genuinely new surface, approved**: Sarvam becomes a **second external vendor** receiving real business text (customer names, amounts) for TTS, where today only Anthropic ever sees that content (decision 3, approved). Their Trust Center's data-isolation claims are noted in §4b; the precise retention/training terms for your own account were marked unclear there and are worth a dedicated read before this goes to production use, not just before Phase 3 code.
- **Follow-up for the separate, paused JARVIS Phase C effort**: once the real Approval Engine is wired in place of `send_confirmation.py`, revisit whether voice's read-only restriction (decision 1) can be loosened for a real approval-gated spoken flow. Not in scope here.

---

## Decisions log (all 4 original open questions, resolved 2026-11-01 — see top of file for full text)
1. Voice read-only; write tools excluded from the voice tool list; existing UI card must be tapped, never a spoken "yes".
2. No transliteration; Claude returns `display_text`/`speech_text` per turn; fallback to `display_text` if `speech_text` missing.
3. Sarvam approved for real business text; defaults to Browser TTS until explicitly switched.
4. Candidate speaker IDs listed in §4b with gender/style; sample-play required in the Settings picker before committing.

Phase 1 build log and live-test results appended below once complete.
