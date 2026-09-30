"use client";
import * as React from "react";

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

  const setAutoGreetingEnabled = React.useCallback((value: boolean) => {
    setAutoGreetingEnabledState(value);
    writeBoolean(AUTO_GREETING_KEY, value);
  }, []);

  const setVoiceResponseEnabled = React.useCallback((value: boolean) => {
    setVoiceResponseEnabledState(value);
    writeBoolean(VOICE_RESPONSE_KEY, value);
  }, []);

  return { autoGreetingEnabled, setAutoGreetingEnabled, voiceResponseEnabled, setVoiceResponseEnabled };
}
