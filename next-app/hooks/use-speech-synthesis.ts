"use client";
import * as React from "react";
import { DEFAULT_VOICE_RATE, pickVoicePreference, pickVoiceForText, type VoicePreference } from "@/lib/voice/speech-utils";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";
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
  const { voiceVolume } = useVoicePreferences();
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
  // Voice Phase 2 (streaming) — a FIFO of not-yet-spoken sentences queued
  // via enqueue() below (used for live, sentence-by-sentence TTS as a
  // streamed answer arrives — see hooks/use-voice-commands.ts). A ref,
  // not state: it is only ever read/mutated from the onend callback and
  // enqueue() itself, never needs a re-render, and a ref avoids a stale
  // closure capturing an empty queue from the render that scheduled the
  // current utterance.
  const sentenceQueueRef = React.useRef<string[]>([]);
  // Holds the latest drainQueue below, so speakOne's onFinished callback
  // (and drainQueue's own recursive step) can call "the current
  // drainQueue" indirectly via this ref instead of naming the
  // useCallback-wrapped function directly inside its own definition —
  // ESLint's react-hooks rules flag a useCallback referencing its own
  // name inside its own body as "accessed before declared" (a real
  // static-analysis limitation around recursive callbacks, not a runtime
  // bug); routing through a ref sidesteps it cleanly.
  const drainQueueRef = React.useRef<() => void>(() => {});

  React.useEffect(() => {
    if (!isSupported) return;
    function refresh() {
      const voices = window.speechSynthesis.getVoices();
      if (voices.length > 0) setPreference(pickVoicePreference(voices));
    }
    window.speechSynthesis.addEventListener("voiceschanged", refresh);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", refresh);
  }, [isSupported]);

  // Builds and plays exactly one utterance (the shared mechanics speak()
  // and the sentence-queue drain below both need), WITHOUT touching the
  // queue or calling cancel() itself — those decisions belong to the two
  // callers below, which differ on exactly that point.
  const speakOne = React.useCallback(
    (text: string, onFinished: () => void) => {
      const utterance = new SpeechSynthesisUtterance(text);
      // JARVIS Workspace upgrade — per-utterance, not per-mount: picks the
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
      // JARVIS Workspace upgrade — real, native SpeechSynthesisUtterance
      // volume (0–1), from the user's own persisted preference. Clamped
      // defensively even though the preference setter already clamps it.
      utterance.volume = Math.min(1, Math.max(0, voiceVolume));
      utterance.onstart = () => setIsSpeaking(true);
      utterance.onend = onFinished;
      utterance.onerror = onFinished;
      window.speechSynthesis.speak(utterance);
    },
    [preference, voiceVolume, preferredVoiceUriEn, preferredVoiceUriHi]
  );

  const drainQueue = React.useCallback(() => {
    const next = sentenceQueueRef.current.shift();
    if (next === undefined) {
      setIsSpeaking(false);
      return;
    }
    speakOne(next, () => drainQueueRef.current());
  }, [speakOne]);
  React.useEffect(() => {
    drainQueueRef.current = drainQueue;
  }, [drainQueue]);

  // Voice Phase 2 (streaming) — onFinished is drainQueue, not a plain
  // setIsSpeaking(false): a sentence can legitimately be enqueue()'d
  // WHILE this exact utterance is still playing (e.g. the existing
  // immediate "one moment, checking" ack utterance below a streamed
  // answer's first sentence arriving) — without routing through
  // drainQueue here, that queued sentence would never be picked up, since
  // enqueue() itself only auto-starts draining when speechSynthesis was
  // NOT already speaking at the moment it was called.
  const speak = React.useCallback(
    (text: string) => {
      if (!isSupported || !text.trim()) return;
      sentenceQueueRef.current = []; // a fresh whole-utterance call always replaces any queued streaming sentences
      window.speechSynthesis.cancel(); // never queue/overlap two utterances
      speakOne(text, drainQueue);
    },
    [isSupported, speakOne, drainQueue]
  );

  // Voice Phase 2 (streaming) — appends one sentence to the queue. If
  // nothing is currently playing, starts it immediately; otherwise it
  // plays automatically once every sentence ahead of it has finished.
  // Deliberately does NOT cancel() anything itself (unlike speak() above)
  // — enqueue() is for ADDING to an in-progress streamed answer, never
  // for replacing one; a caller that wants to start a fresh streamed
  // answer over an old one should call cancel() first (see below).
  const enqueue = React.useCallback(
    (text: string) => {
      if (!isSupported || !text.trim()) return;
      const wasEmpty = sentenceQueueRef.current.length === 0 && !window.speechSynthesis.speaking;
      sentenceQueueRef.current.push(text);
      if (wasEmpty) drainQueue();
    },
    [isSupported, drainQueue]
  );

  // Barge-in regression-proofing (plan §6) — the SAME single cancel path
  // every existing barge-in trigger (speak-over, tap-to-stop, panel
  // close) already calls MUST also clear any sentences queued-but-not-
  // yet-played by enqueue() above, or a streamed answer could keep
  // talking sentence-by-sentence after the user has already interrupted
  // it. speechSynthesis.cancel() alone only stops the CURRENTLY playing
  // utterance; without clearing the ref first, that utterance's own
  // onend/onerror (which calls drainQueue()) would immediately start the
  // next queued sentence right after being "stopped."
  const cancel = React.useCallback(() => {
    sentenceQueueRef.current = [];
    if (isSupported) window.speechSynthesis.cancel();
    setIsSpeaking(false);
  }, [isSupported]);

  return { isSupported, preference, speak, enqueue, cancel, isSpeaking };
}
