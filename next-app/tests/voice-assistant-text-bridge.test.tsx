import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { VoiceAssistant } from "@/components/voice/voice-assistant";
import { useAuthStore } from "@/stores/auth-store";
import { useVoiceStore } from "@/stores/voice-store";
import * as aiChatStreamApi from "@/lib/api/ai-chat-stream";
import type { AiChatStreamEvent } from "@/lib/api/ai-chat-stream";
import type { AiChatResult } from "@/types/ai-chat";

// Unify-the-assistant fix — stores/voice-store.ts's submitTextQuestion()/
// pendingTextQuestion is the ONE bridge a component with no access to the
// single lifted useVoiceConversation() instance (the header bar's "Ask
// Permaweld AI…" input, Command Deck's ?ask= param) uses to run a typed
// question through the exact same real pipeline a spoken command uses —
// this is what that bridge actually does, end to end, through the real,
// globally-mounted VoiceAssistant component (not a mocked hook, matching
// tests/voice-assistant-global-hologram.test.tsx's own convention).
//
// Also recovers the ui_action rendering coverage that lived on the now-
// deleted VoiceConversationPanel (a second, duplicate panel this same
// phase removed) — VoiceAssistant renders ui_actions from lastResult the
// identical way that component used to, so the same scenario is
// re-asserted here, against the real shared panel instead.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  usePathname: () => "/dashboard",
}));

function makeResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: "ABC Engineers currently has an outstanding of ₹12 lakh.",
    status: "ok",
    tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 110 }],
    model: "claude-sonnet-5",
    input_tokens: 150,
    output_tokens: 30,
    duration_ms: 600,
    request_id: "req-bridge-1",
    ui_actions: [],
    active_context: null,
    speech_text: null,
    ...overrides,
  };
}

async function* oneEventStream(events: AiChatStreamEvent[]): AsyncGenerator<AiChatStreamEvent> {
  for (const event of events) yield event;
}

function mockStream(result: AiChatResult) {
  return vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockResolvedValue(oneEventStream([{ type: "done", ...result }]));
}

function renderAssistant() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(React.createElement(QueryClientProvider, { client: queryClient }, React.createElement(VoiceAssistant)));
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "priya", role: "md", name: "Priya" } });
  useVoiceStore.setState({ assistantOpen: false, pendingTextQuestion: null, history: [], recognitionOwnerId: null });
});

afterEach(() => {
  vi.restoreAllMocks();
});

describe("VoiceAssistant — pendingTextQuestion bridge (unify-the-assistant fix)", () => {
  it("submitTextQuestion opens the panel and runs the question through the real handleTranscript pipeline", async () => {
    mockStream(makeResult());
    renderAssistant();

    useVoiceStore.getState().submitTextQuestion("What is outstanding for ABC Engineers?");

    expect(useVoiceStore.getState().assistantOpen).toBe(true);
    // Waits for the full turn to resolve first (the answer only ever
    // appears once finish() has recorded the whole turn into history);
    // the question is then a synchronous check against that same,
    // already-settled history entry — avoids a transient-bubble timing
    // race against the live, in-flight rendering of the question alone.
    await screen.findByText(/ABC Engineers currently has an outstanding/);
    expect(screen.getByText("What is outstanding for ABC Engineers?")).toBeInTheDocument();
  });

  it("clears pendingTextQuestion immediately — it is never replayed on a later render", async () => {
    mockStream(makeResult());
    renderAssistant();

    useVoiceStore.getState().submitTextQuestion("Show me sales for last month");

    await waitFor(() => expect(useVoiceStore.getState().pendingTextQuestion).toBeNull());
  });

  it("renders a real ui_action card from the answer the bridged question produced", async () => {
    mockStream(
      makeResult({
        answer: "Here is ABC Engineers' profile.",
        ui_actions: [{ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cust_1", display_name: "ABC Engineers" }, risk_level: "READ_ONLY" }],
      })
    );
    renderAssistant();

    useVoiceStore.getState().submitTextQuestion("ABC Engineers profile?");

    const link = await screen.findByRole("link", { name: /Open customer: ABC Engineers/ });
    expect(link).toHaveAttribute("href", "/customer-lookup?customer=ABC%20Engineers");
  });

  it("a second submitTextQuestion while a turn is already in flight is ignored, never overlapping turns", async () => {
    let resolveFirst: ((value: AsyncGenerator<AiChatStreamEvent>) => void) | undefined;
    vi.spyOn(aiChatStreamApi, "askBusinessAiStream").mockImplementation(
      () => new Promise((resolve) => (resolveFirst = resolve))
    );
    renderAssistant();

    useVoiceStore.getState().submitTextQuestion("first question");
    await screen.findByText("first question");
    useVoiceStore.getState().submitTextQuestion("second question");

    // The second call is dropped (runTyped's own pendingTranscript guard)
    // — only the first question's bubble exists while that turn is
    // still in flight.
    expect(screen.queryByText("second question")).not.toBeInTheDocument();

    resolveFirst!(oneEventStream([{ type: "done", ...makeResult({ answer: "first answer" }) }]));
    expect(await screen.findByText("first answer")).toBeInTheDocument();
  });
});
