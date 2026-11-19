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
import { getSarvamStatus } from "@/lib/api/voice-tts";

const MAX_HISTORY = 20;

// JARVIS Phase A (Multilingual Speech Recognition) — which language the
// command/conversation microphone listens in. Deliberately lives HERE,
// in the already-shared Zustand store, not as a second independent
// useState in hooks/use-voice-preferences.ts (where the other voice
// preferences live): that hook is called at more than one point in the
// SAME render tree (directly in voice-assistant.tsx, and again, nested,
// inside useVoiceConversation -> useVoiceCommands), and React's useState
// lazy-initializer only ever runs once per call site, at that instance's
// own mount — a change made through one instance's setter is invisible
// to the other instance's state for the rest of the session (confirmed
// live: the UI showed "Hindi" selected, localStorage held "hi-IN", but
// the actual SpeechRecognition session started with "en-IN" regardless,
// since use-voice-commands.ts's own separate hook instance never saw the
// change). Zustand state is a true single shared store across every
// consumer by construction — the same reason recognitionOwnerId below
// already has to live here rather than in per-instance component state.
// Persisted to the SAME localStorage key a plain useVoicePreferences()
// implementation would have used, read once at module load (this store
// is created once per page load, same timing the hook's lazy
// initializer already had) so the choice still survives a reload.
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
// existing caller of recognitionLanguage (use-voice-recognition.ts,
// use-wake-word.ts) needs zero changes.
//
// STT mapping, per the plan's own audit finding (not yet empirically
// verified live — Phase 1's own live test is the first real check):
// "english" -> en-IN; "hindi" -> hi-IN; "hinglish"/"auto" -> en-IN (en-IN
// tends to romanize code-mixed speech more usably than hi-IN forcing
// Devanagari on English words). "auto" additionally resolves its reply
// language dynamically per-turn in hooks/use-voice-commands.ts, via the
// ALREADY-EXISTING detectSpokenLanguage() (lib/voice/speech-utils.ts) run
// on the recognized transcript — no new detection logic, reused exactly
// as pickVoiceForText() already uses it for TTS voice selection.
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
// new Settings voice picker (components/voice/voice-assistant.tsx)
// populates its options live from the browser's own speechSynthesis.
// getVoices(), never a fabricated list, and lets the user hear a sample
// before committing. Stored by voiceURI (the one stable, unique identifier
// SpeechSynthesisVoice provides — .name is not guaranteed unique) and
// split per language, since a single override cannot sensibly serve both
// (a Hindi voice cannot correctly read English and vice versa). Lives in
// this shared store for the exact same multi-instance reason
// recognitionLanguage/voiceLanguageMode do (hooks/use-speech-synthesis.ts
// is instantiated at a different point in the tree than the Settings UI
// that sets this).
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

// Voice Phase 3 (master task Part 6) — plan §4b/decision 3: Sarvam is
// approved to receive real business text for TTS, but defaults OFF
// ("browser") and only switches on when the user explicitly opts in —
// same "default off until explicit opt-in" posture autoGreetingEnabled/
// wakeWordEnabled already follow in use-voice-preferences.ts, applied
// here to the one setting that sends conversation content to a SECOND
// external vendor. Lives in this shared store for the same multi-
// instance reason recognitionLanguage/voiceLanguageMode do.
export type TtsEngine = "browser" | "sarvam";
// Live-review fix — versioned ("-v2"). A real session had a stale
// "browser" value already sitting under the old key from testing that
// predates item 11's "default to Sarvam once a key is configured" rule —
// applySarvamAvailability's own "only when never explicitly chosen" check
// (below) correctly treated that old value as a real, deliberate choice
// and could never override it, so every welcome/answer kept using the
// browser voice regardless of SARVAM_API_KEY being set. A new key means
// every existing browser starts with no stored choice again — the normal
// "pick Sarvam once a key is configured, respect the user's own choice
// from then on" behavior gets a genuinely clean slate, once.
const TTS_ENGINE_KEY = "permaweld.voice.ttsEngine.v2";
const DEFAULT_TTS_ENGINE: TtsEngine = "browser";

function readStoredTtsEngine(): TtsEngine {
  if (typeof window === "undefined") return DEFAULT_TTS_ENGINE;
  try {
    return window.localStorage.getItem(TTS_ENGINE_KEY) === "sarvam" ? "sarvam" : DEFAULT_TTS_ENGINE;
  } catch {
    return DEFAULT_TTS_ENGINE;
  }
}

// Plan §4b's own candidate speaker table — real Sarvam bulbul:v4-flash
// speaker ids, not a fabricated list. null means "let the backend/Sarvam
// pick its own default speaker for the language."
const SARVAM_SPEAKER_EN_KEY = "permaweld.voice.sarvamSpeakerEn";
const SARVAM_SPEAKER_HI_KEY = "permaweld.voice.sarvamSpeakerHi";
const SARVAM_PACE_KEY = "permaweld.voice.sarvamPace";
const DEFAULT_SARVAM_PACE = 1.0;

function readStoredSarvamSpeaker(key: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

function readStoredSarvamPace(): number {
  if (typeof window === "undefined") return DEFAULT_SARVAM_PACE;
  try {
    const raw = window.localStorage.getItem(SARVAM_PACE_KEY);
    const parsed = raw ? Number.parseFloat(raw) : NaN;
    return Number.isFinite(parsed) && parsed >= 0.5 && parsed <= 2.0 ? parsed : DEFAULT_SARVAM_PACE;
  } catch {
    return DEFAULT_SARVAM_PACE;
  }
}

interface VoiceState {
  assistantOpen: boolean;
  setAssistantOpen: (open: boolean) => void;
  // Live-review fix — lifted out of voice-assistant.tsx's own local
  // per-mount state so hooks/use-voice-dock-state.ts (the single shared
  // "is the JARVIS panel currently docked, reflowing the page" signal)
  // can read it from any component, not just the panel itself. Still
  // ephemeral/session-only, same as assistantOpen — never persisted.
  dockClosed: boolean;
  setDockClosed: (closed: boolean) => void;
  history: VoiceHistoryEntry[];
  addHistoryEntry: (entry: VoiceHistoryEntry) => void;
  clearHistory: () => void;
  // Unify-the-assistant fix — the bridge a caller with NO access to the
  // one lifted useVoiceConversation() instance (voice-assistant.tsx,
  // mounted once at the layout root) uses to run a TYPED question
  // through that exact same handleTranscript() pipeline instead of
  // standing up a second one. submitTextQuestion() opens the panel and
  // records the question; voice-assistant.tsx's own effect is the only
  // place that ever reads pendingTextQuestion, immediately clearing it
  // (never replayed, never left for a later mount to pick up stale).
  // Used by the header bar's "Ask Permaweld AI…" input (previously
  // navigated to /command-deck?ask=, a dead end for every non-md role
  // since that page is md-only) and Command Deck's own ?ask= query param
  // (previously passed straight to a second, duplicate chat panel).
  pendingTextQuestion: string | null;
  submitTextQuestion: (question: string) => void;
  clearPendingTextQuestion: () => void;
  // Command Deck mic-activation fix — a single shared lock preventing two
  // independent useVoiceRecognition() instances (there used to be up to
  // four: the global VoiceAssistant, Command Deck's own
  // useVoiceConversation(), VoiceConversationPanel's separate
  // useVoiceConversation() call, and useWakeWord()'s passive listener —
  // all of them funnel through the same low-level hook, so a lock there
  // covered every caller with this one small addition, never a
  // per-caller change) from ever running a REAL browser SpeechRecognition
  // session at the same time. The unify-the-assistant fix later removed
  // the two duplicate instances on Command Deck entirely rather than
  // just locking around them — only the global VoiceAssistant and
  // useWakeWord()'s passive listener remain, and this lock is kept
  // between exactly those two (a real, ongoing need: the wake-word
  // listener must still yield the mic to a real command/conversation
  // turn). Deliberately NOT a new state-management layer: reuses this
  // exact existing store, the same "small, cohesive, self-contained"
  // convention this file's own top comment already describes.
  recognitionOwnerId: string | null;
  // Returns true if `ownerId` now holds the lock (either it already did,
  // or no one else did and it just acquired it) — false if someone else
  // currently holds it. Never steals a lock another owner is using.
  acquireRecognitionLock: (ownerId: string) => boolean;
  // A no-op unless `ownerId` is the current holder — so a late/stale
  // release from an already-superseded instance can never clear a
  // DIFFERENT instance's active lock.
  releaseRecognitionLock: (ownerId: string) => void;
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
  // Voice Phase 3 (master task Part 6) — see TtsEngine's own comment above.
  ttsEngine: TtsEngine;
  setTtsEngine: (engine: TtsEngine) => void;
  // MASTER TASK v2, item 11 — "make Sarvam the default engine when
  // SARVAM_API_KEY is set (browser stays the automatic fallback)." Only
  // ever moves ttsEngine to "sarvam" when the user has NEVER explicitly
  // chosen an engine (no TTS_ENGINE_KEY in localStorage at all — distinct
  // from an explicit "browser" choice, which this never overrides) and
  // the backend reports a key is actually configured. Re-derives from
  // the LIVE availability check every call rather than freezing a past
  // session's result, so if the key is later removed, a still-unset user
  // simply goes back to seeing "browser" next time this runs — never
  // writes to localStorage itself (that would make this indistinguishable
  // from a real explicit choice on the next load).
  applySarvamAvailability: (available: boolean) => void;
  sarvamSpeakerEn: string | null;
  sarvamSpeakerHi: string | null;
  setSarvamSpeaker: (lang: "en" | "hi", speaker: string | null) => void;
  sarvamPace: number;
  setSarvamPace: (pace: number) => void;
}

export const useVoiceStore = create<VoiceState>((set, get) => ({
  assistantOpen: false,
  setAssistantOpen: (open) => set({ assistantOpen: open }),
  dockClosed: false,
  setDockClosed: (closed) => set({ dockClosed: closed }),
  history: [],
  addHistoryEntry: (entry) => set((s) => ({ history: [entry, ...s.history].slice(0, MAX_HISTORY) })),
  clearHistory: () => set({ history: [] }),
  pendingTextQuestion: null,
  submitTextQuestion: (question) => set({ assistantOpen: true, pendingTextQuestion: question }),
  clearPendingTextQuestion: () => set({ pendingTextQuestion: null }),
  recognitionOwnerId: null,
  acquireRecognitionLock: (ownerId) => {
    const current = get().recognitionOwnerId;
    if (current !== null && current !== ownerId) return false;
    set({ recognitionOwnerId: ownerId });
    return true;
  },
  releaseRecognitionLock: (ownerId) => {
    if (get().recognitionOwnerId === ownerId) set({ recognitionOwnerId: null });
  },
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
  ttsEngine: readStoredTtsEngine(),
  setTtsEngine: (engine) => {
    set({ ttsEngine: engine });
    try {
      window.localStorage.setItem(TTS_ENGINE_KEY, engine);
    } catch {
      // Private browsing / storage disabled — same honest no-throw
      // behavior every other preference write in this codebase already
      // follows; the in-session choice still works, it just won't
      // survive a reload.
    }
  },
  applySarvamAvailability: (available) => {
    if (!available) return;
    let hasExplicitChoice = true;
    try {
      hasExplicitChoice = window.localStorage.getItem(TTS_ENGINE_KEY) !== null;
    } catch {
      // Private browsing / storage disabled — can't tell "never chosen"
      // from "chose browser" here, so the safe, conservative read is to
      // assume a choice exists and leave the current engine alone rather
      // than risk silently overriding a real one.
      hasExplicitChoice = true;
    }
    if (hasExplicitChoice) return;
    // Only ever moves away from the untouched "browser" default — never
    // fights a choice already applied earlier this same session (e.g. by
    // a second call to this action, or by the user flipping the toggle
    // themselves after this ran once).
    if (get().ttsEngine === "browser") set({ ttsEngine: "sarvam" });
  },
  sarvamSpeakerEn: readStoredSarvamSpeaker(SARVAM_SPEAKER_EN_KEY),
  sarvamSpeakerHi: readStoredSarvamSpeaker(SARVAM_SPEAKER_HI_KEY),
  setSarvamSpeaker: (lang, speaker) => {
    const key = lang === "hi" ? "sarvamSpeakerHi" : "sarvamSpeakerEn";
    set({ [key]: speaker } as Partial<VoiceState>);
    try {
      const storageKey = lang === "hi" ? SARVAM_SPEAKER_HI_KEY : SARVAM_SPEAKER_EN_KEY;
      if (speaker) window.localStorage.setItem(storageKey, speaker);
      else window.localStorage.removeItem(storageKey);
    } catch {
      // Private browsing / storage disabled — same honest no-throw
      // behavior every other preference write in this codebase already
      // follows; the in-session choice still works, it just won't
      // survive a reload.
    }
  },
  sarvamPace: readStoredSarvamPace(),
  setSarvamPace: (pace) => {
    const clamped = Math.min(2.0, Math.max(0.5, pace));
    set({ sarvamPace: clamped });
    try {
      window.localStorage.setItem(SARVAM_PACE_KEY, String(clamped));
    } catch {
      // Private browsing / storage disabled — same honest no-throw
      // behavior every other preference write in this codebase already
      // follows; the in-session choice still works, it just won't
      // survive a reload.
    }
  },
}));

// Live-review fix — item 11's own check ("make Sarvam the default engine
// when SARVAM_API_KEY is set") was being started by voice-assistant.tsx's
// mount effect but never AWAITED by anything: VoiceWelcome's own mount
// effect (components/voice/voice-welcome.tsx) calls speakWelcome()
// synchronously in the same effect-firing pass, well before this real
// network round-trip could possibly resolve — so the very first thing a
// session ever speaks (the welcome greeting) always read the stale
// pre-check `ttsEngine` ("browser") regardless of how fast the check
// itself ran. Pulled out here as one shared, deduped (module-scoped
// promise, not per-caller) async function so VoiceWelcome can actually
// `await` it before speaking, while voice-assistant.tsx's own existing
// effect (which only needs the result applied eventually, for whichever
// answer comes after) keeps firing it the same fire-and-forget way as
// before — both calls share the same single in-flight request.
let sarvamAvailabilityCheck: Promise<void> | null = null;
export function ensureSarvamAvailabilityChecked(): Promise<void> {
  if (!sarvamAvailabilityCheck) {
    sarvamAvailabilityCheck = getSarvamStatus()
      .then((status) => {
        useVoiceStore.getState().applySarvamAvailability(status.available);
      })
      .catch(() => {
        // Honest no-op on failure (network error, not authenticated yet,
        // etc.) — the engine simply stays at its already-correct default
        // ("browser", or whatever the user already explicitly chose)
        // rather than guessing. Cleared so a later retry (e.g. the next
        // page load) gets a fresh attempt instead of being stuck on a
        // cached failure forever.
        sarvamAvailabilityCheck = null;
      });
  }
  return sarvamAvailabilityCheck;
}
