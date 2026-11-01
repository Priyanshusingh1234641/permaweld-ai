"use client";
import * as React from "react";
import { DEFAULT_VOICE_RATE, pickVoicePreference, pickVoiceForText, type VoicePreference } from "@/lib/voice/speech-utils";
import { useVoiceStore } from "@/stores/voice-store";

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
  // Generative JARVIS Voice — plan §4a. A real, explicit override from the
  // new Settings voice picker; null means "keep using the auto-pick
  // heuristic", exactly as before this phase. Read directly from the
  // shared store (not useVoicePreferences()) for the same reason
  // recognitionLanguage is — this hook is instantiated at a different
  // point in the tree than the settings UI that sets it.
  const preferredVoiceUriEn = useVoiceStore((s) => s.preferredVoiceUriEn);
  const preferredVoiceUriHi = useVoiceStore((s) => s.preferredVoiceUriHi);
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
      // Generative JARVIS Voice — per-utterance, not per-mount: picks the
      // best honest voice/lang match for THIS specific answer's actual
      // text (Hindi-majority vs. English/Hinglish), re-reading the live
      // voice list fresh each call rather than the one computed at mount.
      // Falls back to the existing stored `preference` when the runtime
      // has no voices yet (e.g. this exact test double's getVoices()
      // returning []), preserving all prior behavior exactly.
      const liveVoices = window.speechSynthesis.getVoices();
      const picked = liveVoices.length > 0 ? pickVoiceForText(liveVoices, text) : preference;
      // Generative JARVIS Voice — plan §4a. A real explicit override wins
      // over the auto-pick heuristic above, but ONLY when the exact voice
      // it names is still actually installed (voiceURI is stable per
      // browser session but not guaranteed to survive an OS voice-pack
      // change) — an override that no longer resolves to a real voice
      // silently falls back to the honest auto-pick, never a crash or a
      // claim that an uninstalled voice is active.
      // `preference` (the no-live-voices fallback) has no `.lang` field —
      // default to "en" there, matching utterance.lang's own existing
      // "en-IN" fallback below for the same case.
      const pickedLang = "lang" in picked ? picked.lang : "en";
      const overrideUri = pickedLang === "hi" ? preferredVoiceUriHi : preferredVoiceUriEn;
      const overrideVoice = overrideUri ? liveVoices.find((v) => v.voiceURI === overrideUri) : undefined;
      const finalVoice = overrideVoice ?? picked.voice;
      if (finalVoice) utterance.voice = finalVoice;
      utterance.lang = finalVoice?.lang ?? "en-IN";
      // Phase 52 Section 11 — "moderate speed" for a clear, professional
      // Indian English business assistant (not the engine's raw default).
      utterance.rate = DEFAULT_VOICE_RATE;
      utterance.onstart = () => setIsSpeaking(true);
      utterance.onend = () => setIsSpeaking(false);
      utterance.onerror = () => setIsSpeaking(false);
      window.speechSynthesis.speak(utterance);
    },
    [isSupported, preference, preferredVoiceUriEn, preferredVoiceUriHi]
  );

  const cancel = React.useCallback(() => {
    if (isSupported) window.speechSynthesis.cancel();
    setIsSpeaking(false);
  }, [isSupported]);

  return { isSupported, preference, speak, cancel, isSpeaking };
}
