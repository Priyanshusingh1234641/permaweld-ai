"use client";
import * as React from "react";
import { useVoiceStore, type RecognitionLanguage, type VoiceLanguageMode } from "@/stores/voice-store";

// Re-exported for existing callers that import the type from this file
// (e.g. components/voice/voice-assistant.tsx) — the type itself lives in
// stores/voice-store.ts.
export type { RecognitionLanguage, VoiceLanguageMode };

// Smart Features Phase 6 — per-browser, persistent voice preferences.
// localStorage (not a backend setting): this is a personal UI preference,
// not shared business state, matching how this codebase already treats
// this class of preference elsewhere.
//
// Two independent toggles, deliberately different defaults:
// - autoGreetingEnabled defaults OFF — an unprompted audio greeting the
//   moment a page loads is a surprise the user did not ask for, per the
//   original Phase 0 audit's "default off until explicit opt-in" finding.
// - voiceResponseEnabled defaults ON — this only ever speaks in direct
//   response to the user explicitly pressing the microphone button and
//   asking a question, which is not a surprise; muting the core feature's
//   own spoken answer by default would be a worse experience for no
//   safety benefit.
const AUTO_GREETING_KEY = "permaweld.voice.autoGreetingEnabled";
const VOICE_RESPONSE_KEY = "permaweld.voice.responseEnabled";

function readBoolean(key: string, fallback: boolean): boolean {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    return raw === null ? fallback : raw === "true";
  } catch {
    return fallback;
  }
}

function writeBoolean(key: string, value: boolean): void {
  try {
    window.localStorage.setItem(key, String(value));
  } catch {
    // Private browsing / storage disabled — the toggle still works for
    // this render, it just won't persist. Never throw.
  }
}

export function useVoicePreferences() {
  const [autoGreetingEnabled, setAutoGreetingEnabledState] = React.useState(() => readBoolean(AUTO_GREETING_KEY, false));
  const [voiceResponseEnabled, setVoiceResponseEnabledState] = React.useState(() => readBoolean(VOICE_RESPONSE_KEY, true));
  // Backed by the shared Zustand store (stores/voice-store.ts), NOT a
  // local useState like the two toggles above. This hook is called at
  // more than one point in the same render tree (directly in
  // voice-assistant.tsx, and again, nested, inside useVoiceConversation ->
  // useVoiceCommands) — a local useState's lazy initializer only ever
  // runs once per call site, so a change through one instance would be
  // invisible to the other for the rest of the session. Zustand state is
  // one true shared value across every consumer by construction, which
  // is exactly what this preference needs the moment the user starts
  // talking right after changing it. See that store's own comment for
  // the full account.
  const recognitionLanguage = useVoiceStore((s) => s.recognitionLanguage);
  const setRecognitionLanguage = useVoiceStore((s) => s.setRecognitionLanguage);
  // Generative JARVIS Voice — same shared-store reasoning as
  // recognitionLanguage above (this hook has multiple simultaneous
  // instances in one render tree).
  const voiceLanguageMode = useVoiceStore((s) => s.voiceLanguageMode);
  const setVoiceLanguageMode = useVoiceStore((s) => s.setVoiceLanguageMode);

  const setAutoGreetingEnabled = React.useCallback((value: boolean) => {
    setAutoGreetingEnabledState(value);
    writeBoolean(AUTO_GREETING_KEY, value);
  }, []);

  const setVoiceResponseEnabled = React.useCallback((value: boolean) => {
    setVoiceResponseEnabledState(value);
    writeBoolean(VOICE_RESPONSE_KEY, value);
  }, []);

  return {
    autoGreetingEnabled,
    setAutoGreetingEnabled,
    voiceResponseEnabled,
    setVoiceResponseEnabled,
    recognitionLanguage,
    setRecognitionLanguage,
    voiceLanguageMode,
    setVoiceLanguageMode,
  };
}
