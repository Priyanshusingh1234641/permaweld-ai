"use client";
import * as React from "react";
import type { SpeechRecognitionLike } from "@/types/voice";

export type RecognitionStatus = "idle" | "listening" | "result" | "empty" | "mic-permission-denied" | "unsupported" | "error";

// Smart Features Phase 6 — a thin wrapper over the native Web Speech API's
// SpeechRecognition. No fallback recognition engine, no server-side
// transcription: if the browser doesn't support it, `isSupported` is
// false and callers must show an honest "unsupported" state — never a
// fake transcript. See VOICE_COMMAND_ARCHITECTURE.md: reliable in
// Chrome/Edge, unsupported in Firefox, inconsistent in Safari.
export function useVoiceRecognition(
  onResult?: (transcript: string) => void,
  // Generative JARVIS Voice — the Web Speech API only supports ONE
  // recognition language per session; this optional parameter lets a
  // caller (use-voice-commands.ts, via the user's own recognitionLanguage
  // preference in stores/voice-store.ts) pass a real BCP-47 locale
  // ("en-IN" or "hi-IN") instead of this hook being permanently locked to
  // "en-IN". Defaults to the exact same "en-IN" literal so every caller
  // that omits it is byte-identical to before.
  language: string = "en-IN"
) {
  const [status, setStatus] = React.useState<RecognitionStatus>("idle");
  const [transcript, setTranscript] = React.useState("");
  const [errorMessage, setErrorMessage] = React.useState<string | null>(null);
  const recognitionRef = React.useRef<SpeechRecognitionLike | null>(null);
  const onResultRef = React.useRef(onResult);
  React.useEffect(() => {
    onResultRef.current = onResult;
  }, [onResult]);

  const isSupported = typeof window !== "undefined" && (Boolean(window.SpeechRecognition) || Boolean(window.webkitSpeechRecognition));

  const start = React.useCallback(() => {
    if (typeof window === "undefined") return;
    const RecognitionCtor = window.SpeechRecognition ?? window.webkitSpeechRecognition;
    if (!RecognitionCtor) {
      setStatus("unsupported");
      return;
    }

    setTranscript("");
    setErrorMessage(null);

    const recognition = new RecognitionCtor();
    recognition.lang = language;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognitionRef.current = recognition;

    recognition.onstart = () => setStatus("listening");

    recognition.onresult = (event) => {
      const text = event.results?.[0]?.[0]?.transcript ?? "";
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
      // onend always fires after onresult/onerror — only fall back to
      // idle if nothing else already set a terminal status (e.g. the user
      // simply never spoke and the browser timed out without an error).
      setStatus((current) => (current === "listening" ? "empty" : current));
    };

    try {
      recognition.start();
    } catch {
      setStatus("error");
      setErrorMessage("start-failed");
    }
  }, [language]);

  const stop = React.useCallback(() => {
    recognitionRef.current?.stop();
  }, []);

  const reset = React.useCallback(() => {
    setStatus("idle");
    setTranscript("");
    setErrorMessage(null);
  }, []);

  return { status, transcript, errorMessage, isSupported, start, stop, reset };
}
