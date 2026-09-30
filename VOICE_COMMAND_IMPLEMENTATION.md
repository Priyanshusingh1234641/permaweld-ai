# Voice Command Implementation — Technical Detail

## Architecture

```
Web Speech API (SpeechRecognition)
        │  transcript (string)
        ▼
normalizeTranscript()        lib/voice/command-matcher.ts
        │
        ▼
matchIntent()  ──────────────  lib/voice/command-intents.ts (VOICE_INTENTS, data only)
        │
        ├── status: "unknown"    → "I couldn't understand that command." + SUGGESTED_COMMANDS
        ├── status: "ambiguous"  → lists the tied candidates, asks the user to be specific
        └── status: "matched"
                │
                ▼
        intent.kind === "blocked"?
                │
        ┌───────┴────────┐
       yes               no
        │                 │
   blockedReason      checkVoicePermission(intent, user.role)
   (never routed)     lib/voice/voice-permissions.ts
                            │
                    ┌───────┴────────┐
                  denied             allowed
                    │                 │
           "You don't have      intent.kind === "navigation" | "query"
            permission..."             │
                              ┌────────┴─────────┐
                          navigation            query
                              │                    │
                     router.push(route)   fetch via TanStack Query,
                     "✅ Opening X"       same queryKey as the page's
                                          own hook → buildXResponse()
                                          → speak (if enabled) → navigate
```

Orchestrated entirely in `hooks/use-voice-commands.ts`. No step calls an LLM; no step calls a write endpoint, the Approval Engine, the Kill Switch, or the Safe Action Framework.

## File structure

```
next-app/
  types/voice.ts                    Core types + ambient SpeechRecognition declarations
  lib/voice/
    command-intents.ts              VOICE_INTENTS — the data-only command matrix
    command-matcher.ts              normalizeTranscript, matchIntent, SUGGESTED_COMMANDS
    voice-permissions.ts            checkVoicePermission
    speech-utils.ts                 pickVoicePreference, toSpokenInr
    query-responses.ts              buildOutstandingResponse / buildStockResponse /
                                     buildDailySummaryResponse / buildQuotationIntelligenceResponse
  hooks/
    use-voice-recognition.ts        Web Speech API wrapper (SpeechRecognition)
    use-speech-synthesis.ts         Web Speech API wrapper (speechSynthesis)
    use-voice-preferences.ts        localStorage-backed autoGreeting/voiceResponse toggles
    use-voice-commands.ts           Orchestration: match → permission → execute
    use-voice-welcome.ts            buildWelcomeMessage + useVoiceWelcome (side-effect-free)
  stores/voice-store.ts             assistantOpen, session command history (max 20, in-memory)
  components/voice/
    voice-command-button.tsx        Floating mic trigger
    voice-transcript.tsx            State→copy rendering, suggested commands on "unknown"
    voice-history.tsx                Session history list
    voice-assistant.tsx             Dialog composing the above + settings toggles
    voice-welcome.tsx               Once-per-session welcome banner
  app/(dashboard)/layout.tsx        Mounts <VoiceAssistant /> + <VoiceWelcome /> beside <CommandBar />
```

## Intent matching algorithm

No LLM, no fuzzy/semantic matching. For a normalized transcript:

1. Every intent's trigger list is checked with a case-insensitive, **word-boundary** regex (`\btrigger\b`) — not naive substring containment, so `"repay the loan"` never matches the `"pay"` trigger.
2. Each intent's score is its **longest** matching trigger's character length.
3. Across the whole intent set, the single highest-scoring intent wins outright — this lets a more specific phrase ("tally sync") beat a more generic one ("tally") for the same transcript.
4. If two or more *different* intents tie at the same top score, the result is `"ambiguous"` and is never resolved by guessing — the UI asks the user to specify.
5. Blocked intents are matched in their own pass, checked first — a business-execution command must never lose a tie-break to an unrelated navigation intent, and must never fall through to "unknown."

Given the same transcript, this always returns the same result — fully deterministic, unit-tested in `tests/voice-command-matcher.test.ts`.

## Design decisions (spec tensions resolved during implementation)

The original Phase 6 instructions were extremely detailed but contained a few points that could reasonably be read two ways. Each was resolved in favor of the more literal/explicit instruction where one existed, and documented here rather than silently decided.

### 1. Hybrid query + navigate intents

Part 2 (navigation) and Part 5 (data queries) both listed overlapping example phrases for Stock, Outstanding, Daily Business Summary, and Quotation Intelligence (e.g. "Stock Status" appears as both a navigation example and a query example). Rather than picking one behavior and breaking the other section's literal example, these four intents are `kind: "query"`: they fetch and speak/display a real, concise answer **and then** navigate to the corresponding detail page — satisfying both sections' examples without contradiction, and matching Part 7's own guidance ("For large results: speak a short summary and navigate to the relevant page").

### 2. "Open Admin" — decisive, not ambiguous

Part 2 explicitly states: *"Open Admin → Navigate only if the authenticated user has permission"* — implying decisive navigation, not a forced clarification prompt. The bare `"admin"` / `"open admin"` / `"show admin"` triggers were therefore added to `admin_users` (the natural default landing page for the Admin area, matching the sidebar's own "Admin" group entry point), while `admin_settings` only matches more specific phrases ("admin settings", "open settings"). The two trigger lists are disjoint by construction, so this never produces a false ambiguity between them.

### 3. Error-state wording split into two honest states

The spec's example error copy was a single combined string: *"⚠️ Voice recognition is not available or microphone permission was denied."* These are two different failure modes with two different resolutions (switch browser vs. grant a permission), so the implementation reports them as distinct `VoiceRecognitionState` values — `unsupported` ("⚠️ Voice recognition is not available in this browser.") and `mic-permission-denied` ("⚠️ Microphone permission was denied.") — each shown only when the browser genuinely reports that specific condition. This satisfies the underlying requirement (gracefully handle both cases, never fake success) with clearer, more actionable messaging than the combined string would give.

### 4. Trigger-phrase collision avoidance (two self-caught bugs, fixed before any test ran)

- `tally`'s trigger list deliberately excludes "open tally" (10 chars) because it is exactly as long as `tally_sync`'s "tally sync" trigger, which would have falsely tied on "open tally sync." The bare `"tally"` trigger (5 chars) still matches "open tally" via word-boundary containment and loses decisively to "tally sync" (10 chars) for the sync phrase.
- `blocked_payment`'s trigger is the bare word `"pay"` (not `"pay "` with a trailing space); switching the whole matcher to word-boundary regex matching means `"pay"` matches only as a whole word, so `"repay the loan"` is correctly `"unknown"`, not a false payment block.

## Command Center integration

The floating button is labeled "🎤 Ask Permaweld" (`aria-label`, matching the dialog's `DialogTitle`) — the suggested label from Part 8. It is mounted as its own overlay (`<VoiceAssistant />`) beside the existing `<CommandBar />` in `app/(dashboard)/layout.tsx`, following that component's own established pattern (a global dialog driven by its own Zustand store) rather than routing voice commands through `CommandBar`'s own `ALL_NAV_ITEMS`/`router.push` logic — the two are deliberately independent so a change to one never risks the other, though both ultimately call the same `next/navigation` router.

## Command history

Session-only, in-memory (`stores/voice-store.ts`, Zustand, capped at the last 20 entries) — never persisted to `localStorage`, `sessionStorage`, or a backend endpoint. Cleared on a full page reload, same as `CommandBar`'s own transient state.
