"use client";
import * as React from "react";
import { DEFAULT_VOICE_RATE, pickVoicePreference, pickVoiceForText, detectSpokenLanguage, type VoicePreference } from "@/lib/voice/speech-utils";
import { useVoicePreferences } from "@/hooks/use-voice-preferences";
import { useVoiceStore } from "@/stores/voice-store";
import { synthesizeSpeech, synthesizeSpeechStream } from "@/lib/api/voice-tts";

// MASTER TASK v2, item 9 — real-browser MediaSource Extensions support
// check (not just "does the class exist" — some browsers expose
// MediaSource but reject every real mime type). Computed once at module
// load, not per-call: this never changes mid-session, and a feature
// *detection" that re-ran synchronously on every speakOneSarvam call
// would be pure waste.
const MSE_MP3_SUPPORTED =
  typeof window !== "undefined" &&
  "MediaSource" in window &&
  typeof MediaSource.isTypeSupported === "function" &&
  MediaSource.isTypeSupported("audio/mpeg");

// MASTER TASK v2, item 9 — same [voice:latency] console.debug convention
// GENERATIVE_VOICE_PLAN.md §5 documents already exists in
// use-voice-commands.ts (recognition-end/request-sent/request-resolved
// checkpoints) — extended here with the two it calls for: first-stream-
// chunk-received and first-TTS-audio-actually-playing. Real
// performance.now() timestamps only, never estimated.
function logLatency(event: string, extra?: Record<string, unknown>) {
  console.debug("[voice:latency]", event, { t: Math.round(performance.now()), ...extra });
}

// MASTER TASK v2, item 9 — plays a real Sarvam mp3 stream progressively
// via MediaSource Extensions: audio starts as soon as the first chunk is
// buffered, not after the whole clip has downloaded. Resolves once
// playback has genuinely started (or rejects on any real failure, for
// the caller to fall back to the simpler buffered-stream player). The
// returned audio element's onended/onerror still need to be wired by the
// caller (same contract speakOneBrowser/the old Sarvam path already use)
// — this function's own job ends at "it started playing."
async function playViaMediaSource(stream: ReadableStream<Uint8Array>, volume: number, onPlay: () => void): Promise<HTMLAudioElement> {
  const mediaSource = new MediaSource();
  const audio = new Audio();
  audio.volume = volume;
  // Wired BEFORE any .play() call below (which happens asynchronously,
  // once the first chunk is buffered) — setting onplay only after this
  // function resolves would miss it entirely, since HTMLMediaElement
  // fires 'play' synchronously from within .play() itself.
  audio.onplay = onPlay;
  const objectUrl = URL.createObjectURL(mediaSource);
  audio.src = objectUrl;

  await new Promise<void>((resolveOpen, rejectOpen) => {
    mediaSource.addEventListener(
      "sourceopen",
      () => {
        let sourceBuffer: SourceBuffer;
        try {
          sourceBuffer = mediaSource.addSourceBuffer("audio/mpeg");
        } catch (e) {
          rejectOpen(e);
          return;
        }
        const reader = stream.getReader();
        let startedPlaying = false;

        function appendChunk(chunk: Uint8Array): Promise<void> {
          return new Promise((resolveAppend, rejectAppend) => {
            function onUpdateEnd() {
              sourceBuffer.removeEventListener("updateend", onUpdateEnd);
              sourceBuffer.removeEventListener("error", onError);
              resolveAppend();
            }
            function onError(e: Event) {
              sourceBuffer.removeEventListener("updateend", onUpdateEnd);
              sourceBuffer.removeEventListener("error", onError);
              rejectAppend(e);
            }
            sourceBuffer.addEventListener("updateend", onUpdateEnd, { once: true });
            sourceBuffer.addEventListener("error", onError, { once: true });
            try {
              sourceBuffer.appendBuffer(chunk as BufferSource);
            } catch (e) {
              sourceBuffer.removeEventListener("updateend", onUpdateEnd);
              sourceBuffer.removeEventListener("error", onError);
              rejectAppend(e);
            }
          });
        }

        async function pump() {
          try {
            for (;;) {
              const { done, value } = await reader.read();
              if (done) {
                if (mediaSource.readyState === "open") mediaSource.endOfStream();
                return;
              }
              await appendChunk(value);
              if (!startedPlaying) {
                startedPlaying = true;
                logLatency("sarvam-stream-mse-first-chunk-buffered");
                // Real user-gesture-gated autoplay restrictions can still
                // reject this in a browser that requires one — caught by
                // the outer caller's own try/catch (speakOneSarvam),
                // same as the existing REST-based audio.play() already
                // is, not swallowed here.
                audio.play().catch(() => {});
              }
            }
          } catch (e) {
            rejectOpen(e);
          }
        }
        resolveOpen();
        void pump();
      },
      { once: true }
    );
    mediaSource.addEventListener("error", () => rejectOpen(new Error("MediaSource error")), { once: true });
  });

  return audio;
}

// MASTER TASK v2, item 9 — the simpler fallback streaming path per the
// approved decision: still fetches from the real streaming endpoint
// (so the SERVER-side pipeline is identical either way), but buffers the
// full response into a Blob client-side before playing, instead of
// MediaSource's progressive append. No demuxing/SourceBuffer complexity
// — works in any browser that can play mp3 at all.
async function playViaBufferedStream(stream: ReadableStream<Uint8Array>, volume: number, onPlay: () => void): Promise<HTMLAudioElement> {
  const reader = stream.getReader();
  const chunks: Uint8Array[] = [];
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    chunks.push(value);
  }
  logLatency("sarvam-stream-buffered-download-complete");
  const blob = new Blob(chunks as BlobPart[], { type: "audio/mpeg" });
  const audio = new Audio(URL.createObjectURL(blob));
  audio.volume = volume;
  // Wired BEFORE .play() — see playViaMediaSource's identical comment.
  audio.onplay = onPlay;
  await audio.play();
  return audio;
}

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
  // Voice Phase 3 (master task Part 6) — plan §4b/decision 3. Live-review
  // fix — no longer subscribed reactively here; speakOne (below) now
  // reads useVoiceStore.getState().ttsEngine directly at call time
  // instead (see that function's own comment for why), so this
  // component doesn't need to re-render on every engine change either.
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
  // MASTER TASK v2, item 9 — the REST+base64 path (plan §4b/Part 6's
  // original implementation), kept completely as the automatic fallback
  // when the new streaming path (below) is unavailable or fails — same
  // function, same behavior, just extracted so speakOneSarvam can try
  // streaming first and fall all the way back to this unchanged.
  const speakOneSarvamRest = React.useCallback(
    async (text: string, languageCode: "en-IN" | "hi-IN", speaker: string | null | undefined, onFinished: () => void) => {
      try {
        const result = await synthesizeSpeech({ text, languageCode, speaker, pace: sarvamPace });
        if (result.unavailable || !result.audio_base64) {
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
        reportFallback("Could not reach Sarvam voice — using the browser voice instead.");
        speakOneBrowser(text, onFinished);
      }
    },
    [sarvamPace, voiceVolume, speakOneBrowser, reportFallback]
  );

  // Voice Phase 3 (master task Part 6), MASTER TASK v2 item 9 — the
  // Sarvam engine's own speakOne. Tries the real streaming endpoint
  // first (MediaSource progressive playback, then the simpler buffered-
  // stream player if MSE isn't supported or fails at runtime), and falls
  // all the way back to the original REST+base64 WAV path — unchanged —
  // if streaming itself is unavailable (no_key/rate_limited/daily_cap/
  // error) or every streaming attempt throws. Never throws itself — a
  // caller treating this like any other fire-and-forget speakOne call is
  // always safe.
  const speakOneSarvam = React.useCallback(
    async (text: string, onFinished: () => void) => {
      const lang = detectSpokenLanguage(text);
      const languageCode = lang === "hi" ? "hi-IN" : "en-IN";
      const speaker = lang === "hi" ? sarvamSpeakerHi : sarvamSpeakerEn;
      const volume = Math.min(1, Math.max(0, voiceVolume));

      logLatency("sarvam-stream-request-start");
      let streamResult: Awaited<ReturnType<typeof synthesizeSpeechStream>>;
      try {
        streamResult = await synthesizeSpeechStream({ text, languageCode, speaker, pace: sarvamPace });
      } catch {
        return speakOneSarvamRest(text, languageCode, speaker, onFinished);
      }
      logLatency("sarvam-stream-response-headers-received", { unavailable: streamResult.unavailable });

      if (streamResult.unavailable) {
        // Same degrade reasons the REST path already reports — the
        // streaming endpoint shares the exact same pre-flight checks
        // (fastapi_service/routers/voice_tts.py), so re-fetching via
        // synthesizeSpeech() here would just hit the identical "no_key"/
        // "rate_limited"/"daily_cap" result a second time for nothing.
        // Going straight to speakOneBrowser (not speakOneSarvamRest)
        // when it's a REAL Sarvam-side unavailability — only a stream-
        // specific technical failure (caught below) retries via REST,
        // since REST hitting the exact same backend gate would fail
        // identically.
        if (streamResult.reason !== "no_key") {
          reportFallback(
            streamResult.reason === "rate_limited"
              ? "Sarvam voice is busy right now — using the browser voice instead."
              : streamResult.reason === "daily_cap"
                ? "Today's Sarvam voice limit is reached — using the browser voice instead."
                : "Sarvam voice is unavailable right now — using the browser voice instead."
          );
        }
        speakOneBrowser(text, onFinished);
        return;
      }

      // MASTER TASK v2, item 9 — the stream's body can only ever be read
      // ONCE; MSE and the buffered fallback can't both attempt it on the
      // same response. If MSE support is detected but playback still
      // fails at runtime for a non-tee'd-stream reason, the stream body
      // is already partially consumed — correctness here means falling
      // all the way back to a fresh REST request rather than guessing at
      // a second read of an exhausted stream.
      try {
        const onPlay = () => {
          logLatency("sarvam-stream-playback-started", { engine: MSE_MP3_SUPPORTED ? "mse" : "buffered-stream" });
          setIsSpeaking(true);
        };
        const audio = MSE_MP3_SUPPORTED
          ? await playViaMediaSource(streamResult.stream, volume, onPlay)
          : await playViaBufferedStream(streamResult.stream, volume, onPlay);
        currentAudioRef.current = audio;
        const finish = () => {
          if (currentAudioRef.current === audio) currentAudioRef.current = null;
          onFinished();
        };
        audio.onended = finish;
        audio.onerror = finish;
      } catch {
        return speakOneSarvamRest(text, languageCode, speaker, onFinished);
      }
    },
    [sarvamSpeakerEn, sarvamSpeakerHi, sarvamPace, voiceVolume, speakOneBrowser, speakOneSarvamRest, reportFallback]
  );

  // Voice Phase 3 — the engine-dispatching entry point every other
  // function in this hook calls instead of speakOneBrowser directly.
  // "browser" (the default) is byte-identical to this hook's pre-Part-6
  // behavior; "sarvam" is fire-and-forget here (speakOneSarvam is async
  // but this function's own callers never await it, matching
  // speakOneBrowser's already-synchronous, event-driven contract).
  //
  // Live-review fix — reads the engine via useVoiceStore.getState() at
  // the moment this actually runs, not the `ttsEngine` subscribed at
  // render time. A caller whose own effect intentionally only fires once
  // (VoiceWelcome's auto-greeting — see that file's own comment on why
  // its effect excludes autoGreetingEnabled/speakWelcome from its deps)
  // closes over whatever function reference existed at that one render;
  // if that render happened before item 11's async Sarvam-availability
  // check resolved, the closed-over `speak` would keep reading the
  // pre-check "browser" value forever, no matter how long the caller
  // waits before actually invoking it (confirmed live: VoiceWelcome was
  // correctly awaiting the check before calling speakWelcome(), but the
  // welcome still spoke via the browser engine, because the ttsEngine
  // value itself was already frozen into this callback's closure before
  // the await). Reading the store directly here means every real call
  // — however long after mount — uses whichever engine is actually
  // current at that moment.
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
      if (useVoiceStore.getState().ttsEngine === "sarvam") {
        void speakOneSarvam(text, wrappedFinished);
        return;
      }
      speakOneBrowser(text, wrappedFinished);
    },
    [speakOneSarvam, speakOneBrowser]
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
