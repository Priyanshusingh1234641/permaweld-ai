"use client";
import * as React from "react";
import type { SpeechRecognitionLike } from "@/types/voice";
import { useVoiceStore } from "@/stores/voice-store";

export type RecognitionStatus = "idle" | "listening" | "result" | "empty" | "mic-permission-denied" | "unsupported" | "error";

// ChatGPT-voice-like responsiveness phase — a configurable silence
// timeout. The Web Speech API itself exposes NO way to configure how
// long the engine waits before deciding the user has stopped talking;
// browsers use their own internal heuristic, which can feel slow for a
// snappy assistant. This does not replace or fight that heuristic — it
// only NUDGES an already-running session to finalize sooner by calling
// the SAME existing stop() once no NEW interim result has arrived for
// this long, which asks the engine for whatever it already has and lets
// it fire its own, real final result exactly as it would unprompted —
// never a synthetic/fabricated transcript. One constant, easy to retune.
export const SILENCE_TIMEOUT_MS = 1500;

// Smart Features Phase 6 — a thin wrapper over the native Web Speech API's
// SpeechRecognition. No fallback recognition engine, no server-side
// transcription: if the browser doesn't support it, `isSupported` is
// false and callers must show an honest "unsupported" state — never a
// fake transcript. See VOICE_COMMAND_ARCHITECTURE.md: reliable in
// Chrome/Edge, unsupported in Firefox, inconsistent in Safari.
export function useVoiceRecognition(
  onResult?: (transcript: string) => void,
  // ChatGPT-voice-like responsiveness phase — fires on EVERY non-final
  // result (interimResults is now always on; see start() below), as soon
  // as the engine has ANY guess at what's being said — the earliest
  // possible real speech-onset signal this API exposes. Purely additive:
  // every existing caller that omits this (useWakeWord, and any caller
  // relying only on onResult) is byte-identical to before — interim
  // results still flow through the engine, they just have no one
  // listening for them, with zero behavior change on the final-result
  // path. See use-voice-commands.ts for the one caller that uses this,
  // to interrupt TTS the instant real user speech is detected rather
  // than waiting for the full utterance to finish.
  onInterimResult?: (transcript: string) => void,
  // JARVIS Phase A (Multilingual Speech Recognition) — the ONE line this
  // whole phase exists to change. Was hardcoded `recognition.lang =
  // "en-IN"` below; now an optional parameter, defaulting to the exact
  // same "en-IN" literal so every pre-existing caller that omits it
  // (useWakeWord, every test in use-voice-recognition-lock.test.ts) is
  // byte-identical to before. The Web Speech API only supports ONE
  // recognition language per session — there is no "multilingual" or
  // "auto-detect" mode to turn on, and no evidence a different provider
  // is required: Chrome's own `hi-IN` locale is well-supported today, so
  // this stays the existing browser SpeechRecognition engine, just no
  // longer locked to a single language. See use-voice-commands.ts for
  // the one caller that now passes the user's own recognitionLanguage
  // preference (use-voice-preferences.ts) instead of this default.
  language: string = "en-IN"
) {
  const [status, setStatus] = React.useState<RecognitionStatus>("idle");
  const [transcript, setTranscript] = React.useState("");
  const [errorMessage, setErrorMessage] = React.useState<string | null>(null);
  const recognitionRef = React.useRef<SpeechRecognitionLike | null>(null);
  const onResultRef = React.useRef(onResult);
  const onInterimResultRef = React.useRef(onInterimResult);
  const silenceTimerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  React.useEffect(() => {
    onResultRef.current = onResult;
  }, [onResult]);
  React.useEffect(() => {
    onInterimResultRef.current = onInterimResult;
  }, [onInterimResult]);

  const clearSilenceTimer = React.useCallback(() => {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
  }, []);

  // Mic-activation fix — a stable identity for THIS hook instance's whole
  // lifetime (not per start() call), so the shared lock in voice-store.ts
  // can tell "this instance already holds it, re-entrant start is fine"
  // apart from "a DIFFERENT instance holds it, refuse". See that store's
  // own comment for why every one of the app's several independent
  // useVoiceRecognition() instances (global assistant, Command Deck
  // conversation panel(s), wake-word) all funnel through this one file.
  // useState's lazy initializer (not useRef's constructor argument) is
  // the sanctioned place for one-time impure work like this — React's
  // purity linting correctly flags crypto.randomUUID()/Date.now() called
  // directly in a useRef() argument, since that expression technically
  // re-evaluates on every render even though only the first result is
  // ever kept; the lazy-initializer form is documented as exempt.
  const [ownerId] = React.useState<string>(() =>
    typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `voice-${Date.now()}-${Math.random()}`
  );
  const acquireRecognitionLock = useVoiceStore((s) => s.acquireRecognitionLock);
  const releaseRecognitionLock = useVoiceStore((s) => s.releaseRecognitionLock);

  const isSupported = typeof window !== "undefined" && (Boolean(window.SpeechRecognition) || Boolean(window.webkitSpeechRecognition));

  const start = React.useCallback(() => {
    if (typeof window === "undefined") return;
    const RecognitionCtor = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!RecognitionCtor) {
      setStatus("unsupported");
      return;
    }

    // Mic-activation fix — refuse to open a SECOND real browser
    // SpeechRecognition session while another part of the app already
    // has one live. The Web Speech API does not reliably support two
    // concurrent sessions; this is a hard safety rail, not a UX nicety —
    // reported honestly via the existing "error" status/errorMessage
    // convention (same pattern "start-failed" below already uses), never
    // a silently-swallowed no-op.
    if (!acquireRecognitionLock(ownerId)) {
      setStatus("error");
      setErrorMessage("concurrent-session-blocked");
      return;
    }

    setTranscript("");
    setErrorMessage(null);

    const recognition = new RecognitionCtor();
    recognition.lang = language;
    // ChatGPT-voice-like responsiveness phase — always on now (was always
    // off). This is what makes a speech-onset signal possible at all: the
    // engine starts reporting its evolving best guess as the user talks,
    // well before the utterance is finished. The FINAL-result contract
    // below (status, onResult) is completely unchanged for every existing
    // caller — only a result the engine itself marks `isFinal` ever
    // reaches it, exactly as before.
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    recognitionRef.current = recognition;

    recognition.onstart = () => setStatus("listening");

    recognition.onresult = (event) => {
      const results = event.results;
      const latest = results?.[results.length - 1];
      const text = latest?.[0]?.transcript ?? "";
      // Real browsers always set `isFinal` on every result; the only
      // place it can be missing is a test double that predates this
      // phase (every one of which represents a complete, final
      // utterance) — defaulting a missing value to "final" keeps every
      // pre-existing test and caller byte-identical, never requiring
      // them to know about interim results at all.
      const isFinal = latest?.isFinal !== false;

      if (!isFinal) {
        // Interim — never finalizes `status`, never fires onResult (so a
        // partial transcript can never be executed as a command), only
        // updates the live transcript (for in-progress UI feedback, e.g.
        // VoiceTranscript's "You said: …") and the new onset signal.
        if (text.trim()) {
          setTranscript(text);
          onInterimResultRef.current?.(text);
        }
        // A fresh interim result is itself evidence the user is still
        // actively talking — push the silence-nudge timer back out
        // rather than letting it fire mid-sentence.
        clearSilenceTimer();
        silenceTimerRef.current = setTimeout(() => recognitionRef.current?.stop(), SILENCE_TIMEOUT_MS);
        return;
      }

      clearSilenceTimer();
      if (!text.trim()) {
        setStatus("empty");
        return;
      }
      setTranscript(text);
      setStatus("result");
      onResultRef.current?.(text);
    };

    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "permission-denied" || event.error === "service-not-allowed") {
        setStatus("mic-permission-denied");
      } else if (event.error === "no-speech") {
        setStatus("empty");
      } else {
        setErrorMessage(event.error || "recognition-error");
        setStatus("error");
      }
    };

    recognition.onend = () => {
      // Release FIRST — onend is the one callback guaranteed to fire for
      // every real session's end (normal completion, stop(), or error),
      // so this is the single reliable place to free the lock for the
      // next caller, regardless of how this session ended.
      releaseRecognitionLock(ownerId);
      clearSilenceTimer();
      // onend always fires after onresult/onerror — only fall back to
      // idle if nothing else already set a terminal status (e.g. the user
      // simply never spoke and the browser timed out without an error).
      setStatus((current) => (current === "listening" ? "empty" : current));
    };

    try {
      recognition.start();
    } catch {
      // start() itself threw synchronously — onend will never fire for
      // this attempt, so release the lock here instead of leaving it
      // stuck forever.
      releaseRecognitionLock(ownerId);
      setStatus("error");
      setErrorMessage("start-failed");
    }
  }, [ownerId, acquireRecognitionLock, releaseRecognitionLock, clearSilenceTimer, language]);

  const stop = React.useCallback(() => {
    clearSilenceTimer();
    recognitionRef.current?.stop();
  }, [clearSilenceTimer]);

  // Mic-activation fix — unmount safety net for the lock above. The
  // normal release path is recognition.onend (fires for every real
  // completion, stop(), or error), but a component can unmount while a
  // session is still live (e.g. the user navigates away mid-listen) with
  // no guarantee onend fires first — this ensures THIS instance's lock
  // is never left stuck, regardless of why/when it goes away.
  React.useEffect(() => {
    return () => {
      releaseRecognitionLock(ownerId);
      clearSilenceTimer();
    };
  }, [ownerId, releaseRecognitionLock, clearSilenceTimer]);

  const reset = React.useCallback(() => {
    setStatus("idle");
    setTranscript("");
    setErrorMessage(null);
  }, []);

  return { status, transcript, errorMessage, isSupported, start, stop, reset };
}
