import { beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, act, waitFor } from "@testing-library/react";
import { useSpeechSynthesis } from "@/hooks/use-speech-synthesis";
import { useVoiceStore } from "@/stores/voice-store";
import * as voiceTtsApi from "@/lib/api/voice-tts";
import type { VoiceTtsResult } from "@/lib/api/voice-tts";

// Voice Phase 3 (master task Part 6) — the Sarvam engine path in
// hooks/use-speech-synthesis.ts: successful playback via a real <audio>
// element, fallback to the browser engine on every Sarvam failure mode
// (unavailable:true, a rejected fetch), and barge-in (cancel()) actually
// stopping an in-flight Sarvam utterance — no real network call, no real
// audio playback (jsdom has no audio decoder), both <audio> and
// window.speechSynthesis are controllable fakes.

class FakeUtterance {
  lang = "";
  voice: SpeechSynthesisVoice | null = null;
  rate = 1;
  volume = 1;
  onstart: (() => void) | null = null;
  onend: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public text: string) {}
}

class FakeAudio {
  volume = 1;
  onplay: (() => void) | null = null;
  onended: (() => void) | null = null;
  onerror: (() => void) | null = null;
  paused = false;
  static instances: FakeAudio[] = [];
  constructor(public src: string) {
    FakeAudio.instances.push(this);
  }
  play() {
    this.onplay?.();
    return Promise.resolve();
  }
  pause() {
    this.paused = true;
  }
}

function installFakeEngines() {
  const spoken: string[] = [];
  let speaking = false;
  (globalThis as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = FakeUtterance;
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = {
    getVoices: () => [] as SpeechSynthesisVoice[],
    get speaking() {
      return speaking;
    },
    speak: (u: FakeUtterance) => {
      spoken.push(u.text);
      speaking = true;
      u.onstart?.();
    },
    cancel: () => {
      speaking = false;
    },
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  FakeAudio.instances = [];
  (globalThis as unknown as { Audio: unknown }).Audio = FakeAudio;
  return spoken;
}

describe("useSpeechSynthesis — Sarvam engine (Voice Phase 3)", () => {
  let spoken: string[];

  beforeEach(() => {
    spoken = installFakeEngines();
    useVoiceStore.setState({ ttsEngine: "sarvam", sarvamSpeakerEn: "ishita_en_customer", sarvamSpeakerHi: null, sarvamPace: 1.0 });
    vi.restoreAllMocks();
    // MASTER TASK v2, item 9 — speakOneSarvam now tries the real
    // streaming endpoint FIRST, falling back to this file's own
    // REST+base64 path only when streaming itself is unavailable or
    // fails. Every test below exercises that REST path specifically
    // (unchanged behavior) — mocking the stream to reject here is what
    // routes execution there, same as a genuine "streaming unavailable"
    // condition would in production. The dedicated streaming-success
    // tests later in this file override this per-test instead.
    vi.spyOn(voiceTtsApi, "synthesizeSpeechStream").mockRejectedValue(new Error("stream not mocked for this test"));
  });

  it("plays successfully synthesized Sarvam audio instead of the browser engine", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({
      unavailable: false,
      reason: null,
      audio_base64: "QUJD",
      content_type: "audio/wav",
    } satisfies VoiceTtsResult);

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1));
    expect(FakeAudio.instances[0].src).toBe("data:audio/wav;base64,QUJD");
    expect(spoken).toHaveLength(0); // browser engine never used

    await waitFor(() => expect(result.current.isSpeaking).toBe(true));
    act(() => FakeAudio.instances[0].onended?.());
    expect(result.current.isSpeaking).toBe(false);
  });

  it("sends the detected language's speaker and the stored pace", async () => {
    const spy = vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({
      unavailable: false,
      reason: null,
      audio_base64: "QUJD",
      content_type: "audio/wav",
    });
    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(spy).toHaveBeenCalled());
    expect(spy).toHaveBeenCalledWith(
      expect.objectContaining({ text: "Hello there.", languageCode: "en-IN", speaker: "ishita_en_customer", pace: 1.0 })
    );
  });

  it("falls back to the browser engine when Sarvam reports unavailable", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({
      unavailable: true,
      reason: "no_key",
      audio_base64: null,
      content_type: null,
    });

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(spoken).toEqual(["Hello there."]));
    expect(FakeAudio.instances).toHaveLength(0);
  });

  it("falls back to the browser engine when the synthesizeSpeech call itself rejects", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockRejectedValue(new Error("network down"));

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(spoken).toEqual(["Hello there."]));
  });

  it("barge-in (cancel()) stops an in-flight Sarvam utterance and prevents its onended from draining the queue", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({
      unavailable: false,
      reason: null,
      audio_base64: "QUJD",
      content_type: "audio/wav",
    });

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.enqueue("First sentence."));
    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1));
    act(() => result.current.enqueue("Second sentence.")); // queued behind the first

    act(() => result.current.cancel());
    expect(FakeAudio.instances[0].paused).toBe(true);
    expect(result.current.isSpeaking).toBe(false);

    // Even if the (now-detached) audio element's onended somehow still
    // fired (a stale async callback racing the pause), nothing further
    // should play — cancel() already cleared both the queue and the
    // element's own onended handler.
    act(() => FakeAudio.instances[0].onended?.());
    await new Promise((r) => setTimeout(r, 0));
    expect(FakeAudio.instances).toHaveLength(1); // no second Sarvam call was ever made for "Second sentence."
  });
});

// MASTER TASK v2, item 9 — the real streaming endpoint path. jsdom has no
// MediaSource implementation at all, so MSE_MP3_SUPPORTED is naturally
// false in this environment — these tests exercise the buffered-stream
// fallback player (playViaBufferedStream), which is real, exercised
// production code for any browser without MSE/'audio/mpeg' support, not
// a test-only stub.
function readableStreamOf(chunks: Uint8Array[]): ReadableStream<Uint8Array> {
  let i = 0;
  return new ReadableStream({
    pull(controller) {
      if (i < chunks.length) {
        controller.enqueue(chunks[i++]);
      } else {
        controller.close();
      }
    },
  });
}

describe("useSpeechSynthesis — Sarvam real streaming endpoint (MASTER TASK v2, item 9)", () => {
  let spoken: string[];

  beforeEach(() => {
    spoken = installFakeEngines();
    useVoiceStore.setState({ ttsEngine: "sarvam", sarvamSpeakerEn: "ishita_en_customer", sarvamSpeakerHi: null, sarvamPace: 1.0 });
    vi.restoreAllMocks();
    if (!("createObjectURL" in URL)) {
      (URL as unknown as { createObjectURL: unknown }).createObjectURL = () => "blob:fake-url";
    }
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:fake-url");
  });

  it("plays real streamed audio via the buffered-stream player (no MediaSource in jsdom), never touching the browser engine", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeechStream").mockResolvedValue({
      unavailable: false,
      stream: readableStreamOf([new Uint8Array([1, 2, 3]), new Uint8Array([4, 5])]),
      contentType: "audio/mpeg",
    });

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1));
    expect(FakeAudio.instances[0].src).toBe("blob:fake-url");
    expect(spoken).toHaveLength(0); // browser engine never used

    await waitFor(() => expect(result.current.isSpeaking).toBe(true));
    act(() => FakeAudio.instances[0].onended?.());
    expect(result.current.isSpeaking).toBe(false);
  });

  it("falls straight to the browser engine (not a second REST attempt) when the stream endpoint itself reports unavailable", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeechStream").mockResolvedValue({ unavailable: true, reason: "rate_limited" });
    const restSpy = vi.spyOn(voiceTtsApi, "synthesizeSpeech");

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(spoken).toEqual(["Hello there."]));
    expect(FakeAudio.instances).toHaveLength(0);
    expect(restSpy).not.toHaveBeenCalled(); // same backend gate would just fail the same way again
  });

  it("falls back to the REST+base64 path when the stream connects but playback itself fails", async () => {
    vi.spyOn(voiceTtsApi, "synthesizeSpeechStream").mockResolvedValue({
      unavailable: false,
      // A stream that errors instead of producing bytes — simulates a
      // genuine playback-time failure after the connection succeeded.
      stream: new ReadableStream({
        start(controller) {
          controller.error(new Error("stream broke mid-flight"));
        },
      }),
      contentType: "audio/mpeg",
    });
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({
      unavailable: false,
      reason: null,
      audio_base64: "QUJD",
      content_type: "audio/wav",
    });

    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));

    await waitFor(() => expect(FakeAudio.instances).toHaveLength(1));
    expect(FakeAudio.instances[0].src).toBe("data:audio/wav;base64,QUJD");
    expect(spoken).toHaveLength(0);
  });
});
