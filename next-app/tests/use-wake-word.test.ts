import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { renderHook, waitFor, act } from "@testing-library/react";
import { useWakeWord } from "@/hooks/use-wake-word";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Phase 89 — wake-word listening. Every test here proves the SAFETY
// properties explicitly required: never starts the microphone unless
// `enabled` is true AND `suspended` is false (explicit opt-in, never a
// secret activation), a non-matching transcript never reaches onWake(),
// and a match stops this hook's own recognition before calling onWake()
// so no two SpeechRecognition sessions are ever concurrently live.

class FakeSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null = null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null = null;
  onend: (() => void) | null = null;
  static instances: FakeSpeechRecognition[] = [];
  static startCount = 0;
  started = false;

  constructor() {
    FakeSpeechRecognition.instances.push(this);
  }
  start() {
    this.started = true;
    FakeSpeechRecognition.startCount += 1;
    this.onstart?.();
  }
  stop() {
    this.started = false;
    this.onend?.();
  }
  speak(transcript: string) {
    this.onresult?.({ results: [[{ transcript }]] });
  }
  static get last(): FakeSpeechRecognition | null {
    return FakeSpeechRecognition.instances[FakeSpeechRecognition.instances.length - 1] ?? null;
  }
}

function installFakeSpeechRecognition() {
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
}

beforeEach(() => {
  FakeSpeechRecognition.instances = [];
  FakeSpeechRecognition.startCount = 0;
  installFakeSpeechRecognition();
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("useWakeWord — explicit opt-in, never secretly activates the microphone", () => {
  it("never starts listening while disabled (enabled: false)", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: false, suspended: false, onWake }));

    await new Promise((r) => setTimeout(r, 600));
    expect(FakeSpeechRecognition.startCount).toBe(0);
  });

  it("never starts listening while suspended, even if enabled", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: true, onWake }));

    await new Promise((r) => setTimeout(r, 600));
    expect(FakeSpeechRecognition.startCount).toBe(0);
  });

  it("starts listening once enabled and not suspended", async () => {
    const onWake = vi.fn();
    const { result } = renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.startCount).toBeGreaterThan(0));
    await waitFor(() => expect(result.current.status).toBe("listening"));
  });

  it("reports status 'off' when disabled", () => {
    const { result } = renderHook(() => useWakeWord({ enabled: false, suspended: false, onWake: vi.fn() }));
    expect(result.current.status).toBe("off");
  });
});

describe("useWakeWord — wake-phrase matching", () => {
  it("a transcript containing the wake phrase ('hey permaweld') calls onWake()", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("hey permaweld"));

    expect(onWake).toHaveBeenCalledTimes(1);
  });

  it("matches case-insensitively and with surrounding words", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("Hey PERMAWELD please"));

    expect(onWake).toHaveBeenCalledTimes(1);
  });

  it("a transcript WITHOUT the wake phrase never calls onWake() and is discarded", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("what is the weather today"));

    expect(onWake).not.toHaveBeenCalled();
  });

  // Global JARVIS-style Voice Assistant phase — "Wake up Permaweld" added
  // as a second supported wake phrase, alongside "Hey Permaweld" (never
  // replacing it — both tests above still pass unchanged).
  it("a transcript containing the second wake phrase ('wake up permaweld') calls onWake()", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("wake up permaweld"));

    expect(onWake).toHaveBeenCalledTimes(1);
  });

  it("matches the second wake phrase case-insensitively and with surrounding words", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("WAKE UP permaweld please"));

    expect(onWake).toHaveBeenCalledTimes(1);
  });

  it("stops its own recognition the instant a match is found — never two concurrent sessions", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    const instance = FakeSpeechRecognition.last!;
    act(() => instance.speak("hey permaweld"));

    expect(instance.started).toBe(false);
  });
});

// "Hey Permaweld" is now the ONLY active wake phrase — "hey jarvis" and
// "ok jarvis" were the original placeholder phrases and must no longer
// trigger activation at all, not even partially (e.g. a transcript that
// happens to also contain "permaweld" elsewhere must not accidentally
// pass because of the retired phrase's presence).
describe("useWakeWord — retired phrases ('hey jarvis' / 'ok jarvis') no longer trigger", () => {
  it("'hey jarvis' alone no longer calls onWake()", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("hey jarvis"));

    expect(onWake).not.toHaveBeenCalled();
  });

  it("'ok jarvis' alone no longer calls onWake()", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("ok jarvis"));

    expect(onWake).not.toHaveBeenCalled();
  });

  it("'hey jarvis' with surrounding words still does not trigger, case-insensitively", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.speak("Hey JARVIS please"));

    expect(onWake).not.toHaveBeenCalled();
  });

  it("a retired phrase keeps recognition running (never stops as if it matched)", async () => {
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    const instance = FakeSpeechRecognition.last!;
    act(() => instance.speak("ok jarvis"));

    expect(instance.started).toBe(true);
    expect(onWake).not.toHaveBeenCalled();
  });
});

describe("useWakeWord — recovery and denial handling", () => {
  it("a denied microphone permission sets status and stops retrying", async () => {
    const onWake = vi.fn();
    const { result } = renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    act(() => FakeSpeechRecognition.last!.onerror?.({ error: "not-allowed" }));

    await waitFor(() => expect(result.current.status).toBe("mic-permission-denied"));

    const countAfterDenial = FakeSpeechRecognition.startCount;
    await new Promise((r) => setTimeout(r, 700));
    // No further start attempts once denied this session.
    expect(FakeSpeechRecognition.startCount).toBe(countAfterDenial);
  });

  it("transitioning from active to suspended stops an in-progress listen immediately", async () => {
    const onWake = vi.fn();
    const { result, rerender } = renderHook(({ suspended }) => useWakeWord({ enabled: true, suspended, onWake }), {
      initialProps: { suspended: false },
    });

    await waitFor(() => expect(FakeSpeechRecognition.last).not.toBeNull());
    await waitFor(() => expect(result.current.isListening).toBe(true));

    const instance = FakeSpeechRecognition.last!;
    rerender({ suspended: true });

    await waitFor(() => expect(instance.started).toBe(false));
  });
});

// Global JARVIS-style Voice Assistant phase — reliability fix. A real
// browser's SpeechRecognition.stop() does NOT guarantee onend fires in
// the same tick; the previous implementation called onWake() immediately
// after requesting stop(), which could hand off to the caller's own
// startConversation() BEFORE the shared recognitionOwnerId lock (see
// stores/voice-store.ts) was actually released — a genuine race that
// explains the "'Hey Permaweld' doesn't reliably activate the assistant"
// symptom this phase's audit was asked to explain. These tests use a
// recognition double whose stop() behaves like a real browser's — onend
// fires asynchronously, not synchronously — to prove onWake() now waits
// for that real release instead of assuming it already happened.
describe("useWakeWord — handoff waits for the real, asynchronous recognition release (reliability fix)", () => {
  class AsyncStopRecognition extends FakeSpeechRecognition {
    stop() {
      this.started = false;
      // Deliberately NOT synchronous — mirrors a real browser, unlike
      // every other test in this file's stop(), which fires onend
      // immediately for simplicity.
      setTimeout(() => this.onend?.(), 50);
    }
  }

  it("does not call onWake() until the real asynchronous onend has actually fired", async () => {
    (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = AsyncStopRecognition;
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const instance = FakeSpeechRecognition.last!;
    act(() => instance.speak("hey permaweld"));

    // stop() was requested, but its onend is still pending (the fake's
    // 50ms setTimeout hasn't fired yet) — onWake must NOT have been
    // called prematurely, and the lock must still look "in use" from
    // this hook's perspective.
    expect(onWake).not.toHaveBeenCalled();

    // Once the real (delayed) onend fires, onWake() is called exactly
    // once — the handoff that was waiting for it.
    await waitFor(() => expect(onWake).toHaveBeenCalledTimes(1));
  });

  it("the second wake phrase also waits for the real asynchronous release before handing off", async () => {
    (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = AsyncStopRecognition;
    const onWake = vi.fn();
    renderHook(() => useWakeWord({ enabled: true, suspended: false, onWake }));

    await waitFor(() => expect(FakeSpeechRecognition.instances.length).toBeGreaterThan(0));
    const instance = FakeSpeechRecognition.last!;
    act(() => instance.speak("wake up permaweld"));

    expect(onWake).not.toHaveBeenCalled();
    await waitFor(() => expect(onWake).toHaveBeenCalledTimes(1));
  });
});
