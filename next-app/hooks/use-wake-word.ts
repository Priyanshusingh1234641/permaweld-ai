"use client";
import * as React from "react";
import { useVoiceRecognition } from "./use-voice-recognition";
import { useVoiceStore } from "@/stores/voice-store";

// Phase 89 — explicit opt-in wake-word listening. Reuses the EXISTING
// useVoiceRecognition() primitive unchanged (the same thin Web Speech API
// wrapper useVoiceCommands() already uses internally) for a second,
// narrowly-scoped purpose: continuously listen ONLY for a configured wake
// phrase, entirely locally. A transcript that does not contain a wake
// phrase is discarded immediately inside this hook and never surfaces
// anywhere else — never passed to the deterministic matcher, never sent
// to Claude, never written to voiceStore history, never logged. Only a
// genuine match calls the caller's onWake(), which is expected to open
// the EXISTING voice assistant UI and start a normal, visibly-listening
// turn through the unchanged useVoiceCommands()/useVoiceConversation()
// pipeline — this hook never itself decides, fetches, or navigates
// anything, and it is not a second voice engine, just a second, isolated
// use of the one existing browser-API wrapper.
//
// Explicit opt-in (never secretly activates the microphone): `enabled`
// must be driven by a user-controlled preference that defaults OFF (see
// use-voice-preferences.ts's wakeWordEnabled, mirroring that file's own
// pre-existing "default off until explicit opt-in" precedent for
// auto-greeting) — this hook never flips itself on.
//
// Mic-conflict safety: the caller MUST pass `suspended: true` whenever
// anything else might already be using SpeechRecognition (e.g. the main
// voice dialog is open) — this hook never starts listening while
// suspended and immediately stops if it transitions to suspended mid-
// listen, so there is never a second concurrent SpeechRecognition session
// fighting the first for the microphone.
// "Hey Permaweld" and "Wake up Permaweld" are the two active wake phrases
// (Global JARVIS-style Voice Assistant phase — explicit product
// requirement to add the second phrase alongside the first). "hey
// jarvis"/"ok jarvis" were the original placeholder phrases from this
// hook's first implementation and are deliberately no longer recognized —
// see tests/use-wake-word.test.ts's dedicated "retired phrases" coverage
// proving both old phrases are now silently ignored, never partially
// matched.
const WAKE_PHRASES = ["hey permaweld", "wake up permaweld"];
const RESTART_DEBOUNCE_MS = 500;

export type WakeWordStatus = "off" | "listening" | "unsupported" | "mic-permission-denied";

export interface UseWakeWordOptions {
  enabled: boolean;
  suspended: boolean;
  onWake: () => void;
}

export function useWakeWord({ enabled, suspended, onWake }: UseWakeWordOptions) {
  const onWakeRef = React.useRef(onWake);
  React.useEffect(() => {
    onWakeRef.current = onWake;
  }, [onWake]);

  // Set once recognition.stop() exists below; read from inside the
  // stable handleResult callback so a match can stop listening
  // immediately, before handing off to the caller — never a window where
  // this hook's own recognition and the caller's new one could both be
  // live at once.
  const stopRef = React.useRef<() => void>(() => {});

  // A real, recoverable "not supported"/"denied" state, same honesty
  // convention use-voice-recognition.ts itself already follows — never
  // silently pretend wake-word is active when it structurally cannot be.
  const [deniedThisSession, setDeniedThisSession] = React.useState(false);

  // Global JARVIS-style assistant — reliability fix. The browser's real
  // SpeechRecognition.stop() is NOT guaranteed synchronous: onend (which
  // is what actually releases the shared recognitionOwnerId lock in
  // voice-store.ts) can fire some time after stop() is called, not in the
  // same tick. Calling onWake() immediately after requesting stop() (the
  // previous behavior) could hand off to the caller's own
  // startConversation() BEFORE that release happens, making the new
  // session's own first recognition.start() lose the lock race and the
  // hologram silently sit there not listening — the exact "'Hey
  // Permaweld' doesn't reliably activate the assistant" symptom this
  // phase's audit was asked to explain.
  //
  // `recognition.status` is NOT a safe proxy for "the lock was released":
  // use-voice-recognition.ts's own onresult handler already moves status
  // to "result"/"empty" BEFORE this hook's handleResult below even runs,
  // well before the real onend (and therefore the real lock release) has
  // happened — watching status would fire onWake() just as prematurely as
  // the old code did. Watching the shared recognitionOwnerId directly is
  // the actual thing being waited for: the only way it can transition to
  // null right after a match is this hook's OWN onend finally running
  // (nothing else holds it at that moment), so this is a precise signal,
  // not a proxy.
  const awaitingHandoffRef = React.useRef(false);
  const recognitionOwnerId = useVoiceStore((s) => s.recognitionOwnerId);

  const handleResult = React.useCallback((transcript: string) => {
    const normalized = transcript.toLowerCase();
    const matched = WAKE_PHRASES.some((phrase) => normalized.includes(phrase));
    if (!matched) return; // discarded here — never surfaces anywhere else
    awaitingHandoffRef.current = true;
    stopRef.current();
  }, []);

  const recognition = useVoiceRecognition(handleResult);

  React.useEffect(() => {
    stopRef.current = recognition.stop;
  }, [recognition.stop]);

  React.useEffect(() => {
    if (awaitingHandoffRef.current && recognitionOwnerId === null) {
      awaitingHandoffRef.current = false;
      onWakeRef.current();
    }
  }, [recognitionOwnerId]);

  // Mirrors use-voice-conversation.ts's own identical justification: this
  // synchronizes with an external system's status (the browser's real
  // mic-permission state), and "denied this session" is a sticky tally
  // across renders, not a value derivable from the current status alone
  // (recognition.status can move on to other values afterward) — there is
  // no pure render-time alternative here.
  React.useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (recognition.status === "mic-permission-denied") setDeniedThisSession(true);
  }, [recognition.status]);

  const active = enabled && !suspended && !deniedThisSession && recognition.isSupported;

  // Temporary root-cause diagnostics (wake-word reliability investigation)
  // — no transcript/business data, just the boolean gate values and
  // recognition status, so a real-browser session's console can show
  // exactly which gate is blocking activation. Safe to leave: no
  // sensitive data, console.debug only.
  React.useEffect(() => {
    console.debug("[voice:wake-word] gate state", { enabled, suspended, deniedThisSession, isSupported: recognition.isSupported, active, status: recognition.status });
  }, [enabled, suspended, deniedThisSession, recognition.isSupported, active, recognition.status]);

  // The continuous restart loop — mirrors use-voice-conversation.ts's own
  // identical pattern (restart shortly after each result/end, never a
  // second concurrent start while one is already "listening").
  React.useEffect(() => {
    if (!active) return;
    if (recognition.status === "listening") return;
    console.debug("[voice:wake-word] scheduling restart", { inMs: RESTART_DEBOUNCE_MS, status: recognition.status });
    const timer = setTimeout(() => {
      console.debug("[voice:wake-word] calling recognition.start()");
      recognition.start();
    }, RESTART_DEBOUNCE_MS);
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, recognition.status]);

  // Immediate stop the instant this hook is no longer supposed to be
  // listening (disabled, suspended by the caller, or denied) — never
  // relies solely on the restart-loop's own "don't start again" check,
  // since that only prevents a FUTURE start, not an already-in-flight one.
  React.useEffect(() => {
    if (!active) recognition.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active]);

  const status: WakeWordStatus = !enabled
    ? "off"
    : !recognition.isSupported
      ? "unsupported"
      : deniedThisSession
        ? "mic-permission-denied"
        : "listening";

  return { status, isListening: active && recognition.status === "listening" };
}
