"use client";
import * as React from "react";
import { useVoiceStore, type RecognitionLanguage, type VoiceLanguageMode } from "@/stores/voice-store";

// Re-exported for existing callers that import the type from this file
// (e.g. components/voice/voice-assistant.tsx) — the type itself now
// lives in stores/voice-store.ts; see this file's own recognitionLanguage
// comment below for why.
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
// Phase 89 — wake-word listening defaults OFF for the same reason
// autoGreetingEnabled does: passively keeping the microphone active
// without the user having first pressed anything is a bigger surprise
// than either existing toggle, so it gets the same explicit-opt-in
// default this file already established, never a new policy.
const WAKE_WORD_KEY = "permaweld.voice.wakeWordEnabled";
// JARVIS Workspace upgrade — real, native SpeechSynthesisUtterance.volume
// (0–1) is genuinely supported by the existing browser TTS mechanism (see
// hooks/use-speech-synthesis.ts), so this control is real, not decorative.
// Defaults to full volume — same "don't surprise the user with a changed
// default" principle this file already follows for voiceResponseEnabled.
const VOICE_VOLUME_KEY = "permaweld.voice.volume";
const DEFAULT_VOICE_VOLUME = 1;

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

function readVolume(key: string, fallback: number): number {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    if (raw === null) return fallback;
    const parsed = Number(raw);
    return Number.isFinite(parsed) ? Math.min(1, Math.max(0, parsed)) : fallback;
  } catch {
    return fallback;
  }
}

function writeVolume(key: string, value: number): void {
  try {
    window.localStorage.setItem(key, String(Math.min(1, Math.max(0, value))));
  } catch {
    // Private browsing / storage disabled — same honest no-throw behavior
    // as writeBoolean above.
  }
}

export function useVoicePreferences() {
  const [autoGreetingEnabled, setAutoGreetingEnabledState] = React.useState(() => readBoolean(AUTO_GREETING_KEY, false));
  const [voiceResponseEnabled, setVoiceResponseEnabledState] = React.useState(() => readBoolean(VOICE_RESPONSE_KEY, true));
  const [wakeWordEnabled, setWakeWordEnabledState] = React.useState(() => readBoolean(WAKE_WORD_KEY, false));
  const [voiceVolume, setVoiceVolumeState] = React.useState(() => readVolume(VOICE_VOLUME_KEY, DEFAULT_VOICE_VOLUME));
  // JARVIS Phase A — backed by the shared Zustand store (stores/voice-store.ts),
  // NOT a local useState like every other preference above. This hook is
  // called at more than one point in the same render tree (directly in
  // voice-assistant.tsx, and again, nested, inside useVoiceConversation ->
  // useVoiceCommands) — a local useState's lazy initializer only ever runs
  // once per call site, so a change through one instance would be
  // invisible to the other for the rest of the session (confirmed live:
  // the recognition session kept starting in the old language after the
  // UI already showed the new one selected). Zustand state is one true
  // shared value across every consumer by construction, which is exactly
  // what this preference needs the moment the user starts talking right
  // after changing it. See that store's own comment for the full account.
  const recognitionLanguage = useVoiceStore((s) => s.recognitionLanguage);
  const setRecognitionLanguage = useVoiceStore((s) => s.setRecognitionLanguage);
  // Generative JARVIS Voice — same shared-store reasoning as
  // recognitionLanguage above (this hook has multiple simultaneous
  // instances in one render tree).
  const voiceLanguageMode = useVoiceStore((s) => s.voiceLanguageMode);
  const setVoiceLanguageMode = useVoiceStore((s) => s.setVoiceLanguageMode);
  // Voice Phase 3 (master task Part 6) — same shared-store reasoning as
  // recognitionLanguage/voiceLanguageMode above: use-speech-synthesis.ts
  // (which actually plays audio) and voice-assistant.tsx's Settings UI
  // (which sets these) are different hook instances in the same tree.
  const ttsEngine = useVoiceStore((s) => s.ttsEngine);
  const setTtsEngine = useVoiceStore((s) => s.setTtsEngine);
  const sarvamSpeakerEn = useVoiceStore((s) => s.sarvamSpeakerEn);
  const sarvamSpeakerHi = useVoiceStore((s) => s.sarvamSpeakerHi);
  const setSarvamSpeaker = useVoiceStore((s) => s.setSarvamSpeaker);
  const sarvamPace = useVoiceStore((s) => s.sarvamPace);
  const setSarvamPace = useVoiceStore((s) => s.setSarvamPace);

  const setAutoGreetingEnabled = React.useCallback((value: boolean) => {
    setAutoGreetingEnabledState(value);
    writeBoolean(AUTO_GREETING_KEY, value);
  }, []);

  const setVoiceResponseEnabled = React.useCallback((value: boolean) => {
    setVoiceResponseEnabledState(value);
    writeBoolean(VOICE_RESPONSE_KEY, value);
  }, []);

  const setWakeWordEnabled = React.useCallback((value: boolean) => {
    setWakeWordEnabledState(value);
    writeBoolean(WAKE_WORD_KEY, value);
  }, []);

  const setVoiceVolume = React.useCallback((value: number) => {
    const clamped = Math.min(1, Math.max(0, value));
    setVoiceVolumeState(clamped);
    writeVolume(VOICE_VOLUME_KEY, clamped);
  }, []);

  return {
    autoGreetingEnabled,
    setAutoGreetingEnabled,
    voiceResponseEnabled,
    setVoiceResponseEnabled,
    wakeWordEnabled,
    setWakeWordEnabled,
    voiceVolume,
    setVoiceVolume,
    recognitionLanguage,
    setRecognitionLanguage,
    voiceLanguageMode,
    setVoiceLanguageMode,
    ttsEngine,
    setTtsEngine,
    sarvamSpeakerEn,
    sarvamSpeakerHi,
    setSarvamSpeaker,
    sarvamPace,
    setSarvamPace,
  };
}
