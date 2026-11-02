import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useVoiceConversation } from "@/hooks/use-voice-conversation";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import * as aiChatApi from "@/lib/api/ai-chat";
import * as aiChatStreamApi from "@/lib/api/ai-chat-stream";
import type { AiChatStreamEvent } from "@/lib/api/ai-chat-stream";
import type { AiChatResult } from "@/types/ai-chat";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Phase 62 — Continuous Voice Conversation Mode. Exercises
// use-voice-conversation.ts's own new state machine (continuous
// listening, turn-taking, barge-in, mute, end-session, permission
// denial, network/recognition-error recovery) on top of the EXISTING,
// unmodified useVoiceCommands()/askBusinessAi() pipeline — mocked here
// exactly like voice-claude-integration.test.ts already mocks it. No
// real microphone, no real speech synthesis engine, no real network call
// anywhere in this file.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  // Phase 90 — use-voice-commands.ts now also reads usePathname() to send
  // screen context alongside every askBusinessAi() call.
  usePathname: () => "/dashboard",
}));

function makeResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: "Demo Customer 41 currently has an outstanding of ₹25 lakh.",
    status: "ok",
    tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 120 }],
    model: "claude-sonnet-5",
    input_tokens: 200,
    output_tokens: 40,
    duration_ms: 900,
    request_id: "req-conv-1",
    ui_actions: [],
    active_context: null,
    speech_text: null,
    ...overrides,
  };
}

// Same shape as voice-claude-integration.test.ts's own fake, plus error()/
// silence() helpers this file's reconnect/turn-taking tests need. A
// static instanceCount (distinct from lastInstance) lets a test assert
// "a NEW recognition instance was created" — i.e. continuous mode really
// restarted listening on its own — without relying on object identity.
class FakeSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null = null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null = null;
  onend: (() => void) | null = null;
  static lastInstance: FakeSpeechRecognition | null = null;
  static instanceCount = 0;

  constructor() {
    FakeSpeechRecognition.lastInstance = this;
    FakeSpeechRecognition.instanceCount += 1;
  }
  start() {
    this.onstart?.();
  }
  stop() {
    this.onend?.();
  }
  speak(transcript: string) {
    // `isFinal` belongs on the OUTER SpeechRecognitionResult (the
    // array-like itself), not on an inner alternative — matching the
    // real DOM API's shape (types/voice.ts's SpeechRecognitionResultEvent).
    this.onresult?.({ results: [Object.assign([{ transcript }], { isFinal: true })] });
  }
  // ChatGPT-voice-like responsiveness phase — a non-final (interim)
  // result, exactly like a real engine reports its evolving guess WHILE
  // the user is still talking. Deliberately does NOT end the session
  // (no onend) — the real session stays live, exactly matching real
  // browser behavior with interimResults on.
  interim(transcript: string) {
    this.onresult?.({ results: [Object.assign([{ transcript }], { isFinal: false })] });
  }
  // A real SpeechRecognition session ends after an error — onerror then
  // onend, matching real browser behavior.
  error(code: string) {
    this.onerror?.({ error: code });
    this.onend?.();
  }
  // Plain silence / no-speech timeout — onend with no prior result.
  silence() {
    this.onend?.();
  }
}

function installFakeSpeechRecognition() {
  FakeSpeechRecognition.instanceCount = 0;
  // Reset the stale pointer too — otherwise a later test's very first
  // `waitFor(() => lastInstance !== null)` can pass vacuously against a
  // PREVIOUS test's already-unmounted instance (non-null, but wired to a
  // dead hook render), and every .speak()/.error() call on it silently
  // goes nowhere instead of reaching the current test's hook.
  FakeSpeechRecognition.lastInstance = null;
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
}

// Deliberately DIFFERENT from voice-claude-integration.test.ts's own
// fake: that one calls onstart() and onend() synchronously in the same
// speak() call, so isSpeaking is never observably true for an outside
// caller — fine for testing what gets spoken, but useless for testing
// barge-in, which specifically needs a window where isSpeaking is true
// until something explicitly cancels it. This fake's speak() only calls
// onstart(); onend() fires only when cancel() is explicitly called
// (exactly like the real window.speechSynthesis: cancel() ends the
// current utterance), which is what use-voice-commands.ts's own
// synthesis.cancel() (via the Phase 62 barge-in fix) is expected to call.
function installFakeSpeechSynthesisWithControllableEnd() {
  const spoken: string[] = [];
  let currentOnEnd: (() => void) | null = null;
  class FakeUtterance {
    lang = "";
    voice: SpeechSynthesisVoice | null = null;
    rate = 1;
    onstart: (() => void) | null = null;
    onend: (() => void) | null = null;
    onerror: (() => void) | null = null;
    constructor(public text: string) {}
  }
  (globalThis as unknown as { SpeechSynthesisUtterance: unknown }).SpeechSynthesisUtterance = FakeUtterance;
  (window as unknown as { speechSynthesis: unknown }).speechSynthesis = {
    getVoices: () => [],
    speak: (u: FakeUtterance) => {
      spoken.push(u.text);
      currentOnEnd = u.onend ?? null;
      u.onstart?.();
      // Deliberately do NOT call u.onend() here — isSpeaking stays true
      // until cancel() below fires it, simulating real audio playback.
    },
    cancel: () => {
      currentOnEnd?.();
      currentOnEnd = null;
    },
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  return spoken;
}

function wrapper({ children }: { children: React.ReactNode }) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return React.createElement(QueryClientProvider, { client: queryClient }, children);
}

// Master task Part 1 item 3 — hooks/use-voice-commands.ts now speaks a
// short immediate acknowledgement the instant an "unknown" transcript is
// routed to askBusinessAi, before the backend call resolves. Every
// transcript in this file is plain English text with no Devanagari, and
// voiceLanguageMode defaults to "auto" (never set in these tests), so
// resolveVoiceLanguage() always falls through to "hinglish" — this exact
// phrase is what gets spoken first, every time, ahead of the real answer.
const ACK_TEXT = "Ek second, check kar raha hoon.";

let spoken: string[];

// Voice Phase 2 (streaming) — use-voice-commands.ts's primary call is now
// askBusinessAiStream(), not this file's many existing
// `vi.spyOn(aiChatApi, "askBusinessAi")` mocks. Rather than rewrite every
// one of those call sites, this default forwarder (installed fresh each
// test, overridable via its own more specific mock when a test genuinely
// needs two-stage stream control — see the stale-response race test
// below) calls through to whatever askBusinessAi is mocked to do and
// wraps the result as a one-shot "done" event stream, so every existing
// test's `vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(...)`
// keeps working completely unchanged.
function installDefaultStreamForwarder() {
  return vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockImplementation(async (args) => {
    const result = await aiChatApi.askBusinessAi(args.message, "voice", args.history ?? [], args.conversationId, args.currentScreen, args.voiceLanguage);
    async function* gen(): AsyncGenerator<AiChatStreamEvent> {
      yield { type: "done", ...result };
    }
    return gen();
  });
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  useVoiceStore.setState({ assistantOpen: false, history: [] });
  window.localStorage.clear();
  installFakeSpeechRecognition();
  spoken = installFakeSpeechSynthesisWithControllableEnd();
  installDefaultStreamForwarder();
  vi.useFakeTimers({ shouldAdvanceTime: true });
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("Continuous listening (requirement 1/3) — no repeated mic clicks between turns", () => {
  it("automatically starts a NEW recognition instance after a turn completes, without another startConversation() call", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });

    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());
    const countAfterStart = FakeSpeechRecognition.instanceCount;

    act(() => FakeSpeechRecognition.lastInstance!.speak("tell me about Demo Customer 41"));
    await waitFor(() => expect(result.current.lastResult).not.toBeNull());

    // Turn complete -> speaking -> cancel the utterance to simulate it
    // finishing naturally (same effect as it running to completion).
    act(() => window.speechSynthesis.cancel());
    await vi.advanceTimersByTimeAsync(400); // past RESTART_DEBOUNCE_MS

    expect(FakeSpeechRecognition.instanceCount).toBeGreaterThan(countAfterStart);
    expect(result.current.conversationState).toBe("listening");
  });

  it("keeps restarting across multiple consecutive turns with zero manual intervention", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());

    for (const utterance of ["first question", "second question", "third question"]) {
      await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());
      act(() => FakeSpeechRecognition.lastInstance!.speak(utterance));
      await waitFor(() => expect(result.current.lastResult?.transcript).toBe(utterance));
      act(() => window.speechSynthesis.cancel());
      await vi.advanceTimersByTimeAsync(400);
    }

    expect(aiChatApi.askBusinessAi).toHaveBeenCalledTimes(3);
    expect(result.current.conversationState).toBe("listening");
  });
});

describe("Turn-taking states (requirement 2/7) — listening -> processing -> speaking -> listening", () => {
  it("reports each real state in order for one turn", async () => {
    let resolveAi!: (v: AiChatResult) => void;
    vi.spyOn(aiChatApi, "askBusinessAi").mockImplementation(() => new Promise((resolve) => (resolveAi = resolve)));
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });

    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    // Deliberately avoids "how is business"/"business summary" (the
    // daily_summary deterministic trigger — see voice-claude-integration's
    // own comments) so this phrase genuinely falls through to the mocked
    // (pending) askBusinessAi call. Part 1 item 3's immediate
    // acknowledgement means the state is already "speaking" (for the ack)
    // by the time the backend call is actually pending, rather than
    // "processing" — the pending call itself is proven by `resolveAi`
    // still being unresolved below.
    act(() => FakeSpeechRecognition.lastInstance!.speak("tell me what is happening with Demo Customer 41"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));
    await waitFor(() => expect(spoken).toEqual([ACK_TEXT]));

    act(() => resolveAi(makeResult()));
    await waitFor(() => expect(spoken.length).toBe(2));

    act(() => window.speechSynthesis.cancel());
    await waitFor(() => expect(result.current.conversationState).toBe("listening"));
  });
});

describe("Barge-in (requirement 4) — interrupting AI speech stops it promptly", () => {
  it("a new recognition result while speaking cancels the current utterance immediately, before the new turn resolves", async () => {
    let resolveSecondAi!: (v: AiChatResult) => void;
    vi.spyOn(aiChatApi, "askBusinessAi")
      .mockResolvedValueOnce(makeResult({ answer: "First answer, fairly long, being read aloud right now." }))
      .mockImplementationOnce(() => new Promise((resolve) => (resolveSecondAi = resolve)));

    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("first question"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));
    await waitFor(() => expect(spoken).toContain("First answer, fairly long, being read aloud right now."));
    expect(spoken).toEqual([ACK_TEXT, "First answer, fairly long, being read aloud right now."]);

    // The mic is kept live during "speaking" (the whole point of this
    // feature) — a NEW result arrives on the SAME still-active instance
    // while the first answer is still playing.
    act(() => FakeSpeechRecognition.lastInstance!.speak("wait, stop, I have a different question"));

    // Prompt: the old utterance must stop THE INSTANT the new result is
    // recognized — well before the second askBusinessAi call has even
    // resolved (it's still pending via resolveSecondAi). It is replaced
    // immediately by the new turn's own immediate acknowledgement (Part 1
    // item 3) rather than silence, so the state here is "speaking" again
    // (for the ack), not "processing" — the proof that the old utterance
    // really stopped is that the NEXT thing spoken is the ack, not a
    // continuation of "First answer...".
    await waitFor(() => expect(spoken).toEqual([ACK_TEXT, "First answer, fairly long, being read aloud right now.", ACK_TEXT]));

    act(() => resolveSecondAi(makeResult({ answer: "Second, interrupting answer." })));
    await waitFor(() => expect(spoken).toContain("Second, interrupting answer."));
    expect(spoken).toEqual([
      ACK_TEXT,
      "First answer, fairly long, being read aloud right now.",
      ACK_TEXT,
      "Second, interrupting answer.",
    ]);
  });

  // Global JARVIS-style assistant — root-cause investigation into "voice
  // commands not producing a spoken response". Continuous mode keeps the
  // mic live DURING "speaking" (the test above proves that's required for
  // genuine barge-in) — but on a real device the same mic can pick up the
  // assistant's own voice coming out of the speakers (no echo
  // cancellation available via the Web Speech API), which would otherwise
  // cancel the in-progress answer and never let it finish. This proves
  // the new guard (hooks/use-voice-commands.ts, lib/voice/speech-utils.ts
  // ::isLikelyOwnVoiceEcho) discards that case instead.
  it("a transcript that is a fragment of the CURRENTLY SPEAKING answer is discarded — never cancels it, never starts a second turn", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValueOnce(
      makeResult({ answer: "First answer, fairly long, being read aloud right now." })
    );
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("first question"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));
    await waitFor(() => expect(spoken).toContain("First answer, fairly long, being read aloud right now."));
    expect(spoken).toEqual([ACK_TEXT, "First answer, fairly long, being read aloud right now."]);

    // The mic hears a contiguous fragment of what is CURRENTLY being read
    // aloud — the real-device echo scenario, not a genuine interruption.
    act(() => FakeSpeechRecognition.lastInstance!.speak("being read aloud right now"));

    // Must stay "speaking" (never cancelled) and never call askBusinessAi
    // a second time — the echo is silently discarded.
    await vi.advanceTimersByTimeAsync(200);
    expect(result.current.conversationState).toBe("speaking");
    // Exactly one call — for "first question" itself. The echoed fragment
    // never triggers a second askBusinessAi call.
    expect(aiChatApi.askBusinessAi).toHaveBeenCalledTimes(1);
    expect(spoken).toEqual([ACK_TEXT, "First answer, fairly long, being read aloud right now."]);
  });
});

// ChatGPT-voice-like responsiveness phase — interim-result-driven
// immediate interruption (requirement 1), turn-taking (requirement 2),
// and stale-response prevention (requirement "rapid consecutive
// questions"). use-voice-recognition.ts now always requests interim
// results from the engine; these tests exercise that stream directly via
// FakeSpeechRecognition.interim(), distinct from .speak() (a FINAL
// result) used throughout the rest of this file.
describe("Immediate interruption on interim speech (ChatGPT-voice-like responsiveness, requirement 1)", () => {
  it("stops TTS the instant a genuinely new interim fragment is heard — does not wait for the final result", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValueOnce(makeResult({ answer: "First answer, fairly long, being read aloud right now." }));
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("first question"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));
    await waitFor(() => expect(spoken).toContain("First answer, fairly long, being read aloud right now."));

    // A genuinely different interim fragment — not yet a full sentence,
    // not yet a final result.
    act(() => FakeSpeechRecognition.lastInstance!.interim("wait stop"));

    // Cancelled immediately — no final result was ever needed.
    await waitFor(() => expect(result.current.conversationState).not.toBe("speaking"));
    expect(spoken).toEqual([ACK_TEXT, "First answer, fairly long, being read aloud right now."]); // nothing new spoken yet
  });

  it("a genuine interim interruption is never blocked by the echo guard (requirement 5)", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi")
      .mockResolvedValueOnce(makeResult({ answer: "First answer, fairly long, being read aloud right now." }))
      .mockResolvedValueOnce(makeResult({ answer: "Second, interrupting answer." }));
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("first question"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));

    act(() => FakeSpeechRecognition.lastInstance!.interim("wait I have a different question"));
    await waitFor(() => expect(result.current.conversationState).not.toBe("speaking"));

    // The SAME live session's real final result completes the genuine
    // new question — it must be processed normally.
    act(() => FakeSpeechRecognition.lastInstance!.speak("wait I have a different question"));
    await waitFor(() => expect(spoken).toContain("Second, interrupting answer."));
  });

  it("does NOT interrupt on an interim fragment of the assistant's OWN in-progress answer (self-echo, requirement 4)", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValueOnce(makeResult({ answer: "First answer, fairly long, being read aloud right now." }));
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("first question"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));

    // A contiguous fragment of what is CURRENTLY being read aloud —
    // mirrors the final-result echo test above, but at the interim stage.
    act(() => FakeSpeechRecognition.lastInstance!.interim("being read aloud"));
    await vi.advanceTimersByTimeAsync(100);

    expect(result.current.conversationState).toBe("speaking"); // never cancelled
    expect(aiChatApi.askBusinessAi).toHaveBeenCalledTimes(1);
  });
});

describe("Partial transcripts never trigger a command (requirement: do not execute a partial transcript)", () => {
  it("an interim result alone never calls askBusinessAi or changes conversationState to processing", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.interim("show me out"));
    act(() => FakeSpeechRecognition.lastInstance!.interim("show me outstanding"));
    await vi.advanceTimersByTimeAsync(100);

    expect(aiChatApi.askBusinessAi).not.toHaveBeenCalled();
    expect(result.current.conversationState).toBe("listening");
  });

  it("processes the COMPLETE final utterance (not an earlier interim fragment) once the user finishes speaking (requirement 2/3)", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    // Deliberately avoids "outstanding"/"business summary" etc. (deterministic
    // trigger phrases — see other tests in this file) so this genuinely
    // falls through to the mocked askBusinessAi call, same safe phrasing
    // the barge-in tests above already rely on.
    act(() => FakeSpeechRecognition.lastInstance!.interim("tell me"));
    act(() => FakeSpeechRecognition.lastInstance!.interim("tell me what is happening"));
    act(() => FakeSpeechRecognition.lastInstance!.speak("tell me what is happening with Demo Customer 41"));

    await waitFor(() => expect(result.current.lastResult?.transcript).toBe("tell me what is happening with Demo Customer 41"));
    expect(aiChatApi.askBusinessAi).toHaveBeenCalledTimes(1);
    // The call was made with the COMPLETE final transcript — not either
    // of the earlier, shorter interim fragments.
    expect(vi.mocked(aiChatApi.askBusinessAi).mock.calls[0][0]).toBe("tell me what is happening with Demo Customer 41");
  });
});

describe("Stale-response prevention (rapid consecutive questions never produce duplicate or stale answers)", () => {
  it("a slower first question's answer never overwrites a faster second question's answer", async () => {
    // Voice Phase 2 (streaming) — a deferred one-shot stream: the
    // generator itself awaits an externally-resolvable promise before
    // yielding its single "done" event, so this test can control exactly
    // when each of the two in-flight turns' streams "complete," the same
    // two-stage control the old deferred-Promise mock gave directly
    // against askBusinessAi.
    function deferredStream() {
      let resolve!: (v: AiChatResult) => void;
      const ready = new Promise<AiChatResult>((r) => (resolve = r));
      async function* gen(): AsyncGenerator<AiChatStreamEvent> {
        const result = await ready;
        yield { type: "done", ...result };
      }
      return { stream: gen(), resolve };
    }
    const first = deferredStream();
    const second = deferredStream();
    vi.spyOn(aiChatStreamApi, "askBusinessAiStream")
      .mockImplementationOnce(async () => first.stream)
      .mockImplementationOnce(async () => second.stream);

    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    // First question starts processing — its backend call is pending.
    // Part 1 item 3's immediate acknowledgement already starts playing at
    // this point (before the backend call resolves), which is why the
    // state below is "speaking" (for the ack) rather than "processing".
    act(() => FakeSpeechRecognition.lastInstance!.speak("first question"));
    await waitFor(() => expect(result.current.conversationState).toBe("speaking"));
    await waitFor(() => expect(spoken).toEqual([ACK_TEXT]));

    // A second, rapid question reaches the SAME code path before the
    // first has resolved — a defensive guarantee against a real race
    // (e.g. an engine quirk producing two final results in quick
    // succession), not dependent on exactly how it was triggered.
    act(() => FakeSpeechRecognition.lastInstance!.speak("second question"));

    // The second (newer) question's own backend call resolves first.
    act(() => second.resolve(makeResult({ answer: "Second answer." })));
    await waitFor(() => expect(spoken).toContain("Second answer."));

    // The first (now-stale) question's slower response arrives afterward
    // — it must be silently dropped: never spoken, never shown, never
    // overwriting the newer, already-displayed result.
    act(() => first.resolve(makeResult({ answer: "First answer (stale)." })));
    await vi.advanceTimersByTimeAsync(200);

    expect(spoken).toEqual([ACK_TEXT, ACK_TEXT, "Second answer."]);
    expect(result.current.lastResult?.responseText).toBe("Second answer.");
  });
});

describe("Mute (requirement 7)", () => {
  it("toggleMute stops the mic and conversationState becomes muted; unmuting resumes listening", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(result.current.conversationState).toBe("listening"));

    act(() => result.current.toggleMute());
    expect(result.current.conversationState).toBe("muted");
    expect(result.current.isMuted).toBe(true);

    // Muted means muted — advancing time must never restart the mic.
    await vi.advanceTimersByTimeAsync(2000);
    expect(result.current.conversationState).toBe("muted");

    act(() => result.current.toggleMute());
    await vi.advanceTimersByTimeAsync(400);
    expect(result.current.conversationState).toBe("listening");
  });
});

describe("Session termination (requirement 7) — an obvious end-session control", () => {
  it("endConversation stops listening/speaking and never auto-restarts afterward", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(result.current.conversationState).toBe("listening"));

    act(() => result.current.endConversation());
    expect(result.current.conversationState).toBe("stopped");
    expect(result.current.isActive).toBe(false);

    const countAtEnd = FakeSpeechRecognition.instanceCount;
    await vi.advanceTimersByTimeAsync(5000);
    expect(FakeSpeechRecognition.instanceCount).toBe(countAtEnd); // no further restart
    expect(result.current.conversationState).toBe("stopped");
  });
});

describe("Permission denial (requirement 7 — clear UI state, no infinite retry)", () => {
  it("a mic-permission-denied error stops conversation mode with a clear message and never retries", async () => {
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.error("not-allowed"));

    await waitFor(() => expect(result.current.conversationState).toBe("stopped"));
    expect(result.current.errorMessage).toMatch(/microphone access was denied/i);

    const countAfterDenial = FakeSpeechRecognition.instanceCount;
    await vi.advanceTimersByTimeAsync(5000);
    expect(FakeSpeechRecognition.instanceCount).toBe(countAfterDenial); // never retried
  });
});

describe("Network/recognition failure recovery (requirement 5) — bounded, honest reconnect", () => {
  it("plain silence (no-speech) is never treated as an error and never triggers reconnect", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());

    for (let i = 0; i < 5; i++) {
      await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());
      act(() => FakeSpeechRecognition.lastInstance!.silence());
      await vi.advanceTimersByTimeAsync(400);
    }

    expect(result.current.conversationState).toBe("listening");
    expect(result.current.errorMessage).toBeNull();
  });

  it("repeated real errors trigger a visible 'reconnecting' state, then recover after the backoff", async () => {
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());

    // Three failed attempts in a row: each error is followed by the
    // normal automatic restart (recognitionStatus cycles error -> idle ->
    // listening on a FRESH instance, same as a real repeated-failure
    // sequence) — the restart's own "listening" no longer resets the
    // streak (only a genuine "result"/"empty" success does), so this
    // third failure correctly crosses
    // MAX_CONSECUTIVE_ERRORS_BEFORE_RECONNECT.
    for (let i = 0; i < 3; i++) {
      await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());
      act(() => FakeSpeechRecognition.lastInstance!.error("network"));
      if (i < 2) await vi.advanceTimersByTimeAsync(400); // let the next attempt start before erroring again
    }

    await waitFor(() => expect(result.current.conversationState).toBe("reconnecting"));

    const countDuringReconnect = FakeSpeechRecognition.instanceCount;
    // Well short of the 1500ms backoff: must not have retried yet.
    await vi.advanceTimersByTimeAsync(600);
    expect(FakeSpeechRecognition.instanceCount).toBe(countDuringReconnect);
    expect(result.current.conversationState).toBe("reconnecting");

    // Past the full backoff: the backoff timer fires inside this advance
    // and flips reconnecting -> false, which itself causes an effect to
    // schedule a SECOND, fresh restart-debounce timer. That second timer
    // is registered too late in this same advance call's internal tick
    // budget to also fire within it — a separate advance call afterward
    // is what actually lets it elapse, which is what recovery here looks
    // like from the outside: a step past the backoff boundary, then a
    // further wait while the normal, already-tested debounce runs.
    await act(async () => {
      await vi.advanceTimersByTimeAsync(900);
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(400);
    });
    await waitFor(() => expect(result.current.conversationState).toBe("listening"));
    expect(FakeSpeechRecognition.instanceCount).toBeGreaterThan(countDuringReconnect);
  });

  it("gives up with a clear error after repeated reconnect cycles never recover, instead of retrying forever", async () => {
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());

    // Every reconnect attempt fails too: 3 straight failed attempts
    // (crossing the threshold) -> backoff -> automatic restart ->
    // immediately fails 3 more times -> repeat, until the absolute
    // reconnect-cycle cap gives up instead of retrying forever.
    for (let cycle = 0; cycle < 6 && result.current.isActive; cycle++) {
      for (let i = 0; i < 3; i++) {
        await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());
        act(() => FakeSpeechRecognition.lastInstance!.error("network"));
        if (i < 2) await vi.advanceTimersByTimeAsync(400);
      }
      // Split into two advances, like the test above: the backoff timer
      // firing inside the first one schedules a fresh restart-debounce
      // timer too late to also fire within that same call.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1700); // past the backoff, if still active
      });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(400); // lets the follow-up restart debounce elapse
      });
    }

    expect(result.current.conversationState).toBe("stopped");
    expect(result.current.errorMessage).toMatch(/lost connection/i);
  });
});

describe("RBAC/Kill-Switch parity (requirement 6) — conversation mode gains no new authority", () => {
  it("every turn still goes through the SAME askBusinessAi(message, 'voice') call text/single-shot voice already uses", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("tell me what is happening with Demo Customer 41"));
    await waitFor(() => expect(result.current.lastResult).not.toBeNull());

    // Phase 63 — a 3rd argument (conversational history, [] for a fresh
    // session) is now always sent too; still never a role/username.
    // Phase 66 — a 4th argument (an opaque per-session conversation_id
    // for the new opt-in memory store) is now always sent too; also
    // never a role/username. Generative JARVIS Voice — a 6th argument
    // (the resolved voice_language, also never a role/username) is now
    // always sent too.
    expect(spy).toHaveBeenCalledWith("tell me what is happening with Demo Customer 41", "voice", [], expect.stringMatching(/^voice_/), "/dashboard", "hinglish");
    expect(spy.mock.calls[0]).toHaveLength(6); // no role/username smuggled through
  });

  it("a role-restricted deterministic command is still denied through continuous mode exactly as it is for a click", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "suresh", role: "desk4", name: "Suresh" } });
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });
    act(() => result.current.startConversation());
    await waitFor(() => expect(FakeSpeechRecognition.lastInstance).not.toBeNull());

    act(() => FakeSpeechRecognition.lastInstance!.speak("open sales")); // desk4 is STOCK_ROLES only
    await waitFor(() => expect(result.current.lastResult?.executionKind).toBe("denied"));
    expect(spy).not.toHaveBeenCalled();
  });
});

describe("Unsupported browser — honest state, never a fake listening indicator", () => {
  it("startConversation sets a clear error and never flips isActive when recognition is unsupported", () => {
    delete (window as unknown as { SpeechRecognition?: unknown }).SpeechRecognition;
    delete (window as unknown as { webkitSpeechRecognition?: unknown }).webkitSpeechRecognition;
    const { result } = renderHook(() => useVoiceConversation(), { wrapper });

    act(() => result.current.startConversation());

    expect(result.current.isActive).toBe(false);
    expect(result.current.conversationState).toBe("stopped");
    expect(result.current.errorMessage).toMatch(/not supported/i);
  });
});
