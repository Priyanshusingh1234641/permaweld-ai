import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useVoiceCommands } from "@/hooks/use-voice-commands";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { AiChatResult } from "@/types/ai-chat";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Phase 52 — Voice 2.0. Verifies use-voice-commands.ts's new Claude
// fallback wiring: an unrecognized transcript reaches the SAME
// askBusinessAi() the text Ask Business AI panel already calls (mocked
// here — no real network, no real Claude call), never a second client.
// Known deterministic commands (Section 5) and blocked commands (Section
// 19/29-J) must never reach Claude at all.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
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
    ...overrides,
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
  useVoiceStore.setState({ assistantOpen: false, history: [] });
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

describe("C — Claude routing: unrecognized transcript falls back to the SAME askBusinessAi()", () => {
  it("calls askBusinessAi with the raw transcript and channel 'voice', never a second client", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    // Phase 63 — a 3rd argument (conversational history, [] for a fresh
    // session) is now always sent too; see voice-conversation-mode.test.ts
    // and this file's own RBAC section below for that argument's own
    // dedicated coverage. Phase 66 — a 4th argument (an opaque, randomly
    // generated per-session conversation_id for the new opt-in memory
    // store) is now always sent too; asserted only by shape here, not by
    // exact value — see test_phase66_ai_memory.py for the backend's own
    // consent-gated save behavior this id feeds into.
    expect(spy).toHaveBeenCalledWith("tell me what is happening with Demo Customer 41", "voice", [], expect.stringMatching(/^voice_/));
    expect(result.current.lastResult?.executionKind).toBe("answered");
    expect(result.current.lastResult?.responseText).toBe(makeResult().answer);
  });

  it("D — a multi-tool-shaped natural question is routed the same way (Claude's own tool loop decides which tools to call, not the frontend)", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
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
    const spy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "a brand new unrecognized question");

    expect(spy).toHaveBeenCalledWith("a brand new unrecognized question", "voice", [
      { role: "user", content: "first question" },
      { role: "assistant", content: "first answer" },
      { role: "user", content: "second question" },
      { role: "assistant", content: "second answer" },
    ], expect.stringMatching(/^voice_/));
  });

  it("omits an entry with no real resultSummary (e.g. a denied/blocked command) from history", async () => {
    useVoiceStore.setState({
      history: [{ id: "1", timestamp: "t1", transcript: "make a payment", resultSummary: "", executionKind: "blocked" }],
    });
    const spy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "a brand new unrecognized question");

    expect(spy).toHaveBeenCalledWith("a brand new unrecognized question", "voice", [], expect.stringMatching(/^voice_/));
  });
});

describe("Section 5 — known deterministic commands never reach Claude", () => {
  it("a recognized navigation phrase short-circuits before Claude", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "open sales");
    expect(spy).not.toHaveBeenCalled();
    expect(result.current.lastResult?.executionKind).toBe("navigated");
  });
});

describe("J — action boundary: blocked phrases never reach Claude either", () => {
  it("a blocked payment phrase is refused deterministically, no Claude call", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "make a payment");
    expect(spy).not.toHaveBeenCalled();
    expect(result.current.lastResult?.executionKind).toBe("blocked");
    expect(result.current.lastResult?.responseText).toMatch(/payment|financial transfer/i);
  });
});

describe("F/G — customer identity safety flows through unchanged (Claude's own answer, spoken verbatim)", () => {
  it("an ambiguous-customer clarification from Claude is spoken and displayed exactly as returned", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({ answer: "I found more than one matching customer. Which one do you mean?" })
    );
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me about Hikal");

    expect(result.current.lastResult?.responseText).toBe("I found more than one matching customer. Which one do you mean?");
    expect(spoken[0]).toContain("I found more than one matching customer");
  });
});

describe("H/I — insufficient data / Tally unavailable: Claude's own honest text is spoken as-is, never invented", () => {
  it("an INSUFFICIENT_DATA-shaped answer is spoken and shown verbatim", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({ answer: "Tally data is not connected for this account. That information is not available right now." })
    );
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
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({ answer: "Outstanding is ₹25,00,000 which is 18% higher than last month." })
    );
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "how is hikal doing");

    // Displayed text: verbatim, symbols intact.
    expect(result.current.lastResult?.responseText).toBe("Outstanding is ₹25,00,000 which is 18% higher than last month.");
    // Spoken text: normalized — no raw ₹ or % handed to the TTS engine.
    expect(spoken[0]).not.toContain("₹");
    expect(spoken[0]).not.toContain("%");
    expect(spoken[0]).toContain("percent");
    expect(spoken[0]).toContain("rupees");
  });
});

describe("O — errors: a failed Claude call never crashes the assistant, text stays available", () => {
  it("a rejected askBusinessAi call resolves to a safe error state, not an unhandled exception", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockRejectedValue(new Error("network down"));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    // Avoids "how is business"/"business summary" (daily_summary's own
    // deterministic triggers) so this genuinely exercises the Claude
    // fallback's error path, not a deterministic match.
    await speakAndWait(result, "please tell me the overall health of the company right now");

    expect(result.current.lastResult?.executionKind).toBe("error");
    expect(result.current.lastResult?.responseText).toMatch(/could not reach|ask business ai/i);
  });
});

describe("P — secrets: nothing resembling an API key ever appears in a spoken or displayed result", () => {
  it("no result field ever contains an Anthropic key prefix", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(JSON.stringify(result.current.lastResult)).not.toMatch(/sk-ant-/);
    expect(spoken.join(" ")).not.toMatch(/sk-ant-/);
  });
});

describe("Q — feedback integration: a Claude-sourced voice answer carries everything submitAiFeedback needs", () => {
  it("aiChatResult is attached so the existing Phase 48/51 feedback fields are derivable", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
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
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(result.current.lastResult?.responseText).toBe(makeResult().answer);
    expect(spoken).toHaveLength(0); // never spoken, but the text is still there
  });
});

describe("N — stop speaking / M — replay", () => {
  it("stopSpeaking and replay are exposed and replay re-speaks the same already-fetched answer without a new askBusinessAi call", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    expect(spy).toHaveBeenCalledTimes(1);
    const spokenCountBefore = spoken.length;
    act(() => result.current.replay());
    expect(spy).toHaveBeenCalledTimes(1); // no new fetch
    expect(spoken.length).toBe(spokenCountBefore + 1);
  });

  it("stopSpeaking reliably clears the speaking state", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    act(() => result.current.stopSpeaking());
    expect(result.current.isSpeaking).toBe(false);
  });
});

describe("E — RBAC: voice never gains more permission than a text request", () => {
  it("the Claude fallback call carries no role/username — those are resolved server-side from the SAME verified JWT the text panel already uses", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "tell me what is happening with Demo Customer 41");

    // askBusinessAi's own signature (lib/api/ai-chat.ts) takes
    // (message, channel, history, conversationId) — history is plain
    // conversational text the user already said/heard in THIS session,
    // and conversationId (Phase 66) is an opaque grouping string for the
    // new opt-in memory store; neither is a role or username, so there is
    // structurally no argument here through which the voice hook could
    // smuggle a different role than the server's own JWT-derived one.
    expect(spy).toHaveBeenCalledWith("tell me what is happening with Demo Customer 41", "voice", [], expect.stringMatching(/^voice_/));
    expect(spy.mock.calls[0]).toHaveLength(4);
  });

  it("a role-restricted deterministic intent is still denied through voice exactly as it would be for a click (unchanged permission path)", async () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "suresh", role: "desk4", name: "Suresh" } });
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });
    await speakAndWait(result, "open sales"); // desk4 is STOCK_ROLES only, not SALES_ROLES

    expect(result.current.lastResult?.executionKind).toBe("denied");
    expect(spy).not.toHaveBeenCalled();
  });
});
