import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { VoiceFeedback } from "@/components/voice/voice-feedback";
import * as aiChatApi from "@/lib/api/ai-chat";
import type { VoiceCommandResult } from "@/types/voice";
import type { AiChatResult } from "@/types/ai-chat";

// Phase 52 Section 27/29-Q — a voice-sourced Claude answer must be able to
// produce the SAME feedback/evaluation metadata (agent_core/llm/feedback.py,
// Phase 48/51) a text answer already does, via the existing submitAiFeedback().

function answeredResult(overrides: Partial<AiChatResult> = {}): VoiceCommandResult {
  return {
    transcript: "tell me about Demo Customer 41",
    recognized: true,
    matchedIntentId: null,
    targetRoute: null,
    permission: null,
    executionKind: "answered",
    responseText: "Demo Customer 41 has an outstanding of twenty five lakh rupees.",
    aiChatResult: {
      answer: "Demo Customer 41 has an outstanding of twenty five lakh rupees.",
      status: "ok",
      tool_calls: [{ tool_name: "get_outstanding_intelligence", status: "executed", duration_ms: 80 }],
      model: "claude-sonnet-5",
      input_tokens: 150,
      output_tokens: 30,
      duration_ms: 700,
      request_id: "req-voice-fb-1",
      ui_actions: [],
      active_context: null,
      speech_text: null,
      ...overrides,
    },
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("VoiceFeedback", () => {
  it("renders nothing for a non-'answered' result (e.g. a deterministic navigation)", () => {
    const { container } = render(
      <VoiceFeedback
        result={{
          transcript: "open sales",
          recognized: true,
          matchedIntentId: "sales",
          targetRoute: "/sales",
          permission: { allowed: true },
          executionKind: "navigated",
          responseText: "Opening Sales...",
        }}
      />
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("shows thumbs up / needs clarification / thumbs down for a real Claude-sourced voice answer", () => {
    render(<VoiceFeedback result={answeredResult()} />);
    expect(screen.getByLabelText("Correct")).toBeInTheDocument();
    expect(screen.getByLabelText("Needs clarification")).toBeInTheDocument();
    expect(screen.getByLabelText("Incorrect")).toBeInTheDocument();
  });

  it("submits real feedback carrying the transcript as the question and the real tool/telemetry fields — the same shape the text panel submits", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const spy = vi.spyOn(aiChatApi, "submitAiFeedback").mockResolvedValue({ status: "recorded", feedback_id: "fb_1" });

    render(<VoiceFeedback result={answeredResult()} />);
    await user.click(screen.getByLabelText("Correct"));

    expect(spy).toHaveBeenCalledWith(
      expect.objectContaining({
        question: "tell me about Demo Customer 41",
        toolsUsed: ["get_outstanding_intelligence"],
        groundedAnswerStatus: "ok",
        accepted: true,
        issueCategory: "CORRECT",
        requestId: "req-voice-fb-1",
      })
    );
    expect(await screen.findByText(/thanks for the feedback/i)).toBeInTheDocument();
  });

  it("a failed feedback submission never breaks the UI (courtesy signal only)", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    vi.spyOn(aiChatApi, "submitAiFeedback").mockRejectedValue(new Error("network"));

    render(<VoiceFeedback result={answeredResult()} />);
    await user.click(screen.getByLabelText("Correct"));

    expect(await screen.findByText(/thanks for the feedback/i)).toBeInTheDocument();
  });

  it("never renders an API key or internal prompt text", () => {
    render(<VoiceFeedback result={answeredResult()} />);
    expect(screen.queryByText(/sk-ant-/)).not.toBeInTheDocument();
    expect(screen.queryByText(/system prompt/i)).not.toBeInTheDocument();
  });
});
