"use client";
import * as React from "react";
import { useVoiceCommands } from "./use-voice-commands";
import type { ConversationState, VoiceRecognitionState } from "@/types/voice";

// Phase 62 — Continuous Voice Conversation Mode. Composes the EXISTING
// useVoiceCommands() (recognition -> deterministic match / Claude
// fallback -> RBAC check -> speak) as a single black box — zero
// duplication of its matching, permission, or data-fetching logic. This
// hook adds exactly one new thing: a persistent-session state machine
// that keeps calling startListening() again so the user never has to
// click the mic between turns, plus mute/end controls and bounded
// reconnect-on-error recovery. No new agent, no new chat pipeline, no
// new backend call — every turn still goes through the identical
// handleTranscript/finish() path the single-shot assistant already uses.
//
// Barge-in (requirement 4) is NOT implemented by a second, concurrent
// recognition instance — it falls out of two already-combined pieces:
// (a) this hook deliberately keeps the mic live during the "speaking"
// state (see the core effect below), and (b) use-voice-commands.ts's
// handleTranscript now cancels any in-progress speech the INSTANT a new
// result arrives, before processing the new transcript (Phase 62's other
// change, in that file). Together: AI speaking + user talks -> real
// recognition result -> speech stops immediately -> new turn processed.
//
// Transcript/session storage: every turn still flows through
// useVoiceCommands()'s own finish(), which (unchanged, pre-existing
// behavior) records it into the ephemeral, client-only, this-session
// voiceStore history — lost on refresh, never sent to a server. This
// phase deliberately adds NO new, more-durable persistence (no
// localStorage, no backend endpoint) — there is therefore no new
// consent decision to gate, since nothing beyond today's existing,
// already-reviewed ephemeral behavior is being retained. See
// PHASE62_COMPLETION_REPORT.md for the full reasoning; this is a stated,
// deliberate scope boundary, not an oversight.
//
// Raw audio is never stored anywhere, in any mode — the browser's own
// SpeechRecognition/speechSynthesis APIs are used directly; no
// MediaRecorder, no audio blob, no upload exists anywhere in this file.

const RESTART_DEBOUNCE_MS = 300;
const MAX_CONSECUTIVE_ERRORS_BEFORE_RECONNECT = 3;
const RECONNECT_BACKOFF_MS = 1500;
const MAX_RECONNECT_CYCLES = 5;

export interface VoiceConversationApi {
  conversationState: ConversationState;
  isActive: boolean;
  isMuted: boolean;
  isSupported: boolean;
  speechSynthesisSupported: boolean;
  transcript: string;
  lastResult: ReturnType<typeof useVoiceCommands>["lastResult"];
  errorMessage: string | null;
  startConversation: () => void;
  endConversation: () => void;
  toggleMute: () => void;
  // Global JARVIS-style assistant — additive passthroughs of fields the
  // underlying useVoiceCommands() instance already has, so a caller that
  // needs the single-utterance detail (the global hologram overlay's
  // VoiceTranscript, and its explicit Stop Speaking/Replay controls) can
  // use this ONE lifted instance instead of standing up a second,
  // independent useVoiceCommands()/useVoiceRecognition() pipeline just to
  // reach them. Zero new logic — every one of these already existed on
  // the inner `voice` object, just not re-exported before now.
  recognitionState: VoiceRecognitionState;
  isSpeaking: boolean;
  stopSpeaking: () => void;
  replay: () => void;
  // Voice Phase 4 (master task Part 7) — same additive-passthrough
  // reasoning as the fields above; see use-voice-commands.ts's own
  // declaration comments for the full account of each.
  liveDisplayText: string | null;
  ttsFallbackNotice: string | null;
  // Dashboard 3D/motion redesign — additive passthrough of
  // useVoiceCommands()'s own handleTranscript, same reasoning as the
  // other passthroughs above: lets a caller (the restyled VoiceAssistant
  // chat panel's tap-to-run suggestion chips) run a real, already-known
  // trigger phrase through the identical pipeline a spoken command uses.
  handleTranscript: (transcript: string) => Promise<void> | void;
}

export function useVoiceConversation(): VoiceConversationApi {
  const voice = useVoiceCommands();

  const [active, setActive] = React.useState(false);
  const [muted, setMuted] = React.useState(false);
  const [reconnecting, setReconnecting] = React.useState(false);
  const [errorMessage, setErrorMessage] = React.useState<string | null>(null);

  const consecutiveErrorsRef = React.useRef(0);
  const reconnectCyclesRef = React.useRef(0);
  const restartTimerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearRestartTimer = React.useCallback(() => {
    if (restartTimerRef.current) {
      clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
  }, []);

  // Unmount safety: never leave a pending restart timer firing after this
  // component is gone, and never leave the mic/TTS running.
  React.useEffect(() => {
    return () => {
      clearRestartTimer();
      voice.stopListening();
      voice.stopSpeaking();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Reacts to use-voice-commands.ts's recognitionStatus — a genuine
  // effect: it synchronizes this hook's own state/refs with an external
  // system (the browser's SpeechRecognition status, surfaced as a plain
  // value with no callback to hook into instead). Ref reads/writes are
  // correctly placed inside an effect per react-hooks/refs. The single
  // targeted eslint-disable below is for react-hooks/set-state-in-effect
  // on the first setState call in this effect — there is no pure render-
  // time alternative here, since "mic-permission-denied happened" and
  // "N consecutive errors happened" are stateful tallies across multiple
  // renders, not a value derivable from the current props alone; the
  // linter only flags the first such call per effect (verified directly
  // against this project's real eslint output — every later setState
  // call in this same effect body reported the disable as unused).
  React.useEffect(() => {
    if (voice.recognitionStatus === "mic-permission-denied") {
      if (active) {
        // Terminal for this session — retrying a browser permission
        // denial never succeeds on its own and would just loop forever
        // asking a mic that will never answer. Stop cleanly with a
        // clear, honest message instead (requirement: clear UI states).
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setActive(false);
        setErrorMessage("Microphone access was denied. Allow microphone access in your browser, then start the conversation again.");
      }
      return;
    }

    if (voice.recognitionStatus === "error") {
      // Counted toward the bounded reconnect logic — never a silent
      // infinite retry.
      consecutiveErrorsRef.current += 1;
      if (consecutiveErrorsRef.current >= MAX_CONSECUTIVE_ERRORS_BEFORE_RECONNECT && active && !muted && !reconnecting) {
        reconnectCyclesRef.current += 1;
        if (reconnectCyclesRef.current > MAX_RECONNECT_CYCLES) {
          setActive(false);
          setErrorMessage("Lost connection to the microphone after repeated attempts. Please check your microphone and start the conversation again.");
        } else {
          setReconnecting(true);
          consecutiveErrorsRef.current = 0;
        }
      }
      return;
    }

    if (voice.recognitionStatus === "result" || voice.recognitionStatus === "empty") {
      // Reset on genuine evidence the mic is actually working: either a
      // transcript came back, or recognition ran a full session and
      // legitimately timed out on silence (also a sign of a healthy
      // mic — silence during a live conversation is completely normal,
      // never a failure). Deliberately NOT "listening" — that fires the
      // instant every restart attempt begins, success or not, so
      // resetting on it would make a real failure streak unreachable
      // (every retry's own "listening" blip would erase the count
      // before the next error could ever push it past 1).
      consecutiveErrorsRef.current = 0;
      reconnectCyclesRef.current = 0;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voice.recognitionStatus]);

  // The single core continuous-mode rule. Restart listening whenever:
  //  - conversation mode is active and not muted,
  //  - no turn is currently being processed (never interrupt an
  //    in-flight handleTranscript call with a second concurrent one —
  //    barge-in is explicitly scoped to "while AI audio is playing" per
  //    requirement 4, not "while the AI is still thinking"),
  //  - the mic is not ALREADY listening (avoids starting a second,
  //    overlapping SpeechRecognition instance).
  // This one rule produces both "return to listening after speaking"
  // (requirement 3) and "listen WHILE speaking, enabling barge-in"
  // (requirement 4) — recognition is deliberately kept live across the
  // "speaking" state, not only once it ends.
  React.useEffect(() => {
    if (!active || muted || reconnecting) return;
    if (voice.state === "processing") return;
    if (voice.recognitionStatus === "listening") return;
    if (!voice.isSupported) return;

    clearRestartTimer();
    restartTimerRef.current = setTimeout(() => {
      voice.startListening();
    }, RESTART_DEBOUNCE_MS);

    return clearRestartTimer;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, muted, reconnecting, voice.state, voice.recognitionStatus, voice.isSupported]);

  // Reconnect backoff timer — the recognitionStatus effect above is what
  // DECIDES to enter "reconnecting" (too many consecutive real errors);
  // this effect only synchronizes that decision with an external timer,
  // flipping back to "not reconnecting" after a fixed pause so the core
  // listening effect above picks up and retries. A genuine effect: it
  // schedules a setTimeout, and its own setState call is deferred inside
  // that timer's callback, never synchronous in the effect body.
  React.useEffect(() => {
    if (!reconnecting) return;
    const timer = setTimeout(() => {
      setReconnecting(false); // the core listening effect above then restarts listening
    }, RECONNECT_BACKOFF_MS);
    return () => clearTimeout(timer);
  }, [reconnecting]);

  const startConversation = React.useCallback(() => {
    if (!voice.isSupported) {
      setErrorMessage("Voice recognition is not supported in this browser.");
      return;
    }
    setErrorMessage(null);
    consecutiveErrorsRef.current = 0;
    reconnectCyclesRef.current = 0;
    setMuted(false);
    setReconnecting(false);
    setActive(true);
    voice.reset();
  }, [voice]);

  const endConversation = React.useCallback(() => {
    clearRestartTimer();
    setActive(false);
    setMuted(false);
    setReconnecting(false);
    voice.stopListening();
    voice.stopSpeaking();
  }, [voice, clearRestartTimer]);

  const toggleMute = React.useCallback(() => {
    setMuted((wasMuted) => {
      const nowMuted = !wasMuted;
      if (nowMuted) {
        clearRestartTimer();
        voice.stopListening();
      }
      return nowMuted;
    });
  }, [voice, clearRestartTimer]);

  const conversationState: ConversationState = !active
    ? "stopped"
    : reconnecting
      ? "reconnecting"
      : muted
        ? "muted"
        : voice.state === "speaking"
          ? "speaking"
          : voice.state === "processing"
            ? "processing"
            : "listening";

  return {
    conversationState,
    isActive: active,
    isMuted: muted,
    isSupported: voice.isSupported,
    speechSynthesisSupported: voice.speechSynthesisSupported,
    transcript: voice.transcript,
    lastResult: voice.lastResult,
    errorMessage,
    startConversation,
    endConversation,
    toggleMute,
    recognitionState: voice.state,
    isSpeaking: voice.isSpeaking,
    stopSpeaking: voice.stopSpeaking,
    replay: voice.replay,
    liveDisplayText: voice.liveDisplayText,
    ttsFallbackNotice: voice.ttsFallbackNotice,
    handleTranscript: voice.handleTranscript,
  };
}
