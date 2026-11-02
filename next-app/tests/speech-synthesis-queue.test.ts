import { beforeEach, describe, expect, it } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useSpeechSynthesis } from "@/hooks/use-speech-synthesis";

// Voice Phase 2 (streaming) — the new sentence-queue playback mechanism
// (enqueue()) and its barge-in interaction (cancel() must also clear any
// not-yet-played queued sentences — plan §6's explicit regression-
// prevention requirement). No real window.speechSynthesis engine, no
// real network call — a controllable fake that mimics the real API
// closely enough to exercise speak()/enqueue()/cancel()'s actual
// sequencing logic (onstart/onend timing, the real `.speaking` getter
// enqueue() itself reads).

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

function installControllableFakeSpeechSynthesis() {
  const spoken: string[] = [];
  let speaking = false;
  let currentOnEnd: (() => void) | null = null;
  (globalThis as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = FakeUtterance;
  const fake = {
    getVoices: () => [] as SpeechSynthesisVoice[],
    get speaking() {
      return speaking;
    },
    speak: (u: FakeUtterance) => {
      spoken.push(u.text);
      speaking = true;
      currentOnEnd = u.onend ?? null;
      u.onstart?.();
      // Deliberately does NOT auto-finish — a test calls finishCurrent()
      // (below) to simulate the utterance naturally ending, so playback
      // timing (queue draining one at a time) is actually exercised
      // rather than collapsing into one synchronous burst.
    },
    cancel: () => {
      speaking = false;
      currentOnEnd = null;
      // Real window.speechSynthesis.cancel() does NOT fire the
      // cancelled utterance's onend — matching that exactly is the
      // whole point of this regression test (cancel() must clear the
      // QUEUE itself, not rely on an onend callback to do it).
    },
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = fake;
  return {
    spoken,
    finishCurrent: () => {
      speaking = false;
      const onEnd = currentOnEnd;
      currentOnEnd = null;
      onEnd?.();
    },
  };
}

describe("useSpeechSynthesis — sentence queue + barge-in (Voice Phase 2)", () => {
  let fake: ReturnType<typeof installControllableFakeSpeechSynthesis>;

  beforeEach(() => {
    // Deliberately never torn down in afterEach — this hook's own
    // "voiceschanged" cleanup effect fires on unmount (which
    // @testing-library/react's auto-cleanup runs for every test), and
    // that cleanup calls window.speechSynthesis.removeEventListener();
    // removing the fake first would make that unmount-time call throw.
    // Each test's own beforeEach already installs a fresh fake, so stale
    // state from a previous test never leaks in.
    fake = installControllableFakeSpeechSynthesis();
  });

  it("speak() plays a single whole utterance exactly as before", () => {
    const { result } = renderHook(() => useSpeechSynthesis());
    act(() => result.current.speak("Hello there."));
    expect(fake.spoken).toEqual(["Hello there."]);
    expect(result.current.isSpeaking).toBe(true);
    act(() => fake.finishCurrent());
    expect(result.current.isSpeaking).toBe(false);
  });

  it("enqueue() plays the first sentence immediately, then each next one automatically as the prior finishes", () => {
    const { result } = renderHook(() => useSpeechSynthesis());

    act(() => result.current.enqueue("Sentence one."));
    expect(fake.spoken).toEqual(["Sentence one."]);

    // Enqueued WHILE the first is still playing — must wait, not interrupt.
    act(() => result.current.enqueue("Sentence two."));
    expect(fake.spoken).toEqual(["Sentence one."]);

    act(() => fake.finishCurrent());
    expect(fake.spoken).toEqual(["Sentence one.", "Sentence two."]);

    act(() => fake.finishCurrent());
    expect(result.current.isSpeaking).toBe(false);
  });

  it("a sentence enqueued while a plain speak() utterance is still playing is picked up once that utterance ends", () => {
    // Regression for the ack-utterance-then-first-streamed-sentence
    // ordering use-voice-commands.ts relies on: speak()'s own onFinished
    // must drain the queue, not just clear isSpeaking, or a sentence
    // enqueued during the ack would be stuck forever.
    const { result } = renderHook(() => useSpeechSynthesis());

    act(() => result.current.speak("One moment, checking."));
    expect(fake.spoken).toEqual(["One moment, checking."]);

    act(() => result.current.enqueue("Here is your answer."));
    expect(fake.spoken).toEqual(["One moment, checking."]); // still queued, not yet spoken

    act(() => fake.finishCurrent()); // the ack utterance ends
    expect(fake.spoken).toEqual(["One moment, checking.", "Here is your answer."]);
  });

  it("cancel() (the barge-in path) clears any sentences queued-but-not-yet-played, not just the current utterance", () => {
    const { result } = renderHook(() => useSpeechSynthesis());

    act(() => result.current.enqueue("First."));
    act(() => result.current.enqueue("Second."));
    act(() => result.current.enqueue("Third."));
    expect(fake.spoken).toEqual(["First."]);

    act(() => result.current.cancel());
    expect(result.current.isSpeaking).toBe(false);

    // Even though the fake's cancel() does not itself fire onend (same
    // as the real API), nothing further is ever spoken — proving the
    // queue was cleared by cancel() itself, not merely waiting to drain
    // once the (never-arriving) onend fires.
    act(() => fake.finishCurrent());
    expect(fake.spoken).toEqual(["First."]);

    // The queue is genuinely empty afterward, not just paused: a fresh
    // enqueue() after cancel() starts immediately rather than appending
    // behind stale entries.
    act(() => result.current.enqueue("Fourth."));
    expect(fake.spoken).toEqual(["First.", "Fourth."]);
  });

  it("a fresh speak() call replaces any in-progress streamed sentence queue", () => {
    const { result } = renderHook(() => useSpeechSynthesis());

    act(() => result.current.enqueue("Streamed one."));
    act(() => result.current.enqueue("Streamed two."));
    expect(fake.spoken).toEqual(["Streamed one."]);

    act(() => result.current.speak("A completely different whole answer."));
    expect(fake.spoken).toEqual(["Streamed one.", "A completely different whole answer."]);

    // "Streamed two." must never play — speak() cleared the queue.
    act(() => fake.finishCurrent());
    expect(fake.spoken).toEqual(["Streamed one.", "A completely different whole answer."]);
  });
});
