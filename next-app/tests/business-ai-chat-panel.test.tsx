import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { BusinessAiChatPanel } from "@/components/dashboard/business-ai-chat-panel";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { AiChatResult } from "@/types/ai-chat";

// Phase 42 — the chat panel only ever renders what the (mocked) real
// backend returned — question, final answer, status, and which real tools
// were used. Never internal prompts, API keys, or raw tool payloads.

function makeResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: "Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.",
    status: "ok",
    tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 120 }],
    model: "claude-sonnet-5",
    input_tokens: 200,
    output_tokens: 40,
    duration_ms: 900,
    request_id: "req-1",
    ...overrides,
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("BusinessAiChatPanel", () => {
  it("shows the question and grounded answer after asking", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    renderWithQueryClient(<BusinessAiChatPanel />);
    const input = screen.getByPlaceholderText(/Steer Engineering/);
    await user.type(input, "What is Acme Ltd's outstanding?");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(await screen.findByText("What is Acme Ltd's outstanding?")).toBeInTheDocument();
    expect(await screen.findByText("Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.")).toBeInTheDocument();
    expect(screen.getByText("get_outstanding_intelligence")).toBeInTheDocument();
  });

  it("shows the honest unavailable message without crashing when the AI is down", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({ status: "unavailable", answer: "AI assistant is temporarily unavailable. Existing business intelligence remains available.", tool_calls: [], model: null })
    );

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "How is business?");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(await screen.findByText(/temporarily unavailable/)).toBeInTheDocument();
    expect(screen.getByText("AI unavailable")).toBeInTheDocument();
  });

  it("never renders an API key, raw prompt, or internal tool arguments", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "hello");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText("Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.");

    expect(screen.queryByText(/sk-ant-/)).not.toBeInTheDocument();
    expect(screen.queryByText(/system prompt/i)).not.toBeInTheDocument();
  });

  it("does not submit an empty question", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    renderWithQueryClient(<BusinessAiChatPanel />);
    const button = screen.getByRole("button", { name: /ask/i });
    expect(button).toBeDisabled();
    expect(aiChatApi.askBusinessAi).not.toHaveBeenCalled();
  });

  // Phase 63 — conversational context: a follow-up question sends the
  // prior answered turn(s) as history, so the backend can resolve "and
  // last month?"-style references without the user repeating the customer
  // or period.
  describe("conversational history (Phase 63)", () => {
    it("the first question is asked with no history", async () => {
      const { default: userEvent } = await import("@testing-library/user-event");
      const user = userEvent.setup();
      vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

      renderWithQueryClient(<BusinessAiChatPanel />);
      await user.type(screen.getByPlaceholderText(/Steer Engineering/), "What is Acme's outstanding?");
      await user.click(screen.getByRole("button", { name: /ask/i }));
      await screen.findByText("What is Acme's outstanding?");

      // Phase 66 — a 4th argument (an opaque per-panel-mount
      // conversation_id for the new opt-in memory store) is now always
      // sent too.
      expect(aiChatApi.askBusinessAi).toHaveBeenCalledWith("What is Acme's outstanding?", "text", [], expect.stringMatching(/^text_/));
    });

    it("a follow-up question sends the prior answered turn as history", async () => {
      const { default: userEvent } = await import("@testing-library/user-event");
      const user = userEvent.setup();
      vi.spyOn(aiChatApi, "askBusinessAi")
        .mockResolvedValueOnce(makeResult({ answer: "Acme's outstanding is Rs 5,00,000." }))
        .mockResolvedValueOnce(makeResult({ answer: "Last month it was Rs 4,50,000." }));

      renderWithQueryClient(<BusinessAiChatPanel />);
      const input = screen.getByPlaceholderText(/Steer Engineering/);

      await user.type(input, "What is Acme's outstanding?");
      await user.click(screen.getByRole("button", { name: /ask/i }));
      await screen.findByText("Acme's outstanding is Rs 5,00,000.");

      await user.type(input, "And what about last month?");
      await user.click(screen.getByRole("button", { name: /ask/i }));
      await screen.findByText("Last month it was Rs 4,50,000.");

      expect(aiChatApi.askBusinessAi).toHaveBeenLastCalledWith("And what about last month?", "text", [
        { role: "user", content: "What is Acme's outstanding?" },
        { role: "assistant", content: "Acme's outstanding is Rs 5,00,000." },
      ], expect.stringMatching(/^text_/));
    });

    it("an errored turn is never included in history (no real answer to carry forward)", async () => {
      const { default: userEvent } = await import("@testing-library/user-event");
      const user = userEvent.setup();
      vi.spyOn(aiChatApi, "askBusinessAi").mockRejectedValueOnce(new Error("network down")).mockResolvedValueOnce(makeResult());

      renderWithQueryClient(<BusinessAiChatPanel />);
      const input = screen.getByPlaceholderText(/Steer Engineering/);

      await user.type(input, "first question");
      await user.click(screen.getByRole("button", { name: /ask/i }));
      await screen.findByText(/network down/);

      await user.type(input, "second question");
      await user.click(screen.getByRole("button", { name: /ask/i }));
      await screen.findByText(makeResult().answer);

      expect(aiChatApi.askBusinessAi).toHaveBeenLastCalledWith("second question", "text", [], expect.stringMatching(/^text_/));
    });
  });
});
