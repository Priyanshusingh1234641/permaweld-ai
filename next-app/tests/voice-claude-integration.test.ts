import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useVoiceCommands } from "@/hooks/use-voice-commands";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import * as aiChatApi from "@/lib/api/ai-chat";
import * as aiChatStreamApi from "@/lib/api/ai-chat-stream";
import type { AiChatStreamEvent } from "@/lib/api/ai-chat-stream";
import * as voiceTtsApi from "@/lib/api/voice-tts";
import type { AiChatResult } from "@/types/ai-chat";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Phase 52 — Voice 2.0. Verifies use-voice-commands.ts's Claude fallback
// wiring: an unrecognized transcript reaches the SAME backend
// ask_business_question() the text Ask Business AI panel already calls.
//
// Voice Phase 2 (streaming) — the fallback now goes through
// askBusinessAiStream() (lib/api/ai-chat-stream.ts), not the older
// one-shot askBusinessAi(), as its PRIMARY path (askBusinessAi() is kept
// only as a same-turn fallback if opening the stream itself fails — see
// the dedicated describe block for that). mockStream() below installs a
// canned async generator that yields a single "done" event carrying the
// given result and nothing else (no speech_sentence/display_delta
// events) — every test in this file that only cares about the FINAL
// outcome (lastResult, what got spoken) behaves identically to the old
// one-shot mock, since zero streamed sentences means finish() still
// calls synthesis.speak() on the whole answer exactly as before (see
// use-voice-commands.ts's `speechAlreadyStreamed` flag). The streaming-
// specific behavior itself (live sentence playback, the English-only
// scope decision) has its own dedicated describe block near the bottom.
//
// No real network, no real Claude call, no real microphone anywhere in
// this file.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  // Phase 90 — use-voice-commands.ts now also reads usePathname() to send
  // screen context alongside every backend call.
  usePathname: () => "/dashboard",
}));

function makeResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: "Demo Customer 41 currently has an outstanding of ₹25 lakh. The latest available record is dated 20 September.",
    status: "ok",
    tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 120 }],
    model: "claude-sonnet-5",
    input_tokens: 200,
    output_tokens: 40,
    duration_ms: 900,
    request_id: "req-voice-1",
    ui_actions: [],
    active_context: null,
    speech_text: null,
    ...overrides,
  };
}

async function* oneEventStream(events: AiChatStreamEvent[]): AsyncGenerator<AiChatStreamEvent> {
  for (const event of events) yield event;
}

// The one real seam every test in this file uses instead of the old
// `vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(result)` —
// same idea, new entry point. `extraEvents` lets the dedicated streaming
// describe block below inject speech_sentence/display_delta events ahead
// of the final "done" event; every other test leaves it empty.
function mockStream(result: AiChatResult, extraEvents: AiChatStreamEvent[] = []) {
  return vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockResolvedValue(oneEventStream([...extraEvents, { type: "done", ...result }]));
}

// Voice Phase 4 (master task Part 7) — a stream this test file can push
// events into one at a time, so a test can assert on liveDisplayText's
// INTERMEDIATE state between events, not just the final accumulated
// result mockStream()'s fixed-array approach already covers.
function controllableStream() {
  const pending: AiChatStreamEvent[] = [];
  let notify: (() => void) | null = null;
  async function* gen(): AsyncGenerator<AiChatStreamEvent> {
    while (true) {
      if (pending.length > 0) {
        const event = pending.shift()!;
        yield event;
        // Same contract the real backend documents (agent_core/llm/
        // service.py's ask_business_question_stream()): "done" is
        // always the LAST event — the generator ends right after it,
        // same as a real exhausted stream, so the consumer's `for
        // await` loop actually completes instead of hanging forever
        // waiting for a next event that will never come.
        if (event.type === "done") return;
        continue;
      }
      await new Promise<void>((resolve) => {
        notify = resolve;
      });
    }
  }
  return {
    stream: gen(),
    push: (event: AiChatStreamEvent) => {
      pending.push(event);
      notify?.();
      notify = null;
    },
  };
}

// A minimal, controllable fake of the Web Speech API's SpeechRecognition
// (same shape as types/voice.ts's SpeechRecognitionLike) — lets tests
// drive use-voice-recognition.ts's real callbacks deterministically,
// without touching an actual browser microphone.
class FakeSpeechRecognition implements SpeechRecognitionLike {
  lang = "";
  interimResults = false;
  maxAlternatives = 1;
  onstart: (() => void) | null = null;
  onresult: ((event: SpeechRecognitionResultEvent) => void) | null = null;
  onerror: ((event: SpeechRecognitionErrorEvent) => void) | null = null;
  onend: (() => void) | null = null;
  static lastInstance: FakeSpeechRecognition | null = null;

  constructor() {
    FakeSpeechRecognition.lastInstance = this;
  }
  start() {
    this.onstart?.();
  }
  stop() {
    this.onend?.();
  }
  speak(transcript: string) {
    this.onresult?.({ results: [[{ transcript }]] });
  }
}

function installFakeSpeechRecognition() {
  (window as unknown as { SpeechRecognition: unknown }).SpeechRecognition = FakeSpeechRecognition;
}

function installFakeSpeechSynthesis() {
  const spoken: string[] = [];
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
    speaking: false,
    speak: (u: FakeUtterance) => {
      spoken.push(u.text);
      u.onstart?.();
      u.onend?.();
    },
    cancel: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
  return spoken;
}

function wrapper({ children }: { children: React.ReactNode }) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return React.createElement(QueryClientProvider, { client: queryClient }, children);
}

let spoken: string[];

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  // Voice Phase 4 — ttsEngine reset here too: without it, a test that
  // opts into "sarvam" would leak that choice into every later test in
  // this file (Zustand store state persists across tests otherwise).
  useVoiceStore.setState({ assistantOpen: false, history: [], ttsEngine: "browser" });
  window.localStorage.clear();
  installFakeSpeechRecognition();
  spoken = installFakeSpeechSynthesis();
});

afterEach(() => {
  vi.restoreAllMocks();
  // Deliberately NOT deleting window.speechSynthesis/SpeechRecognition
  // here: beforeEach always installs a fresh fake before the next test,
  // and React's own unmount-effect cleanup (which calls
  // speechSynthesis.removeEventListener) can still run after this hook —
  // deleting the fake here would make that real cleanup path crash.
});

async function speakAndWait(result: { current: ReturnType<typeof useVoiceCommands> }, transcript: string) {
  act(() => result.current.startListening());
  act(() => FakeSpeechRecognition.lastInstance!.speak(transcript));
  await waitFor(() => expect(result.current.lastResult).not.toBeNull());
}

describe("C — Claude routing: unrecognized transcript falls back to the SAME backend endpoint (streamed)", () => {
  it("calls askBusinessAiStream with the raw transcript and voice-only args, never a second client", async () => {
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    // Phase 63 — history (conversational context, [] for a fresh
    // session). Phase 66 — conversationId (an opaque, randomly generated
    // per-session grouping key for the opt-in memory store), asserted
    // only by shape. Generative JARVIS Voice — voiceLanguage (resolved
    // client-side); "hinglish" here because the default voiceLanguageMode
    // is "auto" and this transcript has no Devanagari (see
    // resolveVoiceLanguage()'s own comment in use-voice-commands.ts).
    expect(spy).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "tell me what is happening with Demo Customer 41",
        history: [],
        conversationId: expect.stringMatching(/^voice_/),
        currentScreen: "/dashboard",
        voiceLanguage: "hinglish",
      })
    );
    expect(result.current.lastResult?.executionKind).toBe("answered");
    expect(result.current.lastResult?.responseText).toBe(makeResult().answer);
  });

  it("D — a multi-tool-shaped natural question is routed the same way (Claude's own tool loop decides which tools to call, not the frontend)", async () => {
    mockStream(
      makeResult({
        answer: "Three customers have both high outstanding and declining sales this month.",
        tool_calls: [
          { tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 90 },
          { tool_name: "get_sales_intelligence", status: "executed", duration_ms: 110 },
        ],
      })
    );
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    // Deliberately avoids the bare "sales"/"outstanding" nav triggers
    // (command-intents.ts) so the deterministic matcher genuinely misses
    // and this exercises the Claude fallback, not navigation.
    await speakAndWait(result, "compare this customer's revenue trend and their pending dues");

    expect(result.current.lastResult?.aiChatResult?.tool_calls).toHaveLength(2);
  });
});

describe("Generative JARVIS Voice — voice_language resolution (plan §3)", () => {
  it("an explicit 'english' mode is sent literally, never resolved/guessed", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "english" });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");
    expect(spy.mock.calls[0][0].voiceLanguage).toBe("english");
  });

  it("an explicit 'hindi' mode is sent literally even for a Latin-script transcript", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "hindi" });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");
    expect(spy.mock.calls[0][0].voiceLanguage).toBe("hindi");
  });

  it("an explicit 'hinglish' mode is sent literally", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "hinglish" });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");
    expect(spy.mock.calls[0][0].voiceLanguage).toBe("hinglish");
  });

  it("'auto' mode resolves to 'hindi' when the recognized transcript is Devanagari-majority", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "auto" });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "आपका कुल बकाया क्या है और यह किस कारण से बढ़ा");
    expect(spy.mock.calls[0][0].voiceLanguage).toBe("hindi");
  });

  it("'auto' mode resolves to 'hinglish' (never a narrower 'english' guess) for a Latin-script transcript", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "auto" });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");
    expect(spy.mock.calls[0][0].voiceLanguage).toBe("hinglish");
  });
});

describe("Phase 63 — conversational history is threaded from voiceStore into the Claude fallback call", () => {
  it("sends the most recent voiceStore entries as history, oldest first, mapped to role/content pairs", async () => {
    // voiceStore prepends newest-first (stores/voice-store.ts); the
    // backend's conversational-context parameter expects oldest-first.
    useVoiceStore.setState({
      history: [
        { id: "2", timestamp: "t2", transcript: "second question", resultSummary: "second answer", executionKind: "answered" },
        { id: "1", timestamp: "t1", transcript: "first question", resultSummary: "first answer", executionKind: "answered" },
      ],
    });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "a brand new unrecognized question");

    expect(spy).toHaveBeenCalledWith(
      expect.objectContaining({
        message: "a brand new unrecognized question",
        history: [
          { role: "user", content: "first question" },
          { role: "assistant", content: "first answer" },
          { role: "user", content: "second question" },
          { role: "assistant", content: "second answer" },
        ],
      })
    );
  });

  it("omits an entry with no real resultSummary (e.g. a denied/blocked command) from history", async () => {
    useVoiceStore.setState({
      history: [{ id: "1", timestamp: "t1", transcript: "make a payment", resultSummary: "", executionKind: "blocked" }],
    });
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "a brand new unrecognized question");

    expect(spy).toHaveBeenCalledWith(expect.objectContaining({ message: "a brand new unrecognized question", history: [] }));
  });
});

describe("Section 5 — known deterministic commands never reach Claude", () => {
  it("a recognized navigation phrase short-circuits before Claude", async () => {
    const spy = vi.spyOn(aiChatStreamApi, "askBusinessAiStream");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "open sales");
    expect(spy).not.toHaveBeenCalled();
    expect(result.current.lastResult?.executionKind).toBe("navigated");
  });
});

describe("J — action boundary: blocked phrases never reach Claude either", () => {
  it("a blocked payment phrase is refused deterministically, no Claude call", async () => {
    const spy = vi.spyOn(aiChatStreamApi, "askBusinessAiStream");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "make a payment");
    expect(spy).not.toHaveBeenCalled();
    expect(result.current.lastResult?.executionKind).toBe("blocked");
    expect(result.current.lastResult?.responseText).toMatch(/payment|financial transfer/i);
  });
});

describe("F/G — customer identity safety flows through unchanged (Claude's own answer, spoken verbatim)", () => {
  it("an ambiguous-customer clarification from Claude is spoken and displayed exactly as returned", async () => {
    mockStream(makeResult({ answer: "I found more than one matching customer. Which one do you mean?" }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me about Hikal");

    expect(result.current.lastResult?.responseText).toBe("I found more than one matching customer. Which one do you mean?");
    // Part 1 item 3 — spoken[0] is the immediate acknowledgement (always
    // spoken first, ahead of the real answer); the real answer is
    // spoken[1] — unaffected by streaming here since mockStream() emits
    // zero speech_sentence events, so finish() still speaks the whole
    // answer in one call exactly as before.
    expect(spoken[1]).toContain("I found more than one matching customer");
  });
});

describe("H/I — insufficient data / Tally unavailable: Claude's own honest text is spoken as-is, never invented", () => {
  it("an INSUFFICIENT_DATA-shaped answer is spoken and shown verbatim", async () => {
    mockStream(makeResult({ answer: "Tally data is not connected for this account. That information is not available right now." }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    // Deliberately avoids the literal word "tally" (a bare navigation
    // trigger in command-intents.ts, which would deterministically
    // navigate to /tally instead of reaching Claude) — this phrasing
    // exercises Claude's own get_tally_intelligence tool honestly
    // reporting NOT_AVAILABLE, per Section 20's Tally boundary.
    await speakAndWait(result, "does this customer have any data from the accounting system");

    expect(result.current.lastResult?.responseText).toMatch(/not connected|not available/i);
  });
});

describe("K — speech normalization only affects what is SPOKEN, never the displayed text", () => {
  it("₹ and lakh figures are converted for speech but the displayed responseText is untouched", async () => {
    mockStream(makeResult({ answer: "Outstanding is ₹25,00,000 which is 18% higher than last month." }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "how is hikal doing");

    // Displayed text: verbatim, symbols intact.
    expect(result.current.lastResult?.responseText).toBe("Outstanding is ₹25,00,000 which is 18% higher than last month.");
    // Spoken text: normalized — no raw ₹ or % handed to the TTS engine.
    // Part 1 item 3 — spoken[0] is the immediate acknowledgement; the
    // real, normalized answer is spoken[1].
    expect(spoken[1]).not.toContain("₹");
    expect(spoken[1]).not.toContain("%");
    expect(spoken[1]).toContain("percent");
    expect(spoken[1]).toContain("rupees");
  });
});

describe("O — errors: a failed Claude call never crashes the assistant, text stays available", () => {
  it("a rejected stream AND a rejected fallback both failing resolves to a safe error state, not an unhandled exception", async () => {
    // Voice Phase 2 — opening the stream failing alone is not enough to
    // reach the error state, since use-voice-commands.ts falls back to
    // the one-shot askBusinessAi() on exactly that failure (see its own
    // dedicated describe block below) — both must fail here to exercise
    // the genuine "nothing worked" error path.
    vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockRejectedValue(new Error("network down"));
    vi.spyOn(aiChatApi, "askBusinessAi").mockRejectedValue(new Error("network down"));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    // Avoids "how is business"/"business summary" (daily_summary's own
    // deterministic triggers) so this genuinely exercises the Claude
    // fallback, not a deterministic match.
    await speakAndWait(result, "please tell me the overall health of the company right now");

    expect(result.current.lastResult?.executionKind).toBe("error");
    expect(result.current.lastResult?.responseText).toMatch(/could not reach|ask business ai/i);
  });
});

describe("Voice Phase 2 — falls back to the non-streaming call when opening the stream itself fails", () => {
  it("a rejected askBusinessAiStream still produces a real answer via askBusinessAi", async () => {
    vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockRejectedValue(new Error("stream failed to open"));
    const fallbackSpy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ answer: "Fallback answer from the non-streaming path." }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(fallbackSpy).toHaveBeenCalled();
    expect(result.current.lastResult?.executionKind).toBe("answered");
    expect(result.current.lastResult?.responseText).toBe("Fallback answer from the non-streaming path.");
  });
});

describe("Voice Phase 4 (master task Part 7) — live transcript text + TTS fallback notice", () => {
  it("liveDisplayText accumulates progressively as display_delta events arrive, and clears once the turn finishes", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "english" });
    const ctrl = controllableStream();
    vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockResolvedValue(ctrl.stream);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    act(() => result.current.startListening());
    act(() => FakeSpeechRecognition.lastInstance!.speak("what is this month's revenue"));

    await waitFor(() => expect(result.current.liveDisplayText).toBe(""));

    act(() => ctrl.push({ type: "display_delta", text: "Revenue is " }));
    await waitFor(() => expect(result.current.liveDisplayText).toBe("Revenue is "));

    act(() => ctrl.push({ type: "display_delta", text: "high this month." }));
    await waitFor(() => expect(result.current.liveDisplayText).toBe("Revenue is high this month."));

    act(() => ctrl.push({ type: "done", ...makeResult({ answer: "Revenue is high this month." }) }));
    await waitFor(() => expect(result.current.lastResult).not.toBeNull());

    // The live bubble's job is done — the real, final answer is now in
    // lastResult/history, which the non-live rendering path shows.
    expect(result.current.liveDisplayText).toBeNull();
  });

  it("surfaces a ttsFallbackNotice when the Sarvam engine fails and falls back to the browser engine", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "english", ttsEngine: "sarvam" });
    vi.spyOn(voiceTtsApi, "synthesizeSpeech").mockResolvedValue({ unavailable: true, reason: "error", audio_base64: null, content_type: null });
    mockStream(makeResult(), [{ type: "speech_sentence", text: "Here is your answer." }]);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    await waitFor(() => expect(result.current.ttsFallbackNotice).toBeTruthy());
    expect(result.current.ttsFallbackNotice).toMatch(/browser voice/i);
  });
});

describe("Voice Phase 2 — live sentence streaming (English voice turns only)", () => {
  it("speech_sentence events are enqueued live, and finish() does not re-speak the whole answer afterward", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "english" });
    mockStream(makeResult({ speech_text: "Revenue is 1,75,000 rupees this month." }), [
      { type: "display_delta", text: "Revenue is 1,75,000 rupees this month." },
      { type: "speech_sentence", text: "Revenue is one lakh seventy five thousand rupees this month." },
    ]);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "what is this month's revenue");

    // spoken[0] is the immediate ack; spoken[1] is the ONE streamed
    // sentence (queued live via synthesis.enqueue(), which this file's
    // fake speechSynthesis.speak() resolves synchronously) — critically,
    // there must be no THIRD spoken entry re-speaking the whole
    // speech_text, which `speechAlreadyStreamed: true` exists to prevent.
    expect(spoken).toHaveLength(2);
    expect(spoken[1]).toBe("Revenue is one lakh seventy five thousand rupees this month.");
  });

  it("a Hindi/Hinglish turn never streams speech_sentence events and still speaks the whole final answer once", async () => {
    useVoiceStore.setState({ voiceLanguageMode: "hindi" });
    mockStream(makeResult({ speech_text: "आउटस्टैंडिंग ज्यादा है।" }), [{ type: "display_delta", text: "Outstanding zyada hai." }]);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    // Deliberately NOT "outstanding kitna hai" — that exact phrase is a
    // literal deterministic trigger (lib/voice/command-intents.ts) and
    // would navigate to /outstanding without ever reaching Claude.
    await speakAndWait(result, "is customer ka outstanding kyun badh gaya");

    // spoken[0] is the ack; spoken[1] is the whole speech_text spoken in
    // one shot via finish()'s own synthesis.speak() call, exactly as the
    // pre-streaming behavior — no speech_sentence events exist for this
    // language (see agent_core/llm/service.py's _StreamSplitter).
    expect(spoken).toHaveLength(2);
    expect(spoken[1]).toContain("आउटस्टैंडिंग");
  });
});

describe("P — secrets: nothing resembling an API key ever appears in a spoken or displayed result", () => {
  it("no result field ever contains an Anthropic key prefix", async () => {
    mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(JSON.stringify(result.current.lastResult)).not.toMatch(/sk-ant-/);
    expect(spoken.join(" ")).not.toMatch(/sk-ant-/);
  });
});

describe("Q — feedback integration: a Claude-sourced voice answer carries everything submitAiFeedback needs", () => {
  it("aiChatResult is attached so the existing Phase 48/51 feedback fields are derivable", async () => {
    mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    const r = result.current.lastResult;
    expect(r?.aiChatResult?.request_id).toBe("req-voice-1");
    expect(r?.aiChatResult?.tool_calls[0]?.tool_name).toBe("get_outstanding_intelligence");
    expect(r?.aiChatResult?.status).toBe("ok");
  });
});

describe("R — text fallback: the transcript and answer are always available as plain state, speech is optional", () => {
  it("lastResult.responseText is populated even when nothing is ever spoken (voice response disabled)", async () => {
    window.localStorage.setItem("permaweld.voice.responseEnabled", "false");
    mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(result.current.lastResult?.responseText).toBe(makeResult().answer);
    expect(spoken).toHaveLength(0); // never spoken, but the text is still there
  });
});

describe("N — stop speaking / M — replay", () => {
  it("stopSpeaking and replay are exposed and replay re-speaks the same already-fetched answer without a new stream call", async () => {
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(spy).toHaveBeenCalledTimes(1);
    const spokenCountBefore = spoken.length;
    act(() => result.current.replay());
    expect(spy).toHaveBeenCalledTimes(1); // no new fetch
    expect(spoken.length).toBe(spokenCountBefore + 1);
  });

  it("stopSpeaking reliably clears the speaking state", async () => {
    mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    act(() => result.current.stopSpeaking());
    expect(result.current.isSpeaking).toBe(false);
  });
});

describe("E — RBAC: voice never gains more permission than a text request", () => {
  it("the Claude fallback call carries no role/username — those are resolved server-side from the SAME verified JWT the text panel already uses", async () => {
    const spy = mockStream(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    // askBusinessAiStream's own signature (lib/api/ai-chat-stream.ts)
    // takes one options object — history is plain conversational text
    // the user already said/heard in THIS session, conversationId (Phase
    // 66) is an opaque grouping string for the opt-in memory store,
    // currentScreen (Phase 90) is a normalized route label, and
    // voiceLanguage (Generative JARVIS Voice) is a plain language-mode
    // string resolved client-side; none of these is a role or username,
    // so there is structurally no argument here through which the voice
    // hook could smuggle a different role than the server's own
    // JWT-derived one.
    const callArgs = spy.mock.calls[0][0];
    expect(callArgs).not.toHaveProperty("role");
    expect(callArgs).not.toHaveProperty("username");
    expect(callArgs.message).toBe("tell me what is happening with Demo Customer 41");
  });

  it("a role-restricted deterministic intent is still denied through voice exactly as it would be for a click (unchanged permission path)", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "suresh", role: "desk4", name: "Suresh" } });
    const spy = vi.spyOn(aiChatStreamApi, "askBusinessAiStream");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "open sales"); // desk4 is STOCK_ROLES only, not SALES_ROLES

    expect(result.current.lastResult?.executionKind).toBe("denied");
    expect(spy).not.toHaveBeenCalled();
  });
});
