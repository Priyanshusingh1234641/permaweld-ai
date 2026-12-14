"use client";
import type { AnswerProvenance } from "@/types/ai-chat";
import * as React from "react";
import { usePathname } from "next/navigation";
import { Mic, MicOff, RotateCw, Send, Settings, Square, Volume2, VolumeX, X } from "lucide-react";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { DEFAULT_OPEN_DOCK_PATHS, useVoiceDockState } from "@/hooks/use-voice-dock-state";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useVoiceStore, ensureSarvamAvailabilityChecked, type VoiceLanguageMode } from "@/stores/voice-store";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceConversation } from "@/hooks/use-voice-conversation";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";
import { useVoiceWelcome } from "@/hooks/use-voice-welcome";
import { useWakeWord } from "@/hooks/use-wake-word";
import { getAvailableVoiceIntents } from "@/lib/voice/command-intents";
import { isValidUiAction } from "@/lib/actions/action-registry";
import { UiActionCard } from "@/components/chat/ui-action-card";
import { AnswerBody } from "@/components/chat/answer-body";
import { AnswerCharts } from "@/components/chat/answer-chart";
import { AssistantAvatar, TypingDotsBubble } from "@/components/chat/assistant-avatar";
import { AiOrb, deriveOrbState } from "./ai-orb";
import { VoiceCommandButton } from "./voice-command-button";
import { VoiceFeedback } from "./voice-feedback";
import { VoiceHelp } from "./voice-help";
import { cn } from "@/lib/utils/cn";
import { synthesizeSpeech } from "@/lib/api/voice-tts";

// Smart Features Phase 6 (original dialog), Phase 89 (wake word), Global
// JARVIS-style Voice Assistant phase (lifted single useVoiceConversation()
// instance) — see those phases' own history for why this is ONE pipeline,
// not several. Step 4 (Dashboard 3D/motion redesign, AI surfaces) restyles
// this into a docked chat panel matching reference/tally-ai-dashboard.html's
// .chat: header (small orb + status), the session's real voice-command
// history (useVoiceStore, Phase 6) rendered as user/AI bubbles instead of a
// single-turn transcript box, a typing-dots bubble while a turn is
// in-flight, and suggestion chips that run REAL existing trigger phrases
// through the EXACT SAME handleTranscript() pipeline a spoken command uses
// (useVoiceCommands.ts's own additive passthrough — see that file's
// comment). Every voice hook, store, permission check, and tool call below
// is unchanged from before this phase — only the JSX/layout changed.
//
// Previously this dialog rendered ONE live transcript box (VoiceTranscript)
// showing only the current/most recent turn. That component stays in the
// tree (it has its own tests, and VoiceConversationPanel/elsewhere may
// still reference the same underlying data shape), but this file no
// longer composes it — the bubble log below renders the same real fields
// (transcript, resultSummary, ui_actions, feedback) directly instead.
export function VoiceAssistant() {
  const open = useVoiceStore((s) => s.assistantOpen);
  const setOpen = useVoiceStore((s) => s.setAssistantOpen);
  const history = useVoiceStore((s) => s.history);
  const clearHistory = useVoiceStore((s) => s.clearHistory);
  const pendingTextQuestion = useVoiceStore((s) => s.pendingTextQuestion);
  const clearPendingTextQuestion = useVoiceStore((s) => s.clearPendingTextQuestion);

  // MASTER TASK v2, Part B — "the JARVIS chat panel docked open on the
  // right of /dashboard by default on >=1440px screens; closing it
  // reverts to the floating orb." Live-review fix — generalized to EVERY
  // page (not just /dashboard): once the panel is open and the viewport
  // is wide enough, it docks and reflows the page's own content
  // (app/(dashboard)/layout.tsx's <main>, via this exact same hook) on
  // any route, not just the one that originally shipped with its own
  // hand-rolled gutter. See hooks/use-voice-dock-state.ts for why this is
  // one shared hook instead of each caller re-deriving a slightly
  // different signal.
  const pathname = usePathname();
  const { isDocked: isDockedContext } = useVoiceDockState();
  const setDockClosed = useVoiceStore((s) => s.setDockClosed);

  const conversation = useVoiceConversation();
  const {
    voiceResponseEnabled,
    setVoiceResponseEnabled,
    wakeWordEnabled,
    setWakeWordEnabled,
    voiceVolume,
    setVoiceVolume,
    voiceLanguageMode,
    setVoiceLanguageMode,
    ttsEngine,
    setTtsEngine,
  } = useVoicePreferences();
  const welcome = useVoiceWelcome();
  const role = useAuthStore((s) => s.user?.role);

  // Global JARVIS-style assistant — an honest, caller-known "we just woke
  // up and are handing off to the conversation pipeline" signal. Never
  // guessed: only ever true for the brief, real window between a
  // wake-word match and the real microphone actually going live
  // (recognitionState reaching "listening") or failing outright
  // (errorMessage set) — see the effect below, and ai-orb.tsx's own
  // header comment for why this can't be derived from
  // useVoiceConversation()'s state alone.
  const [waking, setWaking] = React.useState(false);

  // Step 4 — set for the duration of a tapped suggestion chip's own
  // handleTranscript() call (real text, never speech), so the chat log can
  // show it as the live user bubble before the real microphone's own
  // recognition.transcript would have anything to show. Cleared the
  // instant that same call resolves — never left stale by an unrelated
  // later turn.
  const [pendingTranscript, setPendingTranscript] = React.useState<string | null>(null);

  // Synchronizes with an external system's real status (the browser's
  // actual recognition state) — a genuine effect, not state derivable
  // from props/state alone, matching the same justification
  // use-voice-conversation.ts's own recognitionStatus effect already
  // documents. The single disable below covers this effect's one
  // unconditional setState call; the linter only flags the first per
  // effect.
  // MASTER TASK v2, item 11 — "make Sarvam the default engine when
  // SARVAM_API_KEY is set." Runs once per page load from this
  // single globally-mounted instance (layout.tsx) — never from
  // useVoicePreferences(), which this file's own comment documents as
  // having multiple simultaneous instances in the same render tree,
  // which would otherwise fire this redundantly. applySarvamAvailability
  // itself is a no-op unless the user has never explicitly chosen an
  // engine, so this can never silently override a real choice.
  // Live-review fix — now calls the shared, deduped
  // ensureSarvamAvailabilityChecked() (stores/voice-store.ts) instead of
  // running its own separate fetch: VoiceWelcome's own mount effect
  // awaits that exact same promise before speaking the welcome greeting
  // (the race this fix closes — see that function's own comment), and
  // this effect still only needs to kick it off / let it resolve
  // eventually for whichever answer comes after, unchanged.
  React.useEffect(() => {
    void ensureSarvamAvailabilityChecked();
  }, []);

  React.useEffect(() => {
    if (!waking) return;
    if (conversation.recognitionState === "listening" || conversation.errorMessage) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setWaking(false);
      return;
    }
    // Bounded safety net — never leaves the orb showing "Waking Up"
    // forever if neither condition above is ever reached.
    const timer = setTimeout(() => setWaking(false), 4000);
    return () => clearTimeout(timer);
  }, [waking, conversation.recognitionState, conversation.errorMessage]);

  function handleOpenChange(next: boolean) {
    setOpen(next);
    if (!next) {
      // Closing the panel stops the conversation (mic/speech), but never
      // touches the wakeWordEnabled preference itself — that is a
      // separate, explicit, persisted choice (use-voice-preferences.ts)
      // and closing this overlay must not silently disable it.
      conversation.endConversation();
      setWaking(false);
    }
  }

  // Mic-activation fix (carried forward) — auto-focus the orb's own
  // button the instant the panel opens, so the primary activation
  // control is immediately visible (a focus ring on first paint) and
  // reachable with a single Enter/Space press. The orb IS the "Start"
  // affordance now — there is no separate button to focus instead.
  const orbRef = React.useRef<HTMLButtonElement>(null);
  function handleOpenAutoFocus(event: Event) {
    if (conversation.isSupported) {
      event.preventDefault();
      orbRef.current?.focus();
    }
    // Unsupported browsers: let Radix fall back to its own default — the
    // orb is natively disabled then, nothing meaningful to focus instead.
  }

  // Phase 89 (wake word), reliability-fixed this phase — suspended
  // whenever the panel is already open or the single lifted conversation
  // instance is doing anything but sit idle ("stopped"). Never a second
  // concurrent SpeechRecognition session: see use-wake-word.ts's own
  // handoff fix for why onWake() is only ever called once this hook's own
  // recognition has genuinely released the shared lock.
  const wakeWord = useWakeWord({
    enabled: wakeWordEnabled,
    suspended: open || conversation.conversationState !== "stopped",
    onWake: () => {
      setWaking(true);
      setOpen(true);
      conversation.startConversation();
    },
  });

  const orbState = deriveOrbState({
    isSupported: conversation.isSupported,
    conversationState: conversation.conversationState,
    errorMessage: conversation.errorMessage,
    waking,
  });

  // Step 4 — a turn is "in flight" the instant either a real recognition
  // result or a tapped chip starts processing, through to the moment
  // finish() (use-voice-commands.ts) records it into history. Covers both
  // the mic path (recognitionState) and the chip path (pendingTranscript).
  const isTurnInFlight = pendingTranscript !== null || conversation.recognitionState === "listening" || conversation.recognitionState === "processing";
  const liveUserText = pendingTranscript ?? conversation.transcript;
  // history is newest-first (useVoiceStore); a chat log reads oldest-first.
  const reversedHistory = React.useMemo(() => [...history].reverse(), [history]);

  const availableChipIds = React.useMemo(() => new Set(getAvailableVoiceIntents(role).map((intent) => intent.id)), [role]);
  const chips = CHIP_CANDIDATES.filter((c) => availableChipIds.has(c.id));

  // Step 4 (adjustment 1) — a chip tap must run the SAME pipeline a
  // spoken transcript goes through, never a separate/fake text path.
  // conversation.handleTranscript is the additive passthrough added to
  // hooks/use-voice-commands.ts and hooks/use-voice-conversation.ts for
  // exactly this — zero new matching/permission/fetch logic here.
  async function sendChip(phrase: string) {
    if (pendingTranscript) return; // one chip turn at a time
    setPendingTranscript(phrase);
    try {
      await conversation.handleTranscript(phrase);
    } finally {
      setPendingTranscript(null);
    }
  }

  // MASTER TASK v2, Part D.2 — the new text input runs through the exact
  // same real pipeline sendChip() above already established for chips —
  // never a second/fake text path.
  const [typedText, setTypedText] = React.useState("");
  async function runTyped(trimmed: string) {
    if (!trimmed || pendingTranscript) return;
    setPendingTranscript(trimmed);
    try {
      await conversation.handleTranscript(trimmed);
    } finally {
      setPendingTranscript(null);
    }
  }
  async function sendTyped(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = typedText.trim();
    if (!trimmed || pendingTranscript) return;
    setTypedText("");
    await runTyped(trimmed);
  }

  // Unify-the-assistant fix — the ONE place pendingTextQuestion
  // (stores/voice-store.ts) is ever consumed: a question submitted from
  // a component with no access to this lifted conversation instance
  // (the header bar's "Ask Permaweld AI…" input, or Command Deck's own
  // ?ask= query param) runs through the exact same runTyped() path a
  // typed message in this panel already uses — never a second/fake
  // text path, never a second useVoiceConversation() instance. Cleared
  // immediately (before the async call resolves) so it can never be
  // replayed by a later mount/remount of this component. This is a
  // genuine effect (synchronizing with the external, cross-component
  // voice store, not a value derivable from props/state alone) — same
  // justification as every other targeted react-hooks/set-state-in-effect
  // disable already in this file (e.g. the recognitionStatus effect
  // above); runTyped's own setPendingTranscript call is the one flagged.
  React.useEffect(() => {
    if (!pendingTextQuestion) return;
    const question = pendingTextQuestion;
    clearPendingTextQuestion();
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void runTyped(question);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingTextQuestion]);

  // Live-review fix — a real, visible mic button in the input bar itself
  // (reference: input · wave · mic · send), additive to the existing orb
  // activation control, not a replacement: same real startConversation/
  // endConversation calls the orb already used, so there is still only
  // ever one conversation session regardless of which control the user
  // taps.
  const isListening = conversation.recognitionState === "listening";
  function toggleMic() {
    if (conversation.isActive) {
      conversation.endConversation();
    } else {
      conversation.startConversation();
    }
  }

  // MASTER TASK v2, Part D.3 — Settings is now a gear-icon sub-view
  // (collapsed by default) instead of an always-open inline disclosure.
  // Mic errors/mute/stop-replay (the status strip below) stay visible
  // outside it regardless of which view is showing.
  const [showSettings, setShowSettings] = React.useState(false);

  // MASTER TASK v2, Part D.5 — a short, never-truncating header status:
  // "Online"/"Listening"/"Thinking"/"Speaking"/"Reconnecting"/"Offline" +
  // a colored dot, replacing the old long capability sentence (reference:
  // .ch small, "Connected to Tally · live data").
  const HEADER_STATUS: Record<typeof orbState, { label: string; dot: string }> = {
    stopped: { label: "Online", dot: "bg-success" },
    waking: { label: "Waking up", dot: "bg-accent" },
    listening: { label: "Listening", dot: "bg-danger" },
    processing: { label: "Thinking", dot: "bg-accent" },
    speaking: { label: "Speaking", dot: "bg-success" },
    muted: { label: "Muted", dot: "bg-warning" },
    reconnecting: { label: "Reconnecting", dot: "bg-warning" },
    offline: { label: "Offline", dot: "bg-muted-foreground" },
    error: { label: "Error", dot: "bg-danger" },
  };
  const headerStatus = HEADER_STATUS[orbState];

  // MASTER TASK v2, Part B — closes whichever surface is currently
  // showing the panel: the Dialog overlay everywhere else, or just the
  // docked-by-default preference when that's what's actually visible
  // (never both — isDockedContext already means the Dialog isn't open).
  // Live-review fix — only pages in DEFAULT_OPEN_DOCK_PATHS
  // (use-voice-dock-state.ts) have a separate "docked by default"
  // preference distinct from assistantOpen (dockClosed); on every other
  // page, docked is just a wide-viewport rendering of the same open
  // state, so closing it there means actually closing the panel, exactly
  // like closing the Dialog overlay does. Unify-the-assistant fix — reads
  // the SAME exported list use-voice-dock-state.ts uses to decide this in
  // the first place, rather than a second, independently-hardcoded
  // pathname check that could silently drift from it.
  function closePanel() {
    if (isDockedContext && DEFAULT_OPEN_DOCK_PATHS.includes(pathname)) {
      setDockClosed(true);
    } else {
      handleOpenChange(false);
    }
  }

  // MASTER TASK v2, Part B — the panel's own UI, shared verbatim between
  // the Dialog overlay (every other context) and the docked-on-dashboard
  // aside below — ONE body, so Part D's later content changes (gear-icon
  // settings, text input, etc.) land in exactly one place rather than two
  // copies that could drift. Plain closures over this component's own
  // state/hooks (not a child component) — deliberately avoids a second
  // useVoiceConversation() call site, which would be a real bug (two
  // independent recognition/mic sessions).
  const panelBody = (
    <>
      {/* Header — reference: .ch (orb + "Connected" status + icon
          controls). */}
          <div className="flex shrink-0 items-center gap-3 border-b border-border px-4 py-3">
            <AiOrb ref={orbRef} size="sm" state={orbState} onActivate={conversation.startConversation} />
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-foreground">Permaweld AI</p>
              {/* MASTER TASK v2, Part D.5 — short, never-truncating status
                  + dot, replacing the old long capability sentence. */}
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <span className={cn("size-1.5 shrink-0 rounded-full", headerStatus.dot)} aria-hidden="true" />
                {headerStatus.label}
              </p>
            </div>
            <button
              type="button"
              aria-label={voiceResponseEnabled ? "Voice response is on — click to turn off" : "Voice response is off — click to turn on"}
              title="Read answers aloud"
              onClick={() => setVoiceResponseEnabled(!voiceResponseEnabled)}
              disabled={!welcome.speechSupported}
              className={cn(
                "flex size-8 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-40",
                voiceResponseEnabled ? "text-accent" : "text-muted-foreground"
              )}
            >
              {voiceResponseEnabled ? <Volume2 className="size-4" /> : <VolumeX className="size-4" />}
            </button>
            {/* MASTER TASK v2, Part D.3 — Settings moved behind this gear
                icon, a sub-view inside the panel (collapsed by default)
                instead of an always-open inline disclosure. */}
            <button
              type="button"
              aria-label={showSettings ? "Back to conversation" : "Settings"}
              title={showSettings ? "Back to conversation" : "Settings"}
              onClick={() => setShowSettings((s) => !s)}
              className={cn(
                "flex size-8 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-surface-muted",
                showSettings ? "text-accent" : "text-muted-foreground hover:text-foreground"
              )}
            >
              <Settings className="size-4" />
            </button>
            <button
              type="button"
              aria-label="New chat"
              title="New chat"
              onClick={clearHistory}
              className="flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-surface-muted hover:text-foreground"
            >
              <RotateCw className="size-4" />
            </button>
            <button
              type="button"
              aria-label="Close"
              onClick={closePanel}
              className="flex size-8 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-surface-muted hover:text-foreground"
            >
              <X className="size-4" />
            </button>
          </div>

          {/* Live-review fix — Part D.2's status strip (mic errors/mute/
              stop-replay) now lives OUTSIDE the scrollable message area,
              shrink-0 like the header above, so it never scrolls out of
              view with the message log and never competes with the
              messages area for the panel's real estate. Still rendered
              in both the conversation and Settings views, unchanged. */}
          {(!conversation.isSupported ||
            orbState === "waking" ||
            (orbState === "error" && conversation.errorMessage) ||
            conversation.isActive ||
            conversation.isSpeaking ||
            conversation.lastResult ||
            conversation.conversationState === "reconnecting" ||
            conversation.ttsFallbackNotice) && (
            <div className="flex shrink-0 flex-col gap-2 px-4 pt-3">
                {!conversation.isSupported && (
                  <p className="text-xs text-warning">Voice recognition isn&apos;t available in this browser — you can still tap a suggestion below.</p>
                )}
                {orbState === "waking" && <p className="text-xs text-muted-foreground">Waking up Permaweld…</p>}
                {orbState === "error" && conversation.errorMessage && (
                  <p className="text-xs text-danger">{conversation.errorMessage} Tap the orb above to try again.</p>
                )}
                {conversation.isActive && (
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" className="flex-1" onClick={conversation.toggleMute}>
                      {conversation.isMuted ? (
                        <>
                          <Mic className="mr-1.5 size-3.5" /> Unmute
                        </>
                      ) : (
                        <>
                          <MicOff className="mr-1.5 size-3.5" /> Mute
                        </>
                      )}
                    </Button>
                    <Button variant="destructive" size="sm" className="flex-1" onClick={conversation.endConversation}>
                      <Square className="mr-1.5 size-3.5" /> End Conversation
                    </Button>
                  </div>
                )}
                {(conversation.isSpeaking || conversation.lastResult) && (
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" className="flex-1" onClick={conversation.stopSpeaking} disabled={!conversation.isSpeaking}>
                      Stop Speaking
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      className="flex-1"
                      onClick={conversation.replay}
                      disabled={!conversation.lastResult || !conversation.speechSynthesisSupported}
                    >
                      Replay
                    </Button>
                  </div>
                )}
                {conversation.conversationState === "reconnecting" && (
                  <p className="flex items-center gap-1.5 text-xs text-warning">
                    <RotateCw className="size-3.5 animate-spin" /> Reconnecting to the microphone…
                  </p>
                )}
                {/* Voice Phase 4 (master task Part 7) — plan §4b's
                    "auto-fallback to browser TTS, each with a small
                    non-blocking notice." Purely informational (the
                    answer is already being spoken via the browser
                    engine by the time this shows) — self-clears a few
                    seconds later (hooks/use-speech-synthesis.ts), never
                    needs a dismiss control. */}
                {conversation.ttsFallbackNotice && (
                  <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    <Volume2 className="size-3.5" /> {conversation.ttsFallbackNotice}
                  </p>
                )}
            </div>
          )}

          {/* MASTER TASK v2, Part D.3; live-review fix D-5 — the message
              log now fills the panel's remaining height on its own
              (flex-1 min-h-0), with the suggestion chips + input bar
              pinned OUTSIDE it, shrink-0, at the true bottom of the
              panel — reference: .msgs fills, .sug/.inp sit below it,
              never inside the same scroll region. The Settings sub-view
              still swaps out the whole conversation view, unchanged. */}
          {!showSettings && (
            <>
              <ScrollArea className="min-h-0 flex-1">
                <div className="flex min-h-full flex-col p-4">
                  {reversedHistory.length === 0 && !isTurnInFlight ? (
                    // Live-review fix — centered in the middle of the
                    // messages area (small orb + one short line), not
                    // stacked at the top like a leftover list item.
                    <div className="flex flex-1 flex-col items-center justify-center gap-3 text-center">
                      <AiOrb state="stopped" size="sm" />
                      <p className="text-xs text-muted-foreground">
                        Ask about outstanding, stock, tenders or sales — by voice, or tap a suggestion below.
                      </p>
                    </div>
                  ) : (
                    <div className="flex flex-col gap-3">
                      {reversedHistory.map((entry, i) => {
                        const isLast = i === reversedHistory.length - 1;
                        const lastResult = isLast && !isTurnInFlight ? conversation.lastResult : null;
                        const lastResultActions = lastResult ? (lastResult.aiChatResult?.ui_actions ?? []).filter(isValidUiAction) : [];
                        return (
                          <React.Fragment key={entry.id}>
                            <UserBubble text={entry.transcript} />
                            <AssistantBubble text={entry.resultSummary} charts={lastResult?.aiChatResult?.charts} provenance={lastResult?.aiChatResult?.provenance}>
                              {lastResult && (
                                <>
                                  {lastResultActions.length > 0 && (
                                    <div className="flex flex-wrap gap-2 pt-1">
                                      {lastResultActions.map((action, j) => (
                                        <UiActionCard key={j} action={action} />
                                      ))}
                                    </div>
                                  )}
                                  <VoiceFeedback result={lastResult} />
                                </>
                              )}
                            </AssistantBubble>
                          </React.Fragment>
                        );
                      })}
                      {isTurnInFlight && (
                        <>
                          {liveUserText && <UserBubble text={liveUserText} />}
                          {conversation.recognitionState === "processing" &&
                            (conversation.liveDisplayText ? (
                              // Voice Phase 4 (master task Part 7) — the
                              // streamed answer's DISPLAY text typing in live
                              // (Voice Phase 2's display_delta events),
                              // replacing the generic typing-dots placeholder
                              // the instant real text starts arriving. The
                              // final, authoritative version replaces this
                              // same spot once finish() records it into
                              // history (reversedHistory above) — this bubble
                              // only ever shows the IN-FLIGHT turn.
                              <AssistantBubble text={conversation.liveDisplayText} />
                            ) : (
                              <TypingDotsBubble />
                            ))}
                        </>
                      )}
                    </div>
                  )}
                </div>
              </ScrollArea>

              {/* Live-review fix — chips + listening status + input bar,
                  pinned to the bottom of the panel (shrink-0, outside the
                  scrollable message area above), reference: .sug/.inp. */}
              <div className="shrink-0 space-y-2 border-t border-border p-3">
                {/* Suggestion chips — reference: .sug. Step 4 (adjustment 1):
                    tapping one runs the EXACT SAME handleTranscript()
                    pipeline a spoken command uses, via conversation's
                    additive passthrough — never a fake text input.
                    MASTER TASK v2, Part D.6 — sentence case (not Title
                    Case), max 4 visible. */}
                {chips.length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {chips.slice(0, 4).map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        disabled={isTurnInFlight}
                        onClick={() => sendChip(c.phrase)}
                        className="rounded-full border border-border px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-accent hover:bg-accent-soft hover:text-accent disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        {sentenceCase(c.phrase)}
                      </button>
                    ))}
                  </div>
                )}

                {/* Live-review fix — real, visible status while listening
                    (wave bars + "Listening…"), shown ABOVE the input bar
                    instead of replacing it, so the mic button below stays
                    in the same place whether or not it's currently active. */}
                {isListening && (
                  <div className="flex min-h-8 items-center gap-3 rounded-[var(--radius-control)] bg-surface-muted/50 px-3 py-2">
                    <div className="flex items-center gap-0.5" aria-hidden="true">
                      {[0, 1, 2, 3, 4].map((i) => (
                        <span
                          key={i}
                          // Live-review fix — `.animate-mic-wave` is a
                          // plain hand-written CSS class (app/globals.css),
                          // not a Tailwind-registered utility, so the
                          // `motion-safe:` variant had no base declaration
                          // to wrap and silently produced no animation at
                          // all; the plain class already has its own
                          // reduced-motion override there.
                          className="h-3.5 w-[3px] rounded-sm bg-[var(--ai-accent)] animate-mic-wave"
                          style={{ animationDelay: `${i * -0.18}s` }}
                        />
                      ))}
                    </div>
                    <p className="truncate text-xs text-foreground">{conversation.transcript || "Listening…"}</p>
                  </div>
                )}

                {/* MASTER TASK v2, Part D.2; live-review fix adds a real mic
                    button (reference: input · wave · mic · send) — tapping
                    it calls the exact same startConversation/
                    endConversation the orb above already uses, so there is
                    still only ever one conversation session regardless of
                    which control starts it. Reference: .inp. min-w-0 on the
                    input keeps this row from overflowing at the 380px panel
                    width. */}
                <form onSubmit={sendTyped} className="flex items-center gap-2 rounded-full bg-surface-muted px-1 py-1 pl-4">
                  <input
                    value={typedText}
                    onChange={(e) => setTypedText(e.target.value)}
                    disabled={isTurnInFlight}
                    placeholder={isListening ? "Listening…" : "Ask anything about your business…"}
                    aria-label="Message Permaweld AI"
                    autoComplete="off"
                    className="min-w-0 flex-1 bg-transparent text-sm text-foreground outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
                  />
                  <button
                    type="button"
                    onClick={toggleMic}
                    disabled={!conversation.isSupported}
                    aria-label={isListening ? "Stop voice input" : "Start voice input"}
                    title={isListening ? "Stop voice input" : "Start voice input"}
                    className={cn(
                      "flex size-8 shrink-0 items-center justify-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-40",
                      isListening ? "bg-danger text-white" : "text-muted-foreground hover:bg-surface hover:text-foreground"
                    )}
                  >
                    {isListening ? <MicOff className="size-3.5" /> : <Mic className="size-3.5" />}
                  </button>
                  <button
                    type="submit"
                    disabled={isTurnInFlight || !typedText.trim()}
                    aria-label="Send"
                    className="flex size-8 shrink-0 items-center justify-center rounded-full bg-[var(--ai-accent)] text-white transition-opacity disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <Send className="size-3.5" />
                  </button>
                </form>
              </div>
            </>
          )}

          {/* MASTER TASK v2, Part D.3 — Settings sub-view: same
              controls the old always-open inline disclosure had,
              collapsed by default now and reached only via the gear
              icon in the header. */}
          {showSettings && (
            <ScrollArea className="min-h-0 flex-1">
              <div className="p-4">
                <div className="space-y-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/30 p-3">
                  <div className="flex items-center justify-between border-b border-border pb-2">
                    <p className="text-xs font-semibold text-muted-foreground">Settings</p>
                    <button
                      type="button"
                      onClick={() => setShowSettings(false)}
                      className="text-xs font-medium text-accent hover:underline"
                    >
                      Back
                    </button>
                  </div>
                  {/* Live-review fix — every row below used to be a bare
                      `flex items-center justify-between` with no min-w-0
                      and no wrap allowance: a flex child's default
                      min-width is `auto` (its own unwrapped content
                      width), so long label text pushed the Switch/Button
                      on its right straight out of the 380px panel instead
                      of wrapping. Every text label here now gets
                      `min-w-0 flex-1` (lets it shrink and wrap instead of
                      forcing the row wider) and every row gets
                      `flex-wrap`/`items-start` so a control that still
                      doesn't fit drops to its own line instead of being
                      clipped — never horizontal scroll, never a cut-off
                      control. */}
                  <div className="space-y-3 pt-2">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-medium text-foreground">{welcome.message}</p>
                      <p className="text-xs text-muted-foreground">
                        {welcome.speechSupported ? welcome.voicePreferenceLabel : "Text-to-speech is not available in this browser."}
                      </p>
                    </div>
                    <Button size="sm" variant="outline" onClick={welcome.speakWelcome} disabled={!welcome.speechSupported} className="shrink-0">
                      Play Welcome
                    </Button>
                  </div>

                  <label className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="min-w-0 flex-1">Auto-play greeting on login</span>
                    <Switch checked={welcome.autoGreetingEnabled} onCheckedChange={welcome.setAutoGreetingEnabled} disabled={!welcome.speechSupported} className="shrink-0" />
                  </label>
                  <label className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="flex min-w-0 flex-1 items-center gap-1.5">
                      {voiceResponseEnabled ? <Volume2 className="size-3.5 shrink-0" /> : <VolumeX className="size-3.5 shrink-0" />}
                      Voice Response (speak answers aloud)
                    </span>
                    <Switch checked={voiceResponseEnabled} onCheckedChange={setVoiceResponseEnabled} disabled={!welcome.speechSupported} className="shrink-0" />
                  </label>
                  {/* JARVIS Workspace upgrade (carried forward) — real control:
                      SpeechSynthesisUtterance.volume is a genuine native
                      property (hooks/use-speech-synthesis.ts applies it on
                      every utterance), so this is not decorative. */}
                  <label className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
                    <span className="shrink-0">Volume</span>
                    <input
                      type="range"
                      min={0}
                      max={1}
                      step={0.1}
                      value={voiceVolume}
                      onChange={(e) => setVoiceVolume(Number(e.target.value))}
                      disabled={!welcome.speechSupported || !voiceResponseEnabled}
                      aria-label="Voice response volume"
                      className="h-1.5 w-28 shrink-0 cursor-pointer accent-accent disabled:cursor-not-allowed disabled:opacity-50"
                    />
                  </label>
                  {/* Generative JARVIS Voice (plan §3) — replaces the old
                      two-option "Recognition language" select. One setting
                      now controls STT locale, the reply language hint sent
                      to Claude, and (via pickVoiceForText's own per-turn
                      detection, unaffected) TTS voice selection — see
                      stores/voice-store.ts's VoiceLanguageMode for the
                      exact en-IN/hi-IN mapping and why Hinglish/Auto both
                      use en-IN for the microphone specifically. The Web
                      Speech API still only ever listens in ONE real locale
                      per session — this is an honest mapping onto that
                      constraint, not a claim of true mixed-language STT.
                      Applies only to the command/conversation microphone —
                      the wake-word listener deliberately stays
                      English-only, unchanged, since its phrases ("Hey
                      Permaweld") are English. */}
                  {/* Live-review fix — label on its own line, select
                      full-width on the next, instead of cramming both
                      into one row (a select's own intrinsic width was
                      part of what overflowed the 380px panel). */}
                  <div className="space-y-1 text-xs text-muted-foreground">
                    <label htmlFor="voice-language-select">Voice language</label>
                    <select
                      id="voice-language-select"
                      value={voiceLanguageMode}
                      onChange={(e) => setVoiceLanguageMode(e.target.value as VoiceLanguageMode)}
                      disabled={!conversation.isSupported}
                      aria-label="Voice language"
                      className="h-7 w-full rounded-[var(--radius-control)] border border-border bg-surface px-2 text-xs text-foreground disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <option value="auto">Auto</option>
                      <option value="english">English</option>
                      <option value="hindi">Hindi</option>
                      <option value="hinglish">Hinglish</option>
                    </select>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Auto picks up both languages naturally. English/Hindi/Hinglish fix the reply language and (for Hindi) switch the microphone to
                    listen in Hindi specifically.
                  </p>

                  <BrowserVoicePicker />

                  {/* Voice Phase 3 (master task Part 6) — plan §4b/
                      decision 3. Defaults OFF ("browser") — Sarvam only
                      ever receives real business text once the user
                      explicitly opts in here. Every failure mode
                      (missing key, rate limited, daily cap, a Sarvam-
                      side error, or a network failure reaching our own
                      backend) already falls back to browser TTS for
                      that one utterance (hooks/use-speech-synthesis.ts)
                      — this toggle only picks which engine is TRIED
                      first, never a hard requirement. A visible fallback
                      notice (plan §4b) is built below (near the Stop
                      Speaking/Replay controls, Part 7). */}
                  <label className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="min-w-0 flex-1">Use Sarvam AI voices (sends spoken text to a second provider)</span>
                    <Switch
                      checked={ttsEngine === "sarvam"}
                      onCheckedChange={(checked) => setTtsEngine(checked ? "sarvam" : "browser")}
                      disabled={!welcome.speechSupported}
                      className="shrink-0"
                    />
                  </label>
                  {ttsEngine === "sarvam" && <SarvamVoicePicker />}

                  {/* Phase 89 — explicit opt-in wake-word listening,
                      defaults OFF (use-voice-preferences.ts). Status text
                      below is always honest about what is actually
                      happening right now — never claims "listening" while
                      the panel being open (or anything else) has it
                      suspended. Two phrases supported: "Hey Permaweld" and
                      "Wake up Permaweld" (use-wake-word.ts). */}
                  <label className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                    <span className="flex min-w-0 flex-1 items-center gap-1.5">
                      {wakeWord.isListening ? <Mic className="size-3.5 shrink-0 animate-pulse text-success" /> : <MicOff className="size-3.5 shrink-0" />}
                      Wake word (&ldquo;Hey Permaweld&rdquo; / &ldquo;Wake up Permaweld&rdquo;)
                    </span>
                    <Switch checked={wakeWordEnabled} onCheckedChange={setWakeWordEnabled} disabled={!conversation.isSupported} className="shrink-0" />
                  </label>
                  {wakeWordEnabled && (
                    <p className="text-xs text-muted-foreground">
                      {wakeWord.status === "listening"
                        ? '🎙️ Listening for "Hey Permaweld" or "Wake up Permaweld" — say either any time to start a command, even with this window closed. This only works while this browser tab is open and visible — it cannot wake the assistant with the browser closed or the device locked.'
                        : wakeWord.status === "mic-permission-denied"
                          ? "Microphone permission was denied — wake word is paused. Allow microphone access, then re-enable this toggle."
                          : wakeWord.status === "unsupported"
                            ? "Wake word needs microphone support this browser does not have."
                            : "Wake word is paused while this window is open."}
                    </p>
                  )}

                  <VoiceHelp />
                  </div>
                </div>
              </div>
            </ScrollArea>
          )}
    </>
  );

  return (
    <>
      {/* Reference: .fab is display:none while .chat is open — the
          floating trigger is redundant once the panel itself is visible
          (the Dialog, OR the docked-on-dashboard panel below — either way
          the conversation is already on screen). */}
      {!open && !isDockedContext && (
        <VoiceCommandButton state={conversation.recognitionState} onClick={() => setOpen(true)} wakeWordListening={wakeWord.isListening} />
      )}

      {/* MASTER TASK v2, Part B — docked on /dashboard at >=1440px: the
          exact same panel, in a fixed-position aside instead of a Dialog
          overlay (reference: .chat, position:sticky within its own grid
          column at this width — approximated here with fixed positioning
          since this component is mounted once at the layout root, not
          inside the dashboard page's own grid; the dashboard page reserves
          the matching gutter via its own min-[1440px]:pr-[404px]). Never
          rendered at the same time as the Dialog below (isDockedContext
          already implies the Dialog is left closed). */}
      {isDockedContext && (
        <aside
          className="ai-workspace fixed right-6 top-[108px] z-30 flex w-[380px] flex-col overflow-hidden rounded-[26px] border border-border bg-surface shadow-[0_30px_60px_-24px_rgba(20,20,60,0.25),0_4px_14px_rgba(0,0,0,0.05)]"
          style={{ bottom: "24px" }}
          aria-label="Permaweld AI"
        >
          {panelBody}
        </aside>
      )}

      <Dialog open={open && !isDockedContext} onOpenChange={handleOpenChange}>
        <DialogContent variant="panel" className="ai-workspace bg-surface" onOpenAutoFocus={handleOpenAutoFocus}>
          {/* Visually replaced by the header below, but Radix requires a
              real title/description for the dialog's own accessible
              contract — kept, not removed. */}
          <DialogTitle className="sr-only">Ask Permaweld</DialogTitle>
          <DialogDescription className="sr-only">Real navigation and business data only — nothing here is fabricated.</DialogDescription>
          {panelBody}
        </DialogContent>
      </Dialog>
    </>
  );
}

// Generative JARVIS Voice — plan §4a/decision 4. A real, explicit voice
// override per language, with a sample-play button (your explicit
// requirement: "I will pick after listening"). Populated ONLY from the
// browser's own live speechSynthesis.getVoices() — never a fabricated or
// hardcoded voice list, since which voices exist varies by OS/browser.
// Sample playback is a direct, one-off speechSynthesis.speak() call (not
// routed through the shared useSpeechSynthesis()/synthesis.speak() used
// for real answers) so previewing a voice here can never interfere with
// or get cancelled by an in-progress real turn, and vice versa.
const EN_SAMPLE_TEXT = "This is how Permaweld AI will sound in English.";
const HI_SAMPLE_TEXT = "नमस्ते, मैं Permaweld AI हूँ। मैं हिंदी में ऐसे बोलूँगा।";

function useLiveVoices(): SpeechSynthesisVoice[] {
  const [voices, setVoices] = React.useState<SpeechSynthesisVoice[]>(() =>
    typeof window !== "undefined" && "speechSynthesis" in window ? window.speechSynthesis.getVoices() : []
  );
  React.useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    function refresh() {
      setVoices(window.speechSynthesis.getVoices());
    }
    refresh();
    window.speechSynthesis.addEventListener("voiceschanged", refresh);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", refresh);
  }, []);
  return voices;
}

function VoiceLanguagePicker({ lang, label, sampleText, voices }: { lang: "en" | "hi"; label: string; sampleText: string; voices: SpeechSynthesisVoice[] }) {
  const preferredVoiceUriEn = useVoiceStore((s) => s.preferredVoiceUriEn);
  const preferredVoiceUriHi = useVoiceStore((s) => s.preferredVoiceUriHi);
  const setPreferredVoiceUri = useVoiceStore((s) => s.setPreferredVoiceUri);
  const selected = lang === "hi" ? preferredVoiceUriHi : preferredVoiceUriEn;
  const candidates = voices.filter((v) => v.lang.toLowerCase().startsWith(lang));

  function playSample() {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(sampleText);
    const voice = candidates.find((v) => v.voiceURI === selected) ?? candidates[0];
    if (voice) utterance.voice = voice;
    utterance.lang = voice?.lang ?? (lang === "hi" ? "hi-IN" : "en-IN");
    window.speechSynthesis.speak(utterance);
  }

  if (candidates.length === 0) {
    return <p className="text-xs text-muted-foreground">{label}: no {lang === "hi" ? "Hindi" : "English"} voice installed in this browser.</p>;
  }

  // Live-review fix — stacked (label, then select+button on their own
  // row) instead of one crammed row: a real voice name from the
  // browser's own speechSynthesis.getVoices() (e.g. "Microsoft Ravi -
  // English (India)") plus the label and the "Play sample" button never
  // reliably fit on one line at the 380px panel width, even with the
  // select able to shrink — flex-wrap is still kept as a safety net.
  return (
    <div className="space-y-1 text-xs text-muted-foreground">
      <span>{label}</span>
      <div className="flex flex-wrap items-center gap-1.5">
        <select
          value={selected ?? ""}
          onChange={(e) => setPreferredVoiceUri(lang, e.target.value || null)}
          aria-label={`${label} voice`}
          className="h-7 min-w-0 flex-1 rounded-[var(--radius-control)] border border-border bg-surface px-2 text-xs text-foreground"
        >
          <option value="">Auto (best match)</option>
          {candidates.map((v) => (
            <option key={v.voiceURI} value={v.voiceURI}>
              {v.name}
            </option>
          ))}
        </select>
        <Button type="button" size="sm" variant="outline" onClick={playSample} className="shrink-0 px-2 text-xs">
          Play sample
        </Button>
      </div>
    </div>
  );
}

function BrowserVoicePicker() {
  const voices = useLiveVoices();
  return (
    <div className="space-y-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/30 p-2">
      <p className="text-xs font-medium text-foreground">Browser voices</p>
      <VoiceLanguagePicker lang="en" label="English" sampleText={EN_SAMPLE_TEXT} voices={voices} />
      <VoiceLanguagePicker lang="hi" label="Hindi" sampleText={HI_SAMPLE_TEXT} voices={voices} />
    </div>
  );
}

// Voice Phase 4 (master task Part 7) — plan §4b/decision 4's own
// candidate speaker table (real Sarvam bulbul:v4-flash speaker ids, not
// a fabricated list), picked for conversational/customer-service style.
// "Default" (no explicit speaker) lets Sarvam's own built-in default
// speak instead.
const SARVAM_SPEAKERS: Record<"en" | "hi", { id: string; label: string }[]> = {
  hi: [
    { id: "aayan_hi_conversational", label: "Aayan (male, conversational)" },
    { id: "kavya_hi_conversational", label: "Kavya (female, conversational)" },
    { id: "aparna_hi_customer", label: "Aparna (female, customer-service)" },
    { id: "rahul_hi_conversational", label: "Rahul (male, conversational)" },
  ],
  en: [
    { id: "dev_en_conversational", label: "Dev (male, conversational)" },
    { id: "ishita_en_customer", label: "Ishita (female, customer-service)" },
    { id: "simran_en_customer", label: "Simran (female, customer-service)" },
    { id: "roopa_en_conversational", label: "Roopa (female, conversational)" },
  ],
};

// Plan §4b: "the Settings picker plays a short sample before committing
// — Sarvam voices: Phase 3 [this is actually built in Part 7], needs a
// real TTS call to preview." Deliberately a direct synthesizeSpeech() +
// plain Audio() call, same "never routed through the shared
// useSpeechSynthesis()" reasoning VoiceLanguagePicker's own sample-play
// already follows — a preview must never interfere with or get
// cancelled by an in-progress real turn, and vice versa.
function SarvamLanguagePicker({ lang, label, sampleText }: { lang: "en" | "hi"; label: string; sampleText: string }) {
  const sarvamSpeakerEn = useVoiceStore((s) => s.sarvamSpeakerEn);
  const sarvamSpeakerHi = useVoiceStore((s) => s.sarvamSpeakerHi);
  const setSarvamSpeaker = useVoiceStore((s) => s.setSarvamSpeaker);
  const sarvamPace = useVoiceStore((s) => s.sarvamPace);
  const selected = lang === "hi" ? sarvamSpeakerHi : sarvamSpeakerEn;
  const [playing, setPlaying] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function playSample() {
    setError(null);
    setPlaying(true);
    try {
      const result = await synthesizeSpeech({
        text: sampleText,
        languageCode: lang === "hi" ? "hi-IN" : "en-IN",
        speaker: selected,
        pace: sarvamPace,
      });
      if (result.unavailable || !result.audio_base64) {
        setError(
          result.reason === "no_key"
            ? "Sarvam is not configured yet."
            : result.reason === "rate_limited"
              ? "Sarvam is busy — try again shortly."
              : result.reason === "daily_cap"
                ? "Today's Sarvam limit is reached."
                : "Could not reach Sarvam right now."
        );
        return;
      }
      const audio = new Audio(`data:${result.content_type ?? "audio/wav"};base64,${result.audio_base64}`);
      await audio.play();
    } catch {
      setError("Could not reach Sarvam right now.");
    } finally {
      setPlaying(false);
    }
  }

  // Live-review fix — same stacked layout as VoiceLanguagePicker above,
  // and for the same reason (label + select + "Play sample"/"Playing…"
  // never reliably fit on one row at 380px).
  return (
    <div className="space-y-1">
      <div className="space-y-1 text-xs text-muted-foreground">
        <span>{label}</span>
        <div className="flex flex-wrap items-center gap-1.5">
          <select
            value={selected ?? ""}
            onChange={(e) => setSarvamSpeaker(lang, e.target.value || null)}
            aria-label={`${label} Sarvam voice`}
            className="h-7 min-w-0 flex-1 rounded-[var(--radius-control)] border border-border bg-surface px-2 text-xs text-foreground"
          >
            <option value="">Default</option>
            {SARVAM_SPEAKERS[lang].map((s) => (
              <option key={s.id} value={s.id}>
                {s.label}
              </option>
            ))}
          </select>
          <Button type="button" size="sm" variant="outline" onClick={playSample} disabled={playing} className="shrink-0 px-2 text-xs">
            {playing ? "Playing…" : "Play sample"}
          </Button>
        </div>
      </div>
      {error && <p className="text-xs text-danger">{error}</p>}
    </div>
  );
}

function SarvamVoicePicker() {
  const sarvamPace = useVoiceStore((s) => s.sarvamPace);
  const setSarvamPace = useVoiceStore((s) => s.setSarvamPace);
  return (
    <div className="space-y-2 rounded-[var(--radius-control)] border border-border bg-surface-muted/30 p-2">
      <p className="text-xs font-medium text-foreground">Sarvam voices</p>
      <SarvamLanguagePicker lang="en" label="English" sampleText={EN_SAMPLE_TEXT} />
      <SarvamLanguagePicker lang="hi" label="Hindi" sampleText={HI_SAMPLE_TEXT} />
      <label className="flex flex-wrap items-center justify-between gap-3 text-xs text-muted-foreground">
        <span className="shrink-0">Speaking pace</span>
        <input
          type="range"
          min={0.5}
          max={2}
          step={0.1}
          value={sarvamPace}
          onChange={(e) => setSarvamPace(Number(e.target.value))}
          aria-label="Sarvam speaking pace"
          className="h-1.5 w-28 shrink-0 cursor-pointer accent-accent"
        />
      </label>
    </div>
  );
}

function UserBubble({ text }: { text: string }) {
  if (!text) return null;
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-2xl rounded-tr-sm bg-primary px-3 py-2 text-sm font-medium text-primary-foreground">{text}</p>
    </div>
  );
}

// PermaBot analyst mode, 2026-12-13 — this rendered `<p>{text}</p>`, a
// bare text node, which was correct while a voice answer was 2-3 spoken
// sentences. It is not correct now: the owner's instruction is that a
// spoken question shows the SAME full answer on screen as a typed one
// (agent_core/llm/system_prompt.py's VOICE_CHANNEL_NOTE), so this bubble
// receives markdown tables, bullet lists and bold — which a plain text
// node renders as a wall of literal `|` pipes and `**` asterisks.
//
// Found by the Playwright spec, not by a unit test: the sibling
// components/voice/voice-transcript.tsx had already been fixed, and this
// one — the floating dock, which is what a user actually sees for voice
// on every route — had been missed.
//
// AnswerBody is the text panel's OWN renderer (components/chat/
// answer-body.tsx), imported rather than reimplemented, so the two
// surfaces cannot drift. `charts` is optional: only an answered turn
// with a validated chart spec has any, and AnswerCharts re-validates
// each one before rendering.
function AssistantBubble({ text, charts, provenance, children }: { text: string; charts?: unknown; provenance?: AnswerProvenance | null; children?: React.ReactNode }) {
  const hasChart = Array.isArray(charts) && charts.length > 0;
  return (
    <div className="flex items-start gap-2">
      <AssistantAvatar />
      {/* A charted answer gets the full bubble width — 85% of a 380px
          dock is too narrow for an axis plus its tick labels. */}
      <div
        className={`space-y-1.5 rounded-2xl rounded-tl-sm border border-border bg-surface-muted/60 px-3 py-2 ${
          hasChart ? "w-full" : "max-w-[85%]"
        }`}
      >
        <AnswerBody text={text} provenance={provenance} />
        {hasChart && <AnswerCharts charts={charts} />}
        {children}
      </div>
    </div>
  );
}

// Step 4 (adjustment 1) — curated real trigger phrases (each is a literal,
// exact substring already present in a real VOICE_INTENTS entry's own
// `triggers` array — lib/voice/command-intents.ts), so the matcher is
// guaranteed to resolve a tap the same way it would resolve someone
// actually saying it. Role-filtered below via getAvailableVoiceIntents —
// a chip never shows for a role whose real permissions wouldn't allow it.
const CHIP_CANDIDATES: { id: string; phrase: string }[] = [
  { id: "outstanding", phrase: "outstanding kitna hai" },
  { id: "stock", phrase: "stock kitna hai" },
  { id: "tender", phrase: "show tender" },
  { id: "sales_summary", phrase: "sales summary" },
  { id: "quotation_intelligence", phrase: "quotation ka status kya hai" },
];

// MASTER TASK v2, Part D.6 — "natural sentence case (e.g. 'Quotation ka
// status kya hai?')," replacing the old per-word Title Case.
function sentenceCase(phrase: string): string {
  const trimmed = phrase.trim();
  if (!trimmed) return trimmed;
  return trimmed[0].toUpperCase() + trimmed.slice(1);
}
