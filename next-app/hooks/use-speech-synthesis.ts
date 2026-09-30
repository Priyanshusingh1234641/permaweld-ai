"use client";
import * as React from "react";
import { DEFAULT_VOICE_RATE, pickVoicePreference, type VoicePreference } from "@/lib/voice/speech-utils";

// Smart Features Phase 6 — a thin wrapper over the native
// window.speechSynthesis. The voice list is populated asynchronously by
// the browser (the `voiceschanged` event) — this hook re-reads it when
// that fires so `preference` reflects reality rather than an empty list
// read too early. Never claims an Indian English voice is active unless
// `pickVoicePreference` genuinely found one.
function computeInitialPreference(): VoicePreference {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    return { voice: null, isIndianEnglish: false, label: "Text-to-speech is not available in this browser." };
  }
  const voices = window.speechSynthesis.getVoices();
  return voices.length > 0 ? pickVoicePreference(voices) : { voice: null, isIndianEnglish: false, label: "Checking voices…" };
}

export function useSpeechSynthesis() {
  const isSupported = typeof window !== "undefined" && "speechSynthesis" in window;
  // Lazy initializer: some browsers already have getVoices() populated on
  // first render; this covers that case without needing an effect just to
  // set the initial value. The effect below only ever sets state from
  // inside its event-listener callback (the "voiceschanged" handler),
  // never synchronously in the effect body itself.
  const [preference, setPreference] = React.useState<VoicePreference>(computeInitialPreference);
  // Phase 27 — lets the UI show a distinct "speaking" state instead of
  // leaving the user guessing whether the assistant is still processing or
  // already talking. Set only from the utterance's own onstart/onend/onerror
  // callbacks below — never inferred/guessed from elapsed time.
  const [isSpeaking, setIsSpeaking] = React.useState(false);

  React.useEffect(() => {
    if (!isSupported) return;
    function refresh() {
      const voices = window.speechSynthesis.getVoices();
      if (voices.length > 0) setPreference(pickVoicePreference(voices));
    }
    window.speechSynthesis.addEventListener("voiceschanged", refresh);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", refresh);
  }, [isSupported]);

  const speak = React.useCallback(
    (text: string) => {
      if (!isSupported || !text.trim()) return;
      window.speechSynthesis.cancel(); // never queue/overlap two utterances
      const utterance = new SpeechSynthesisUtterance(text);
      if (preference.voice) utterance.voice = preference.voice;
      utterance.lang = preference.voice?.lang ?? "en-IN";
      // Phase 52 Section 11 — "moderate speed" for a clear, professional
      // Indian English business assistant (not the engine's raw default).
      utterance.rate = DEFAULT_VOICE_RATE;
      utterance.onstart = () => setIsSpeaking(true);
      utterance.onend = () => setIsSpeaking(false);
      utterance.onerror = () => setIsSpeaking(false);
      window.speechSynthesis.speak(utterance);
    },
    [isSupported, preference.voice]
  );

  const cancel = React.useCallback(() => {
    if (isSupported) window.speechSynthesis.cancel();
    setIsSpeaking(false);
  }, [isSupported]);

  return { isSupported, preference, speak, cancel, isSpeaking };
}
