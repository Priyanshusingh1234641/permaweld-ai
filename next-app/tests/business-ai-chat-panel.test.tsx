import { afterEach, describe, expect, it, vi } from "vitest";
import { screen } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { BusinessAiChatPanel } from "@/components/dashboard/business-ai-chat-panel";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { AiChatResult } from "@/types/ai-chat";

// Phase 90 — the panel now also reads usePathname() (lib/screen-context.ts)
// to send normalized screen context alongside every askBusinessAi() call.
// "/dashboard" is a real nav-config.ts route, so it normalizes unchanged.
vi.mock("next/navigation", () => ({
  usePathname: () => "/dashboard",
}));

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
    ui_actions: [],
    active_context: null,
    speech_text: null,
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

  it("MASTER TASK v3, Item 9 — thumbs-up feedback includes the real answer text", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const feedbackSpy = vi.spyOn(aiChatApi, "submitAiFeedback").mockResolvedValue({ status: "recorded", feedback_id: "fb_1" });

    renderWithQueryClient(<BusinessAiChatPanel />);
    const input = screen.getByPlaceholderText(/Steer Engineering/);
    await user.type(input, "What is Acme Ltd's outstanding?");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText("Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.");

    await user.click(screen.getByRole("button", { name: "Correct" }));

    expect(feedbackSpy).toHaveBeenCalledWith(
      expect.objectContaining({ answer: "Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.", accepted: true })
    );
  });

  it("MASTER TASK v3, Item 9 — thumbs-down with a comment sends both the answer and the explanation", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const feedbackSpy = vi.spyOn(aiChatApi, "submitAiFeedback").mockResolvedValue({ status: "recorded", feedback_id: "fb_2" });

    renderWithQueryClient(<BusinessAiChatPanel />);
    const input = screen.getByPlaceholderText(/Steer Engineering/);
    await user.type(input, "What is Acme Ltd's outstanding?");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText("Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.");

    await user.click(screen.getByRole("button", { name: "Incorrect" }));
    const commentBox = screen.getByPlaceholderText(/what was wrong/i);
    await user.type(commentBox, "Named the wrong customer");
    await user.click(screen.getByRole("button", { name: /send/i }));

    expect(feedbackSpy).toHaveBeenCalledWith(
      expect.objectContaining({
        answer: "Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.",
        accepted: false,
        explanation: "Named the wrong customer",
      })
    );
    expect(await screen.findByText(/thank you/i)).toBeInTheDocument();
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

  // Phase 83B Section 19 — the optional "Context: X" indicator, read
  // straight off the most recent turn's own active_context.
  it("shows a Context indicator once a turn resolves an active customer", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({ active_context: { active_customer: { customer_name: "ABC Engineers", canonical_customer_id: "cust_1", confidence: "VERIFIED", source: "get_customer_360" }, active_document: null, active_view: "customer_lookup" } })
    );

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "ABC Engineers outstanding?");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(await screen.findByText(/Context: ABC Engineers/)).toBeInTheDocument();
  });

  it("shows no Context indicator when nothing is active", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "How is business?");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText("Outstanding for Acme Ltd is Rs 5,00,000 as of the latest data.");

    expect(screen.queryByText(/^Context:/)).not.toBeInTheDocument();
  });

  it("does not submit an empty question", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    renderWithQueryClient(<BusinessAiChatPanel />);
    const button = screen.getByRole("button", { name: /ask/i });
    expect(button).toBeDisabled();
    expect(aiChatApi.askBusinessAi).not.toHaveBeenCalled();
  });

  // ---------------------------------------------------------------------
  // Phase 72 — typed ui_action rendering. The panel must render a real
  // affordance for a server-validated action and must NEVER render
  // anything for a malformed one (isValidUiAction is the frontend's own
  // independent gate, re-checked here, not trusted from the mock alone).
  // ---------------------------------------------------------------------
  it("renders a navigation action as a real link to the existing target page", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({
        ui_actions: [{ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cust_1", display_name: "ABC Engineers" }, risk_level: "READ_ONLY" }],
      })
    );

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "ABC Engineers outstanding?");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    const link = await screen.findByRole("link", { name: /Open customer: ABC Engineers/ });
    expect(link).toHaveAttribute("href", "/customer-lookup?customer=ABC%20Engineers");
  });

  it("renders a PDF action as a button, never auto-downloads without a click", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({
        ui_actions: [{ type: "GENERATE_QUOTATION_PDF", parameters: { quote_no: "Q-22", download_url: "/api/quotation/download/Q-22" }, risk_level: "READ_ONLY" }],
      })
    );
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "Quotation Q-22 PDF?");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    expect(await screen.findByRole("button", { name: /Generate PDF: Quotation Q-22/ })).toBeInTheDocument();
  });

  it("renders nothing for a malformed ui_action (missing required parameter) — the frontend's own independent gate", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(
      makeResult({
        // @ts-expect-error — deliberately malformed to prove the frontend
        // never trusts an action shape without re-validating it itself.
        ui_actions: [{ type: "OPEN_CUSTOMER", parameters: { canonical_customer_id: "cust_1" }, risk_level: "READ_ONLY" }],
      })
    );
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "hi");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText(makeResult().answer);

    expect(screen.queryByText(/Open customer/)).not.toBeInTheDocument();
  });

  it("renders nothing when there are no ui_actions — no empty action row", async () => {
    vi.spyOn(aiChatApi, "askBusinessAi").mockResolvedValue(makeResult());
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();

    renderWithQueryClient(<BusinessAiChatPanel />);
    await user.type(screen.getByPlaceholderText(/Steer Engineering/), "hi");
    await user.click(screen.getByRole("button", { name: /ask/i }));
    await screen.findByText(makeResult().answer);

    expect(screen.queryByRole("link")).not.toBeInTheDocument();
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
      expect(aiChatApi.askBusinessAi).toHaveBeenCalledWith("What is Acme's outstanding?", "text", [], expect.stringMatching(/^text_/), "/dashboard");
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
      ], expect.stringMatching(/^text_/), "/dashboard");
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

      expect(aiChatApi.askBusinessAi).toHaveBeenLastCalledWith("second question", "text", [], expect.stringMatching(/^text_/), "/dashboard");
    });
  });
});
