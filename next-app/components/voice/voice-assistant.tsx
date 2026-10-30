"use client";
import * as React from "react";
import { Mic, MicOff, RotateCw, Sparkles, Square, Volume2, VolumeX } from "lucide-react";
import { Dialog, DialogContent, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { useVoiceStore } from "@/stores/voice-store";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceConversation } from "@/hooks/use-voice-conversation";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";
import { useVoiceWelcome } from "@/hooks/use-voice-welcome";
import { useWakeWord } from "@/hooks/use-wake-word";
import { AiOrb, deriveOrbState } from "./ai-orb";
import { VoiceCommandButton } from "./voice-command-button";
import { VoiceTranscript } from "./voice-transcript";
import { VoiceFeedback } from "./voice-feedback";
import { VoiceHistory } from "./voice-history";
import { VoiceHelp } from "./voice-help";

// Smart Features Phase 6 (original dialog), Phase 89 (wake word), Global
// JARVIS-style Voice Assistant phase (this rewrite) — mounted once in
// app/(dashboard)/layout.tsx (the same place CommandBar already lives),
// so it is present on every authenticated page without needing to
// navigate to Command Deck.
//
// This phase replaces what used to be TWO independent pipelines living
// inside this one component — this dialog's own useVoiceCommands()
// single-shot instance, PLUS a separately-mounted <VoiceConversationPanel />
// that stood up its OWN, third, independent useVoiceConversation() (and
// therefore its own useVoiceCommands()/useVoiceRecognition()) instance —
// with exactly ONE lifted useVoiceConversation() instance for the whole
// global assistant. That double-pipeline-in-one-dialog was a real,
// evidenced root cause of unreliable behavior: the wake-word handoff
// (below) called this dialog's single-shot startListening() while a
// completely separate instance (the embedded panel's) might still be
// holding the shared recognitionOwnerId lock, or vice-versa, with no
// guarantee either had actually released it yet. One instance here means
// one real recognition session driving the whole global experience, with
// the SAME existing recognition/matching/permission/synthesis pipeline
// (useVoiceConversation -> useVoiceCommands -> useVoiceRecognition /
// useSpeechSynthesis) reused completely unchanged underneath it.
export function VoiceAssistant() {
  const open = useVoiceStore((s) => s.assistantOpen);
  const setOpen = useVoiceStore((s) => s.setAssistantOpen);
  const history = useVoiceStore((s) => s.history);

  const conversation = useVoiceConversation();
  const { voiceResponseEnabled, setVoiceResponseEnabled, wakeWordEnabled, setWakeWordEnabled, voiceVolume, setVoiceVolume } = useVoicePreferences();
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

  // Synchronizes with an external system's real status (the browser's
  // actual recognition state) — a genuine effect, not state derivable
  // from props/state alone, matching the same justification
  // use-voice-conversation.ts's own recognitionStatus effect already
  // documents. The single disable below covers this effect's one
  // unconditional setState call; the linter only flags the first per
  // effect.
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
      // Closing the hologram stops the conversation (mic/speech), but
      // never touches the wakeWordEnabled preference itself — that is a
      // separate, explicit, persisted choice (use-voice-preferences.ts)
      // and closing this overlay must not silently disable it.
      conversation.endConversation();
      setWaking(false);
    }
  }

  // Mic-activation fix (carried forward) — auto-focus the orb's own
  // button the instant the hologram opens, so the primary activation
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
  // whenever the hologram is already open or the single lifted
  // conversation instance is doing anything but sit idle ("stopped").
  // Never a second concurrent SpeechRecognition session: see
  // use-wake-word.ts's own handoff fix for why onWake() is now only ever
  // called once this hook's own recognition has genuinely released the
  // shared lock.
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

  return (
    <>
      <VoiceCommandButton state={conversation.recognitionState} onClick={() => setOpen(true)} wakeWordListening={wakeWord.isListening} />

      <Dialog open={open} onOpenChange={handleOpenChange}>
        <DialogContent className="ai-workspace max-w-lg border-accent/30 bg-surface" onOpenAutoFocus={handleOpenAutoFocus}>
          <DialogTitle className="flex items-center gap-1.5 text-foreground">
            <Sparkles className="size-4 text-accent" /> Ask Permaweld
          </DialogTitle>
          <DialogDescription className="text-muted-foreground">
            Real navigation and business data only — nothing here is fabricated.
          </DialogDescription>

          <div className="space-y-4">
            <div className="flex flex-col items-center gap-3 py-2">
              <AiOrb ref={orbRef} state={orbState} onActivate={conversation.startConversation} />
              {orbState === "waking" && <p className="text-center text-xs text-muted-foreground">Waking up Permaweld…</p>}
              {orbState === "error" && conversation.errorMessage && (
                <p className="text-center text-xs text-danger">{conversation.errorMessage} Click the orb to try again.</p>
              )}
            </div>

            {!conversation.isSupported ? (
              <VoiceTranscript state="unsupported" transcript="" lastResult={null} role={role} />
            ) : (
              <>
                <VoiceTranscript state={conversation.recognitionState} transcript={conversation.transcript} lastResult={conversation.lastResult} role={role} />
                {conversation.lastResult && <VoiceFeedback result={conversation.lastResult} />}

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

                {/* Phase 52 Section 15/17 (carried forward) — reliable stop
                    + replay, always available whenever there is something
                    to stop/replay, independent of whether the mic is
                    currently listening. */}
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
              </>
            )}

            <div className="space-y-2 border-t border-accent/20 pt-3">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-sm font-medium text-foreground">{welcome.message}</p>
                  <p className="text-xs text-muted-foreground">
                    {welcome.speechSupported ? welcome.voicePreferenceLabel : "Text-to-speech is not available in this browser."}
                  </p>
                </div>
                <Button size="sm" variant="outline" onClick={welcome.speakWelcome} disabled={!welcome.speechSupported}>
                  Play Welcome
                </Button>
              </div>

              <label className="flex items-center justify-between text-xs text-muted-foreground">
                <span>Auto-play greeting on login</span>
                <Switch checked={welcome.autoGreetingEnabled} onCheckedChange={welcome.setAutoGreetingEnabled} disabled={!welcome.speechSupported} />
              </label>
              <label className="flex items-center justify-between text-xs text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  {voiceResponseEnabled ? <Volume2 className="size-3.5" /> : <VolumeX className="size-3.5" />}
                  Voice Response (speak answers aloud)
                </span>
                <Switch checked={voiceResponseEnabled} onCheckedChange={setVoiceResponseEnabled} disabled={!welcome.speechSupported} />
              </label>
              {/* JARVIS Workspace upgrade (carried forward) — real control:
                  SpeechSynthesisUtterance.volume is a genuine native
                  property (hooks/use-speech-synthesis.ts applies it on
                  every utterance), so this is not decorative. */}
              <label className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
                <span>Volume</span>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.1}
                  value={voiceVolume}
                  onChange={(e) => setVoiceVolume(Number(e.target.value))}
                  disabled={!welcome.speechSupported || !voiceResponseEnabled}
                  aria-label="Voice response volume"
                  className="h-1.5 w-28 cursor-pointer accent-accent disabled:cursor-not-allowed disabled:opacity-50"
                />
              </label>
              {/* Phase 89 — explicit opt-in wake-word listening, defaults
                  OFF (use-voice-preferences.ts). Status text below is
                  always honest about what is actually happening right
                  now — never claims "listening" while the hologram being
                  open (or anything else) has it suspended. Two phrases
                  supported this phase: "Hey Permaweld" and "Wake up
                  Permaweld" (use-wake-word.ts). */}
              <label className="flex items-center justify-between text-xs text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  {wakeWord.isListening ? <Mic className="size-3.5 animate-pulse text-success" /> : <MicOff className="size-3.5" />}
                  Wake word (&ldquo;Hey Permaweld&rdquo; / &ldquo;Wake up Permaweld&rdquo;)
                </span>
                <Switch checked={wakeWordEnabled} onCheckedChange={setWakeWordEnabled} disabled={!conversation.isSupported} />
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
            </div>

            <VoiceHelp />

            <div className="border-t border-accent/20 pt-3">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Command History (this session)</p>
              <VoiceHistory history={history} />
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
