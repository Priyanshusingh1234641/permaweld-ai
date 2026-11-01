// Smart Features Phase 6 — voice-specific ephemeral UI state, kept in its
// own small Zustand store rather than added to stores/ui-store.ts: that
// store is generic cross-cutting UI (sidebar, command palette, page
// header) used by many unrelated components, and voice is a cohesive,
// self-contained feature — giving it its own store avoids growing the
// generic one with voice-only fields, while still following the exact
// same "Zustand for lightweight client state" convention that store
// itself documents. History is session-only (in-memory, lost on reload)
// — no backend storage, per the explicit "no unnecessary backend
// storage" instruction.
import { create } from "zustand";
import type { VoiceHistoryEntry } from "@/types/voice";

const MAX_HISTORY = 20;

// Generative JARVIS Voice — the real BCP-47 locale passed to the
// browser's SpeechRecognition `lang` ("en-IN"/"hi-IN" are the only two
// this app uses). Lives in this shared Zustand store (not per-instance
// component state) because more than one hook instance in the same
// render tree needs to see the SAME value — a per-instance useState
// would only ever update the instance that called its own setter.
export type RecognitionLanguage = "en-IN" | "hi-IN";
const RECOGNITION_LANGUAGE_KEY = "permaweld.voice.recognitionLanguage";
const DEFAULT_RECOGNITION_LANGUAGE: RecognitionLanguage = "en-IN";

function readStoredRecognitionLanguage(): RecognitionLanguage {
  if (typeof window === "undefined") return DEFAULT_RECOGNITION_LANGUAGE;
  try {
    return window.localStorage.getItem(RECOGNITION_LANGUAGE_KEY) === "hi-IN" ? "hi-IN" : DEFAULT_RECOGNITION_LANGUAGE;
  } catch {
    return DEFAULT_RECOGNITION_LANGUAGE;
  }
}

// Generative JARVIS Voice — plan §3. The user-facing setting (English /
// Hindi / Hinglish / Auto); `recognitionLanguage` above stays exactly what
// it always was (the real BCP-47 locale passed to the browser's
// SpeechRecognition `lang`, which only ever understands "en-IN"/"hi-IN" —
// there is no such thing as a "hinglish" or "auto" locale at the Web
// Speech API level). setVoiceLanguageMode() below derives the correct
// `recognitionLanguage` as a side effect of setting this, so every
// existing caller of recognitionLanguage (use-voice-recognition.ts)
// needs zero changes.
//
// STT mapping, per the plan's own audit finding: "english" -> en-IN;
// "hindi" -> hi-IN; "hinglish"/"auto" -> en-IN (en-IN tends to romanize
// code-mixed speech more usably than hi-IN forcing Devanagari on English
// words). "auto" additionally resolves its reply language dynamically
// per-turn in hooks/use-voice-commands.ts, via the ALREADY-EXISTING
// detectSpokenLanguage() (lib/voice/speech-utils.ts) run on the
// recognized transcript — no new detection logic, reused exactly as
// pickVoiceForText() already uses it for TTS voice selection.
export type VoiceLanguageMode = "english" | "hindi" | "hinglish" | "auto";
const VOICE_LANGUAGE_MODE_KEY = "permaweld.voice.languageMode";
const DEFAULT_VOICE_LANGUAGE_MODE: VoiceLanguageMode = "auto";
const VOICE_LANGUAGE_MODE_VALUES: readonly VoiceLanguageMode[] = ["english", "hindi", "hinglish", "auto"];

function recognitionLanguageForMode(mode: VoiceLanguageMode): RecognitionLanguage {
  return mode === "hindi" ? "hi-IN" : "en-IN";
}

function readStoredVoiceLanguageMode(): VoiceLanguageMode {
  if (typeof window === "undefined") return DEFAULT_VOICE_LANGUAGE_MODE;
  try {
    const raw = window.localStorage.getItem(VOICE_LANGUAGE_MODE_KEY);
    return (VOICE_LANGUAGE_MODE_VALUES as readonly string[]).includes(raw ?? "") ? (raw as VoiceLanguageMode) : DEFAULT_VOICE_LANGUAGE_MODE;
  } catch {
    return DEFAULT_VOICE_LANGUAGE_MODE;
  }
}

// Generative JARVIS Voice — plan §4a. An explicit, real-voice override for
// whenever the auto-pick heuristic (lib/voice/speech-utils.ts's
// pickBestNamedVoice()) doesn't choose what the user actually wants — the
// Settings voice picker (components/voice/voice-assistant.tsx) populates
// its options live from the browser's own speechSynthesis.getVoices(),
// never a fabricated list, and lets the user hear a sample before
// committing. Stored by voiceURI (the one stable, unique identifier
// SpeechSynthesisVoice provides — .name is not guaranteed unique) and
// split per language, since a single override cannot sensibly serve both
// (a Hindi voice cannot correctly read English and vice versa).
const PREFERRED_VOICE_URI_EN_KEY = "permaweld.voice.preferredVoiceUriEn";
const PREFERRED_VOICE_URI_HI_KEY = "permaweld.voice.preferredVoiceUriHi";

function readStoredVoiceUri(key: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

interface VoiceState {
  assistantOpen: boolean;
  setAssistantOpen: (open: boolean) => void;
  history: VoiceHistoryEntry[];
  addHistoryEntry: (entry: VoiceHistoryEntry) => void;
  clearHistory: () => void;
  recognitionLanguage: RecognitionLanguage;
  setRecognitionLanguage: (language: RecognitionLanguage) => void;
  // Generative JARVIS Voice — see the type's own comment above.
  voiceLanguageMode: VoiceLanguageMode;
  setVoiceLanguageMode: (mode: VoiceLanguageMode) => void;
  // Generative JARVIS Voice — plan §4a. null means "use the auto-pick
  // heuristic", exactly as before this phase.
  preferredVoiceUriEn: string | null;
  preferredVoiceUriHi: string | null;
  setPreferredVoiceUri: (lang: "en" | "hi", voiceURI: string | null) => void;
}

export const useVoiceStore = create<VoiceState>((set) => ({
  assistantOpen: false,
  setAssistantOpen: (open) => set({ assistantOpen: open }),
  history: [],
  addHistoryEntry: (entry) => set((s) => ({ history: [entry, ...s.history].slice(0, MAX_HISTORY) })),
  clearHistory: () => set({ history: [] }),
  recognitionLanguage: readStoredRecognitionLanguage(),
  setRecognitionLanguage: (language) => {
    set({ recognitionLanguage: language });
    try {
      window.localStorage.setItem(RECOGNITION_LANGUAGE_KEY, language);
    } catch {
      // Private browsing / storage disabled — same honest no-throw
      // behavior every other preference write in this codebase already
      // follows; the in-session choice still works, it just won't
      // survive a reload.
    }
  },
  voiceLanguageMode: readStoredVoiceLanguageMode(),
  setVoiceLanguageMode: (mode) => {
    // Also updates recognitionLanguage (same store, one set() call) so
    // every existing recognitionLanguage consumer picks up the right STT
    // locale with zero changes of their own — see this type's own
    // comment above for the real mapping and why "hinglish"/"auto" both
    // resolve to en-IN for the microphone specifically.
    set({ voiceLanguageMode: mode, recognitionLanguage: recognitionLanguageForMode(mode) });
    try {
      window.localStorage.setItem(VOICE_LANGUAGE_MODE_KEY, mode);
      window.localStorage.setItem(RECOGNITION_LANGUAGE_KEY, recognitionLanguageForMode(mode));
    } catch {
      // Private browsing / storage disabled — same honest no-throw
      // behavior every other preference write in this codebase already
      // follows; the in-session choice still works, it just won't
      // survive a reload.
    }
  },
  preferredVoiceUriEn: readStoredVoiceUri(PREFERRED_VOICE_URI_EN_KEY),
  preferredVoiceUriHi: readStoredVoiceUri(PREFERRED_VOICE_URI_HI_KEY),
  setPreferredVoiceUri: (lang, voiceURI) => {
    const key = lang === "hi" ? "preferredVoiceUriHi" : "preferredVoiceUriEn";
    set({ [key]: voiceURI } as Partial<VoiceState>);
    try {
      const storageKey = lang === "hi" ? PREFERRED_VOICE_URI_HI_KEY : PREFERRED_VOICE_URI_EN_KEY;
      if (voiceURI) window.localStorage.setItem(storageKey, voiceURI);
      else window.localStorage.removeItem(storageKey);
    } catch {
      // Private browsing / storage disabled — same honest no-throw
      // behavior every other preference write in this codebase already
      // follows; the in-session choice still works, it just won't
      // survive a reload.
    }
  },
}));
