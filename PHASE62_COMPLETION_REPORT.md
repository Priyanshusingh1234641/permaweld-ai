# Phase 62 Completion Report — Continuous Voice Conversation Mode

Explicitly out of scope per the user's instructions and not touched:
hosting, deployment, HTTPS/TLS cutover, model training on voice history,
any new backend streaming infrastructure. This phase is purely a
frontend feature, built as a layer on top of the existing, unchanged
voice pipeline (`PHASE11_SMART_FEATURE_ROADMAP.md` item I6).

---

## 1. Audit summary (Phase 1)

A forked, read-only audit traced the full existing voice/chat/auth
stack before any code was written:

- **Voice recognition**: `hooks/use-voice-recognition.ts` — a thin
  wrapper over the browser's native `SpeechRecognition`, single-shot
  only (one `start()` call → one result/error/end cycle). No
  continuous-listening mode existed anywhere in the codebase.
- **Voice orchestration**: `hooks/use-voice-commands.ts` — the mature,
  single-shot pipeline (recognition → deterministic intent match → RBAC
  check via `checkVoicePermission` → real-data query execution, or a
  Claude fallback through the exact same `askBusinessAi()` the text
  chat panel uses → `speechSynthesis` TTS → ephemeral history).
- **Speech synthesis**: `hooks/use-speech-synthesis.ts` — `speak()`/
  `cancel()`/`isSpeaking`, already calling `cancel()` internally before
  starting a new utterance.
- **Session/auth**: `lib/api/client.ts`'s `apiFetch` already has a
  transparent 401 → refresh → retry interceptor, using an httpOnly
  refresh-token cookie — already sufficient for a voice session that
  outlives the 15-minute access token, with zero new code needed.
- **History/storage**: `stores/voice-store.ts` — explicitly documented,
  ephemeral, client-only, per-session history with "no backend storage,
  per the explicit 'no unnecessary backend storage' instruction."
- **Kill Switch / Approval Engine**: `agent_core/llm/tools.py`'s tool
  set is read-only by construction — the voice/chat pipeline has no
  consequential-action path at all, so Kill Switch / Approval Engine
  gating (requirement 9) is structurally satisfied by reusing this
  pipeline unchanged, not something this phase needed to add.

**Finding**: no continuous/hands-free conversation mode existed. This
is genuinely new scope — not one of `PHASE11_SMART_FEATURE_ROADMAP.md`'s
original 52 audited candidates, but a UX capability layered on the
already-live I1-I3 voice queries.

## 2. Scope confirmed (Phase 2)

Presented to the user with the audit evidence above; two scope-narrowing
decisions were confirmed before implementation:

1. **Defer true server-side streaming.** This slice builds continuous
   listening/turn-taking/barge-in entirely on the existing hooks; a
   turn is still a blocking request → full response → speak cycle, not
   token-by-token streaming. No new backend streaming infrastructure
   was added.
2. **Transcript storage: text-only, consent-gated, no raw audio ever.**
   On investigation this resolved to "no *new* persistence at all": every
   turn already flows through `useVoiceCommands()`'s own `finish()`,
   which (unchanged) records into the existing ephemeral, client-only
   `voiceStore` history. Since this phase adds zero new, more-durable
   persistence, there is no new consent decision to gate — nothing
   beyond today's already-reviewed ephemeral behavior is retained. Raw
   audio is never stored in any mode: the browser's own
   `SpeechRecognition`/`speechSynthesis` APIs are used directly; no
   `MediaRecorder`, no audio blob, no upload exists anywhere in this
   feature.

## 3. Implementation (Phase 3)

**Files changed:**
- `next-app/types/voice.ts` — new, additive `ConversationState` type
  (`"stopped" | "listening" | "processing" | "speaking" | "muted" |
  "reconnecting"`), distinct from the existing per-utterance
  `VoiceRecognitionState`.
- `next-app/hooks/use-voice-commands.ts` — two small, targeted changes:
  1. **Barge-in fix** in `handleTranscript`: `synthesis.cancel()` now
     fires the instant a new recognition result arrives, before any
     async processing of the new transcript begins — previously
     playback only stopped once a *new* answer was ready (seconds later
     for a Claude-routed turn). This closes a real latency gap for both
     the single-shot assistant and the new continuous mode.
  2. The hook's raw `recognitionStatus` (from `useVoiceRecognition`) is
     now exposed in its return value, distinct from the existing
     overlaid `state` — the new conversation hook needs to know
     specifically "is the mic itself live" to decide whether restarting
     would be redundant or start a second concurrent recognition
     instance.
- `next-app/hooks/use-voice-conversation.ts` (new) — the continuous-mode
  orchestrator. Composes `useVoiceCommands()` as a black box (zero
  duplication of its matching/RBAC/fetch logic) and adds exactly one new
  thing: a persistent-session state machine that restarts listening
  automatically, plus mute/end controls and bounded reconnect-on-error
  recovery. No new agent, no new chat pipeline, no new backend call.
- `next-app/components/voice/voice-conversation-panel.tsx` (new) — pure
  display/controls over the hook above; no recognition/matching/RBAC
  logic.
- `next-app/components/voice/voice-assistant.tsx` — one import + one
  render call, mounting the new panel inside the existing Voice
  Assistant dialog, below the existing single-shot controls.

**Design decisions, each grounded in existing code/architecture:**
- **Continuous listening** (requirement 1) is achieved by having the new
  hook externally call `startListening()` again whenever one reactive
  rule's conditions hold (active, not muted, not reconnecting, not
  mid-"processing", mic not already listening), debounced 300ms — not
  by modifying `useVoiceRecognition`'s single-shot internals.
- **Barge-in** (requirement 4) is deliberately *not* a second, concurrent
  `SpeechRecognition` instance (fragile/inconsistent across browsers).
  It falls out of two already-combined pieces: the mic is kept live
  during the "speaking" state (the same restart rule naturally extends
  into it), and the barge-in fix above cancels in-progress speech the
  instant a new result lands.
- **Turn-taking / auto-return-to-listening** (requirements 2-3) is the
  same single restart rule, extended across the "processing"/"speaking"
  states rather than only after "idle".
- **Recovery from errors** (requirement 5): recognition errors increment
  a bounded consecutive-error counter; crossing a threshold (3) enters a
  `"reconnecting"` state with a fixed backoff (1500ms) before retrying,
  capped at 5 reconnect cycles before giving up with an honest error
  message — never a silent infinite retry loop. Plain silence
  (`"empty"`/no-speech-timeout) is never counted as an error. The
  streak resets only on genuine evidence the mic is working (`"result"`
  or `"empty"`) — **not** on `"listening"`, which fires the instant
  every restart attempt begins, success or not; resetting on it would
  make a real failure streak unreachable (caught and fixed during test
  development — see §4).
- **Mic permission denial** (requirement 7) is terminal for the session —
  retrying a browser permission denial can never succeed on its own, so
  the hook stops cleanly with a clear message rather than looping.
- **Clear UI states** (requirement 7): `stopped`/`listening`/
  `processing`/`speaking`/`muted`/`reconnecting`, each with a distinct
  icon/label in the panel; an explicit Mute and End Conversation control
  is always visible once a conversation is active.
- **RBAC/Kill Switch parity** (requirement 6): every turn still calls the
  identical `askBusinessAi(message, "voice")` / `checkVoicePermission`
  path the single-shot assistant already used — no new argument exists
  through which a different role/permission could be smuggled through.
- **Session/auth** (requirement 5, network recovery): no new code — the
  existing `apiFetch` 401-refresh-retry interceptor already covers a
  conversation outliving the access token.

## 4. Testing (Phase 4)

**New test file**: `next-app/tests/voice-conversation-mode.test.ts` — 13
tests, all passing, following this codebase's established
`FakeSpeechRecognition`/fake-`speechSynthesis`/`vi.useFakeTimers`
conventions (from `tests/voice-claude-integration.test.ts` and
`tests/use-duplicate-check.test.tsx`). No test touches a real
microphone, speaker, or network call.

Coverage, matching every explicitly required scenario:
- **Continuous listening**: a new recognition instance starts
  automatically after a turn completes, with no manual
  `startConversation()` call; verified across 3 consecutive turns.
- **Turn-taking**: `listening → processing → speaking → listening`
  observed in order for one real turn.
- **Barge-in**: a new result arriving while `isSpeaking` is true cancels
  the in-progress utterance immediately (before the interrupting turn
  even resolves) and the interrupting answer is the next one spoken.
- **Mute/unmute**: mic stops immediately on mute, never auto-restarts
  while muted (confirmed across a multi-second timer advance), and
  resumes automatically on unmute.
- **Session termination**: `endConversation()` stops listening/speaking
  and the hook never auto-restarts afterward.
- **Permission denial**: a `"not-allowed"` recognition error stops the
  session with a clear message and never retries.
- **Network/recognition failure recovery**: plain silence is never
  treated as an error; three failed attempts in a row correctly enter
  `"reconnecting"`, no retry attempt happens before the backoff elapses,
  and recovery is automatic once it does; a scenario where every retry
  keeps failing correctly gives up with an honest "lost connection"
  message instead of retrying forever.
- **RBAC/Kill Switch parity**: the Claude fallback call carries no
  role/username (only `(message, "voice")` — structurally impossible to
  smuggle a different role); a role-restricted deterministic command is
  still denied identically through continuous mode.
- **Unsupported browser**: `startConversation()` reports an honest error
  and never flips `isActive`, rather than showing a fake listening
  state.

**Two real bugs caught and fixed while writing these tests** (not just
test-design issues):
1. **Reset-condition bug** in `use-voice-conversation.ts`: the
   consecutive-error counter originally reset on `recognitionStatus ===
   "listening"` — but `"listening"` fires at the start of *every*
   restart attempt, successful or not, since a restart always calls
   `recognition.start()` (→ `onstart` → `"listening"`) before it can
   possibly fail again. This made `MAX_CONSECUTIVE_ERRORS_BEFORE_RECONNECT`
   effectively unreachable — every retry's own "listening" blip erased
   the count before a 2nd/3rd real failure could ever accumulate. Fixed
   by resetting only on `"result"` or `"empty"` (genuine evidence of a
   working mic), confirmed by the reconnect tests above, which failed
   against the original logic and pass against the fix.
2. **Test-harness pollution** (test-only, not production): the fake
   `SpeechRecognition`'s `static lastInstance` wasn't reset between
   tests, so a later test's `waitFor(lastInstance !== null)` could pass
   vacuously against a *previous* test's already-unmounted instance.
   Fixed by resetting it in `beforeEach`.

**Regression / build checks:**
- `npx tsc --noEmit -p .` — clean, 0 errors, across the whole project.
- `npx eslint .` — clean for every touched/new file; the only errors
  anywhere in the project are 5 pre-existing `no-require-imports`
  findings in `server.js`, confirmed via `git diff --stat` to be
  completely untouched by this phase.
- `npx vitest run` (full next-app suite) — **652 passed, 68 files**,
  including all pre-existing voice tests (`voice-claude-integration.test.ts`,
  `voice-permissions.test.ts`) unchanged and passing — confirms text
  chat, the single-shot voice assistant, and every other page's tests
  are unaffected.
- `npm run build` — clean production build, all 56 routes generated.

**Live verification** (real browser, real Chrome `SpeechRecognition`/
`speechSynthesis`, authenticated as the existing `test_qa`/`md` account
via a freshly minted refresh-token JWT — no password reset, no
credential change, following the established live-JWT-verification
convention):
- The Voice Assistant dialog renders the new "Continuous Conversation
  Mode" panel below the existing single-shot controls, with the
  required privacy copy ("Transcripts are kept only for this browser
  session... never recorded as audio").
- **Start Continuous Conversation** → real mic permission was already
  granted in this environment → genuine `"Listening…"` state reached.
- **Mute** → immediately shows `"Muted — mic is off"` with an Unmute
  control; **Unmute** → returns to `"Listening…"` automatically.
- **End Conversation** → returns cleanly to the "off" state with the
  Start button.
- Zero console errors/exceptions across the entire interaction sequence.
- The existing single-shot "Start Voice Command" button still renders
  and responds normally alongside the new panel (no visual or
  functional regression).

**What was not, and could not responsibly be, live-verified**: an actual
spoken turn end-to-end (saying something out loud and hearing a real
Claude-routed answer back) — this automated browser environment has no
real microphone audio input to provide, so no genuine speech was ever
recognized during live testing. This path is covered by the mocked,
deterministic unit tests in §4 instead (turn-taking, barge-in, and RBAC
parity tests all exercise the full `handleTranscript` → `askBusinessAi`
→ `speak` path with a simulated transcript).

**A side effect caught and corrected during live verification**:
running `npm run build` while the `next dev` server was still live
corrupted the dev server's `.next` build artifacts (dev and prod builds
share the same output directory), causing a `ChunkLoadError` in the
browser. Flagged to the user and the dev-server restart was done only
after explicit approval (the task's own "do not restart live services
without approval" instruction) — `.next` was cleared and `npm run dev`
restarted cleanly; verified via the live UI checks above afterward. No
other live service, hosting configuration, or environment variable was
touched.

## 5. Known limitations

- True token-by-token streaming (the AI's response starting to speak
  before the full answer is generated) is explicitly deferred per the
  confirmed scope decision — a turn is still request → full response →
  speak.
- `conversationState`'s derivation falls back to `"listening"` for any
  recognition status that isn't `"processing"`/`"speaking"` while
  active, including a transient `"error"` status in the ~300ms window
  before the next auto-retry. This is a deliberate simplification (the
  `ConversationState` type has no dedicated "error-but-recovering"
  bucket, and the window is sub-second) rather than an oversight; a
  future phase could add a distinct state if this proves confusing in
  practice.
- Echo cancellation relies entirely on the browser's own
  `SpeechRecognition` implementation — no app-level echo suppression was
  added (out of scope: no Web Audio API processing exists anywhere in
  this codebase to build on).
- A real, full spoken round-trip was not live-verified, for the honest
  reason given in §4 (no real microphone input available in this
  environment) — not because it was skipped.

## 6. Roadmap update

`PHASE11_SMART_FEATURE_ROADMAP.md`'s Priority A table gets a new row,
**I6 — Continuous (hands-free) voice conversation mode**, marked DONE
(Phase 62) and pointing to this report, noting it was not one of the
original 52 audited candidates.

---

**No business data was modified. No new backend endpoint, agent, or
persistence was added. No model was trained on voice history. The Kill
Switch and Approval Engine were not touched because the voice/chat
pipeline this phase reuses has no consequential-action path to gate.**
The only live-service action taken was a dev-server restart, explicitly
approved by the user after being caused by this phase's own build-time
regression check (see §4) — not a baseline capability requested by this
task.
