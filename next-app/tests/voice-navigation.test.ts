import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { renderHook, waitFor, act } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useVoiceCommands } from "@/hooks/use-voice-commands";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { AiChatResult, UiAction } from "@/types/ai-chat";
import type { SpeechRecognitionLike, SpeechRecognitionResultEvent, SpeechRecognitionErrorEvent } from "@/types/voice";

// Phase 84A — voice-driven navigation. Closes the gap the Phase 83 audit
// flagged and Phase 83A/83B both explicitly deferred: the Claude-fallback
// branch of use-voice-commands.ts received a valid, READ_ONLY ui_action
// (e.g. "open Sigachi Industries' customer page") but never auto-opened
// it — only a tap-required card rendered. This asserts the fix, reusing
// the EXISTING 3-gate Action Registry (isValidUiAction + buildNavigationHref)
// completely unchanged; no new action type, no new executionKind, no
// backend change. Mirrors voice-claude-integration.test.ts's own fake
// speech-recognition harness and tests/use-logout.test.ts's own
// pushMock-before-vi.mock pattern for asserting on router.push.

const pushMock = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: pushMock }),
  // Phase 90 — use-voice-commands.ts now also reads usePathname() to send
  // screen context; a recognized nav-config route keeps every existing
  // assertion in this file (all index-based, never an exact full-args
  // match) unaffected.
  usePathname: () => "/dashboard",
}));

function makeResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: "Here is Demo Customer 23's outstanding position.",
    status: "ok",
    tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 120 }],
    model: "claude-sonnet-5",
    input_tokens: 200,
    output_tokens: 40,
    duration_ms: 900,
    request_id: "req-voice-nav-1",
    ui_actions: [],
    active_context: null,
    speech_text: null,
    ...overrides,
  };
}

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
      u.onstart?.();
      u.onend?.();
    },
    cancel: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
  };
}

function wrapper({ children }: { children: React.ReactNode }) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return React.createElement(QueryClientProvider, { client: queryClient }, children);
}

beforeEach(() => {
  pushMock.mockClear();
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  useVoiceStore.setState({ assistantOpen: false, history: [] });
  window.localStorage.clear();
  installFakeSpeechRecognition();
  installFakeSpeechSynthesis();
});

afterEach(() => {
  vi.restoreAllMocks();
});

async function speakAndWait(result: { current: ReturnType<typeof useVoiceCommands> }, transcript: string) {
  act(() => result.current.startListening());
  act(() => FakeSpeechRecognition.lastInstance!.speak(transcript));
  await waitFor(() => expect(result.current.lastResult).not.toBeNull());
}

const OPEN_CUSTOMER_ACTION: UiAction = { type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cid_1", display_name: "Demo Customer 23" }, risk_level: "READ_ONLY" };
const OPEN_OUTSTANDING_ACTION: UiAction = { type: "OPEN_OUTSTANDING", parameters: {}, risk_level: "READ_ONLY" };
const PDF_ACTION: UiAction = { type: "GENERATE_QUOTATION_PDF", parameters: { quote_no: "Q-5", download_url: "/api/quotation/download/Q-5" }, risk_level: "READ_ONLY" };

describe("Phase 84A — voice auto-navigates a Claude-fallback ui_action", () => {
  it("auto-navigates to the exact real route for a parameterized action (OPEN_CUSTOMER)", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ ui_actions: [OPEN_CUSTOMER_ACTION] }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "open Sigachi Industries' customer page");

    expect(pushMock).toHaveBeenCalledWith("/customer-lookup?customer=Sigachi%20Industries%20Limited");
    expect(result.current.lastResult?.targetRoute).toBe("/customer-lookup?customer=Sigachi%20Industries%20Limited");
    // executionKind deliberately stays "answered" — no new enum value,
    // so voice-feedback.tsx's existing gate keeps working unchanged.
    expect(result.current.lastResult?.executionKind).toBe("answered");
  });

  it("auto-navigates for a flat (no-parameter) action (OPEN_OUTSTANDING)", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ ui_actions: [OPEN_OUTSTANDING_ACTION] }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "what is our outstanding position");

    expect(pushMock).toHaveBeenCalledWith("/outstanding");
  });

  it("never auto-navigates (and never calls router.push) for a PDF/download action — browser security requires a real user gesture", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ ui_actions: [PDF_ACTION] }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "generate the quotation PDF");

    expect(pushMock).not.toHaveBeenCalled();
    expect(result.current.lastResult?.targetRoute).toBeNull();
  });

  it("navigates only to the FIRST navigable action when several are returned in one turn", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ ui_actions: [OPEN_CUSTOMER_ACTION, OPEN_OUTSTANDING_ACTION] }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    // Verified against the real matcher (lib/voice/command-matcher.ts) to
    // return "unknown" — this transcript must reach the Claude fallback,
    // never a deterministic intent.
    await speakAndWait(result, "open Sigachi and also give me the collection numbers");

    expect(pushMock).toHaveBeenCalledTimes(1);
    expect(pushMock).toHaveBeenCalledWith("/customer-lookup?customer=Sigachi%20Industries%20Limited");
  });

  it("skips a malformed ui_action (fails the frontend's own independent isValidUiAction gate) and never navigates on it", async () => {
    const malformed = { type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cid_1" }, risk_level: "READ_ONLY" } as UiAction; // missing display_name
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ ui_actions: [malformed] }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "open this customer");

    expect(pushMock).not.toHaveBeenCalled();
  });

  it("never navigates at all when the answer carries no ui_action — plain Q&A is unaffected", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult({ ui_actions: [] }));
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    // Verified "unknown" against the real matcher.
    await speakAndWait(result, "how is our financial health looking");

    expect(pushMock).not.toHaveBeenCalled();
    expect(result.current.lastResult?.responseText).toBe(makeResult().answer);
  });

  it("a deterministic (non-Claude) navigation intent still works exactly as before — not affected by this change", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    // "open dashboard" is a plain navigation-kind intent (no data fetch
    // involved) — a clean way to prove this phase never touched the
    // deterministic-matcher path at all.
    await speakAndWait(result, "open dashboard");

    expect(spy).not.toHaveBeenCalled();
    expect(pushMock).toHaveBeenCalledWith("/dashboard");
    expect(result.current.lastResult?.executionKind).toBe("navigated");
  });

  it("a blocked intent (e.g. a payment phrase) never reaches Claude and never navigates — write actions stay unreachable from voice", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    // Verified against the real matcher: matches blocked_payment, not Claude.
    await speakAndWait(result, "make a payment");

    expect(spy).not.toHaveBeenCalled();
    expect(pushMock).not.toHaveBeenCalled();
    expect(result.current.lastResult?.executionKind).toBe("blocked");
  });
});

// ---------------------------------------------------------------------------
// Phase 88 — multi-turn chains at the voice-hook level. Phase 83B already
// proves the BACKEND resolves "its"/"that customer" deterministically via
// agent_core/llm/conversation_context.py (tests/test_phase83b_entity_
// context.py, including a real live-verified chain). What no test covered
// until now is the FRONTEND's own contribution across a real multi-turn
// session: does each turn's returned ui_action correctly drive navigation
// in sequence, using the SAME stable conversationId the backend keys
// context on, with no stale state leaking from one turn into the next?
// Each turn here re-mocks askBusinessAi per call (mockResolvedValueOnce)
// against the SAME renderHook instance — conversationIdRef is a stable
// ref for the hook's lifetime, exactly mirroring one real voice session.
// ---------------------------------------------------------------------------
const SIGACHI_OUTSTANDING_RESULT = makeResult({
  answer: "Demo Customer 23 currently has no outstanding recorded.",
  tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 110 }],
  ui_actions: [OPEN_OUTSTANDING_ACTION],
});
const SIGACHI_CUSTOMER_PAGE_RESULT = makeResult({
  answer: "Here is Demo Customer 23's sales history.",
  tool_calls: [{ tool_name: "get_customer_360", status: "executed", duration_ms: 95 }],
  ui_actions: [OPEN_CUSTOMER_ACTION],
});
const STEER_CUSTOMER_PAGE_RESULT = makeResult({
  answer: "Here is Demo Customer 11's outstanding position.",
  tool_calls: [{ tool_name: "get_customer_360", status: "executed", duration_ms: 102 }],
  ui_actions: [{ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cid_2", display_name: "Demo Customer 11" }, risk_level: "READ_ONLY" }],
});
const AMBIGUOUS_RESULT = makeResult({
  answer: "Sir, I found more than one possible match — could you confirm the exact customer?",
  tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 88 }],
  ui_actions: [],
});

describe("Phase 88 — multi-turn voice chains (frontend's role in context continuity)", () => {
  it("turn 1 opens the correct screen for a customer's outstanding request, and turn 2's 'its sales history' follow-up navigates to the SAME verified customer", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    spy.mockResolvedValueOnce(SIGACHI_OUTSTANDING_RESULT);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "show Sigachi Industries outstanding");
    expect(pushMock).toHaveBeenNthCalledWith(1, "/outstanding");

    spy.mockResolvedValueOnce(SIGACHI_CUSTOMER_PAGE_RESULT);
    // "show its sales history" was deliberately avoided here — it
    // contains the bare word "sales", which the deterministic matcher's
    // own "sales" navigation trigger matches as a whole word, bypassing
    // Claude entirely (verified against the real matcher). This phrasing
    // carries the identical intent without that collision.
    await speakAndWait(result, "give me its complete profile");
    expect(pushMock).toHaveBeenNthCalledWith(2, "/customer-lookup?customer=Sigachi%20Industries%20Limited");

    // Both turns carried the exact same conversation_id — the one real
    // channel Phase 83B's backend context store is keyed on. The
    // frontend's only job is to keep sending it unchanged; it does.
    const firstConvId = spy.mock.calls[0][3];
    const secondConvId = spy.mock.calls[1][3];
    expect(firstConvId).toEqual(secondConvId);
    expect(firstConvId).toMatch(/^voice_/);
  });

  it("switching to a different customer mid-conversation navigates to the NEW customer, never the previous one", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    spy.mockResolvedValueOnce(SIGACHI_CUSTOMER_PAGE_RESULT);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "open Sigachi Industries' customer page");
    expect(pushMock).toHaveBeenNthCalledWith(1, "/customer-lookup?customer=Sigachi%20Industries%20Limited");

    spy.mockResolvedValueOnce(STEER_CUSTOMER_PAGE_RESULT);
    await speakAndWait(result, "now show Demo Customer 11 instead");
    expect(pushMock).toHaveBeenNthCalledWith(2, "/customer-lookup?customer=Steer%20Engineering%20Private%20Limited");

    // The second navigation must never be a no-op repeat of the first.
    expect(pushMock.mock.calls[1][0]).not.toBe(pushMock.mock.calls[0][0]);
  });

  it("an ambiguous follow-up after an established customer never navigates at all — and never silently re-navigates to the previous customer", async () => {
    const spy = vi.spyOn(aiChatApi, "askBusinessAi");
    spy.mockResolvedValueOnce(SIGACHI_CUSTOMER_PAGE_RESULT);
    const { result } = renderHook(() => useVoiceCommands(), { wrapper });

    await speakAndWait(result, "open Sigachi Industries' customer page");
    expect(pushMock).toHaveBeenCalledTimes(1);

    spy.mockResolvedValueOnce(AMBIGUOUS_RESULT);
    await speakAndWait(result, "show its outstanding");
    // No second navigation of any kind — neither a fresh one nor a stale
    // repeat of Sigachi's own href from turn 1.
    expect(pushMock).toHaveBeenCalledTimes(1);
    expect(result.current.lastResult?.targetRoute).toBeNull();
    expect(result.current.lastResult?.responseText).toContain("more than one possible match");
  });
});
