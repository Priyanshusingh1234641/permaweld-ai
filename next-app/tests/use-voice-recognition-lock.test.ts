import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor, act } from "@testing-library/react";
import { useVoiceRecognition } from "@/hooks/use-voice-recognition";
import { useVoiceStore } from "@/stores/voice-store";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Mic-activation fix — requirement 4: "Inspect the two independent
// useVoiceCommands() instances. Prevent concurrent SpeechRecognition
// sessions using the smallest reliable change." The app actually has up
// to FOUR independent useVoiceRecognition() instances at once (global
// VoiceAssistant, Command Deck's own useVoiceConversation(), the Voice
// tab's separate useVoiceConversation() call, and useWakeWord()'s
// passive listener) — all funnel through this one shared hook, so these
// tests exercise the lock directly here rather than once per caller.

class FakeSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null = null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null = null;
  onend: (() => void) | null = null;
  static instances: FakeSpeechRecognition[] = [];
  started = false;
  constructor() {
    FakeSpeechRecognition.instances.push(this);
  }
  start() {
    this.started = true;
    this.onstart?.();
  }
  stop() {
    this.started = false;
    this.onend?.();
  }
}

function installFakeSpeechRecognition() {
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
}

beforeEach(() => {
  FakeSpeechRecognition.instances = [];
  useVoiceStore.setState({ recognitionOwnerId: null });
  installFakeSpeechRecognition();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useVoiceRecognition — shared lock prevents two concurrent real sessions", () => {
  it("a second, independent hook instance cannot start a real session while the first is still listening", async () => {
    const { result: first } = renderHook(() => useVoiceRecognition());
    const { result: second } = renderHook(() => useVoiceRecognition());

    act(() => first.current.start());
    await waitFor(() => expect(first.current.status).toBe("listening"));
    expect(FakeSpeechRecognition.instances.length).toBe(1);

    act(() => second.current.start());

    // The second instance never constructs a real recognition object at
    // all (blocked before new SpeechRecognition() is ever called) — the
    // count stays at 1, not 2.
    expect(FakeSpeechRecognition.instances.length).toBe(1);
    await waitFor(() => expect(second.current.status).toBe("error"));
    expect(second.current.errorMessage).toBe("concurrent-session-blocked");
    // The first instance is completely unaffected by the second's
    // blocked attempt — still genuinely listening.
    expect(first.current.status).toBe("listening");
  });

  it("once the first session ends, the lock is released and a later start() succeeds normally", async () => {
    const { result: first } = renderHook(() => useVoiceRecognition());
    const { result: second } = renderHook(() => useVoiceRecognition());

    act(() => first.current.start());
    await waitFor(() => expect(first.current.status).toBe("listening"));

    act(() => first.current.stop()); // fires the fake's onend, which releases the lock
    await waitFor(() => expect(first.current.status).not.toBe("listening"));

    act(() => second.current.start());
    await waitFor(() => expect(second.current.status).toBe("listening"));
    expect(FakeSpeechRecognition.instances.length).toBe(2);
  });

  it("a hook instance that unmounts while listening releases its lock (no stuck lock from an abandoned session)", async () => {
    const { result: first, unmount } = renderHook(() => useVoiceRecognition());
    const { result: second } = renderHook(() => useVoiceRecognition());

    act(() => first.current.start());
    await waitFor(() => expect(first.current.status).toBe("listening"));

    unmount(); // simulates the user navigating away mid-session — no onend guaranteed

    act(() => second.current.start());
    await waitFor(() => expect(second.current.status).toBe("listening"));
  });

  it("the SAME hook instance can re-acquire its own lock across repeated start/stop cycles without ever blocking itself", async () => {
    const { result } = renderHook(() => useVoiceRecognition());

    act(() => result.current.start());
    await waitFor(() => expect(result.current.status).toBe("listening"));
    act(() => result.current.stop());
    await waitFor(() => expect(result.current.status).not.toBe("listening"));

    act(() => result.current.start());
    await waitFor(() => expect(result.current.status).toBe("listening"));
    expect(result.current.errorMessage).not.toBe("concurrent-session-blocked");
  });
});
