"use client";
import * as React from "react";
import { DEFAULT_VOICE_RATE, pickVoicePreference, pickVoiceForText, detectSpokenLanguage, type VoicePreference } from "@/lib/voice/speech-utils";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";
import { useVoiceStore } from "@/stores/voice-store";
import { synthesizeSpeech } from "@/lib/api/voice-tts";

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
  // Voice Phase 3 (master task Part 6) — plan §4b/decision 3. "browser"
  // (the default) is byte-identical to every pre-Part-6 call; "sarvam"
  // is read directly from the shared store for the same multi-instance
  // reason preferredVoiceUriEn/Hi are above.
  const ttsEngine = useVoiceStore((s) => s.ttsEngine);
  const sarvamSpeakerEn = useVoiceStore((s) => s.sarvamSpeakerEn);
  const sarvamSpeakerHi = useVoiceStore((s) => s.sarvamSpeakerHi);
  const sarvamPace = useVoiceStore((s) => s.sarvamPace);
  // The currently-playing Sarvam <audio> element, if any — tracked so
  // cancel() (every barge-in trigger's one real stop path) can pause and
  // detach it, exactly like it already stops a browser utterance. A ref,
  // not state: purely an imperative handle, never read for rendering.
  const currentAudioRef = React.useRef<HTMLAudioElement | null>(null);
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
  // Voice Phase 4 (master task Part 7) — plan §4b's "auto-fallback to
  // browser TTS, each with a small non-blocking notice." A human-
  // readable reason string whenever speakOneSarvam below falls back,
  // null otherwise; auto-clears itself a few seconds later so a caller
  // never has to remember to dismiss it. Deliberately a single shared
  // value (not a queue/list) — only the MOST RECENT fallback is ever
  // worth showing; a caller that cares about every individual
  // occurrence can still see it happen via speakOneSarvam's own
  // behavior (falling back is never silent to the ANSWER, only to this
  // specific notice's history).
  const [ttsFallbackNotice, setTtsFallbackNotice] = React.useState<string | null>(null);
  const fallbackNoticeTimerRef = React.useRef<ReturnType<typeof setTimeout> | null>(null);
  const reportFallback = React.useCallback((reason: string) => {
    if (fallbackNoticeTimerRef.current) clearTimeout(fallbackNoticeTimerRef.current);
    setTtsFallbackNotice(reason);
    fallbackNoticeTimerRef.current = setTimeout(() => setTtsFallbackNotice(null), 6000);
  }, []);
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
  // Voice Phase 3 (master task Part 6) — see speakOne's own comment
  // below for why this exists: an engine-agnostic "is a speakOne call
  // currently in flight" flag, since window.speechSynthesis.speaking is
  // meaningless while the Sarvam engine is active.
  const busyRef = React.useRef(false);

  React.useEffect(() => {
    if (!isSupported) return;
    function refresh() {
      const voices = window.speechSynthesis.getVoices();
      if (voices.length > 0) setPreference(pickVoicePreference(voices));
    }
    window.speechSynthesis.addEventListener("voiceschanged", refresh);
    return () => window.speechSynthesis.removeEventListener("voiceschanged", refresh);
  }, [isSupported]);

  React.useEffect(() => {
    return () => {
      if (fallbackNoticeTimerRef.current) clearTimeout(fallbackNoticeTimerRef.current);
    };
  }, []);

  // Builds and plays exactly one utterance via the BROWSER engine (the
  // shared mechanics speak() and the sentence-queue drain below both
  // need), WITHOUT touching the queue or calling cancel() itself — those
  // decisions belong to the two callers below, which differ on exactly
  // that point. Voice Phase 3 — renamed from speakOne; speakOne (below)
  // is now the engine-dispatching entry point every other function in
  // this hook actually calls.
  const speakOneBrowser = React.useCallback(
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

  // Voice Phase 3 (master task Part 6) — the Sarvam engine's own
  // speakOne. Same (text, onFinished) contract as speakOneBrowser, so
  // every caller (speak()/drainQueue()) can stay engine-agnostic. ANY
  // failure here (no_key/rate_limited/daily_cap/error from the backend,
  // or a network/transport failure reaching it at all) falls back to
  // speakOneBrowser for this SAME utterance rather than going silent —
  // plan §4b's "auto-fallback to browser TTS, each with a small non-
  // blocking notice" (the notice itself is Part 7 panel-polish scope;
  // the fallback mechanics themselves are not optional and are built
  // here). Never throws — a caller treating this like any other
  // fire-and-forget speakOne call is always safe.
  const speakOneSarvam = React.useCallback(
    async (text: string, onFinished: () => void) => {
      const lang = detectSpokenLanguage(text);
      const languageCode = lang === "hi" ? "hi-IN" : "en-IN";
      const speaker = lang === "hi" ? sarvamSpeakerHi : sarvamSpeakerEn;
      try {
        const result = await synthesizeSpeech({ text, languageCode, speaker, pace: sarvamPace });
        if (result.unavailable || !result.audio_base64) {
          // Plan §4b — "no key configured yet" never needs an alarming
          // notice (it's an expected, unconfigured-feature state, not a
          // failure the user caused or can fix mid-conversation); every
          // other reason gets a real, visible notice.
          if (result.reason !== "no_key") {
            reportFallback(
              result.reason === "rate_limited"
                ? "Sarvam voice is busy right now — using the browser voice instead."
                : result.reason === "daily_cap"
                  ? "Today's Sarvam voice limit is reached — using the browser voice instead."
                  : "Sarvam voice is unavailable right now — using the browser voice instead."
            );
          }
          speakOneBrowser(text, onFinished);
          return;
        }
        const audio = new Audio(`data:${result.content_type ?? "audio/wav"};base64,${result.audio_base64}`);
        audio.volume = Math.min(1, Math.max(0, voiceVolume));
        currentAudioRef.current = audio;
        audio.onplay = () => setIsSpeaking(true);
        const finish = () => {
          if (currentAudioRef.current === audio) currentAudioRef.current = null;
          onFinished();
        };
        audio.onended = finish;
        audio.onerror = finish;
        await audio.play();
      } catch {
        // Covers both a rejected synthesizeSpeech() call (network/auth
        // failure reaching our OWN backend) and a rejected audio.play()
        // (e.g. a browser autoplay restriction) — either way, the
        // answer must still be heard, so it falls back to the browser
        // engine rather than leaving the queue stuck.
        reportFallback("Could not reach Sarvam voice — using the browser voice instead.");
        speakOneBrowser(text, onFinished);
      }
    },
    [sarvamSpeakerEn, sarvamSpeakerHi, sarvamPace, voiceVolume, speakOneBrowser, reportFallback]
  );

  // Voice Phase 3 — the engine-dispatching entry point every other
  // function in this hook calls instead of speakOneBrowser directly.
  // "browser" (the default) is byte-identical to this hook's pre-Part-6
  // behavior; "sarvam" is fire-and-forget here (speakOneSarvam is async
  // but this function's own callers never await it, matching
  // speakOneBrowser's already-synchronous, event-driven contract).
  //
  // Sets busyRef SYNCHRONOUSLY, before either engine actually starts —
  // enqueue()'s own "is something already playing" check (below) reads
  // this instead of window.speechSynthesis.speaking, which Sarvam never
  // touches at all (it would always read false during Sarvam playback,
  // letting enqueue() fire every queued sentence at once instead of one
  // at a time). Cleared only once onFinished actually runs, for either
  // engine, so the two enqueue() calls separated by an await (Sarvam's
  // own synthesizeSpeech() call) can never both see "nothing playing."
  const speakOne = React.useCallback(
    (text: string, onFinished: () => void) => {
      busyRef.current = true;
      const wrappedFinished = () => {
        busyRef.current = false;
        onFinished();
      };
      if (ttsEngine === "sarvam") {
        void speakOneSarvam(text, wrappedFinished);
        return;
      }
      speakOneBrowser(text, wrappedFinished);
    },
    [ttsEngine, speakOneSarvam, speakOneBrowser]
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
  // enqueue() itself only auto-starts draining when nothing was already
  // busy (busyRef, see speakOne's own comment) at the moment it was called.
  const speak = React.useCallback(
    (text: string) => {
      if (!isSupported || !text.trim()) return;
      sentenceQueueRef.current = []; // a fresh whole-utterance call always replaces any queued streaming sentences
      busyRef.current = false;
      // Voice Phase 3 — stop any in-flight SARVAM utterance too, not
      // just the browser engine below — otherwise a fresh speak() call
      // (e.g. the non-streaming fallback path) could overlap with a
      // still-playing Sarvam clip from a moment ago instead of replacing
      // it, exactly the "never queue/overlap two utterances" guarantee
      // this function already makes for the browser engine.
      if (currentAudioRef.current) {
        currentAudioRef.current.onended = null;
        currentAudioRef.current.onerror = null;
        currentAudioRef.current.pause();
        currentAudioRef.current = null;
      }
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
      // busyRef, not window.speechSynthesis.speaking — see speakOne's
      // own comment for why the browser-only flag can't represent "is
      // the Sarvam engine currently playing something."
      const wasEmpty = sentenceQueueRef.current.length === 0 && !busyRef.current;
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
  //
  // Voice Phase 3 — the SAME requirement applies to a currently-playing
  // Sarvam <audio> element: pausing it alone would still fire its own
  // onended handler asynchronously (unlike speechSynthesis.cancel(),
  // which the browser fires synchronously enough that drainQueue's own
  // onend never runs after a cancel) — detaching onended/onerror FIRST,
  // before pause(), is what actually prevents that stale callback from
  // calling drainQueue() and starting the next queued sentence anyway.
  const cancel = React.useCallback(() => {
    sentenceQueueRef.current = [];
    busyRef.current = false;
    if (currentAudioRef.current) {
      currentAudioRef.current.onended = null;
      currentAudioRef.current.onerror = null;
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    if (isSupported) window.speechSynthesis.cancel();
    setIsSpeaking(false);
  }, [isSupported]);

  return { isSupported, preference, speak, enqueue, cancel, isSpeaking, ttsFallbackNotice };
}
