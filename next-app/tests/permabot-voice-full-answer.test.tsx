import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { VoiceTranscript } from "@/components/voice/voice-transcript";
import type { VoiceCommandResult } from "@/types/voice";
import type { AiChatResult } from "@/types/ai-chat";

// PermaBot analyst mode, 2026-12-13 — the DISPLAY half of the voice fix.
//
// Even once the routing bug was fixed and a real analysis answer started
// reaching the voice panel, this component rendered it as a bare
// {responseText} string inside a one-line flex span sized for "Opening
// Sales..." — so a markdown table arrived as a wall of literal `|`
// pipes. The owner's instruction is that voice shows "the full answer +
// chart on screen" while only the spoken half is short, so an answered
// turn now renders through the SAME AnswerBody the text panel uses.

// A realistic analysis answer: summary, a table, a suggestions heading,
// and the "How calculated" line — the shape the backend's
// ANALYSIS_MODE_NOTE actually asks for.
const ANALYSIS_ANSWER = `Sales are **up** 8.3% like-for-like, not down.

| Period | Sales |
|---|---|
| 1 Apr - 9 Dec 2025 | ₹7,97,81,222 |
| 1 Apr - 9 Dec 2026 | ₹8,63,91,585 |

**Suggestions**

- Follow up the open quotation with BEML LTD - KGF, ₹5,46,159.

How calculated: v_sales_vouchers, like-for-like Apr-9 Dec · Tally data up to 9 December 2026`;

const CHART_SPEC = {
  chart_type: "line",
  title: "Sales by month, FY 2026-27",
  unit: "rupees",
  labels: ["2026-04", "2026-05", "2026-06"],
  values: [10000000, 12500000, 9800000],
  source: "v_sales_vouchers, FY 2026-27, grouped by month",
};

function makeAiChatResult(overrides: Partial<AiChatResult> = {}): AiChatResult {
  return {
    answer: ANALYSIS_ANSWER,
    status: "ok",
    tool_calls: [{ tool_name: "run_analytics_sql", status: "executed", duration_ms: 120 }],
    model: "claude-sonnet-5",
    input_tokens: 4000,
    output_tokens: 700,
    duration_ms: 18000,
    request_id: "req-voice-analysis",
    ui_actions: [],
    charts: [CHART_SPEC],
    active_context: null,
    // The short spoken half — deliberately NOT what is shown on screen.
    speech_text: "सेल्स असल में बढ़ी हैं, घटी नहीं। लगभग 8.64 करोड़ बनाम 7.98 करोड़। बाकी detail screen पर है।",
    ...overrides,
  };
}

function makeAnsweredResult(aiChatResult: AiChatResult): VoiceCommandResult {
  return {
    transcript: "why did sales drop compared to last year",
    recognized: true,
    matchedIntentId: null,
    targetRoute: null,
    permission: null,
    executionKind: "answered",
    responseText: aiChatResult.answer,
    aiChatResult,
  };
}

describe("a spoken question's full answer is shown on screen", () => {
  it("renders the markdown table as a real table, not literal pipes", () => {
    render(<VoiceTranscript state="success" transcript="why did sales drop compared to last year" lastResult={makeAnsweredResult(makeAiChatResult())} role="md" />);

    const table = document.querySelector("table");
    expect(table).not.toBeNull();
    expect(screen.getByText("1 Apr - 9 Dec 2026")).toBeTruthy();
    expect(screen.getByText("₹8,63,91,585")).toBeTruthy();
    // The exact failure this fixes: a raw pipe row rendered as text.
    expect(screen.queryByText(/\|---\|---\|/)).toBeNull();
  });

  it("renders the suggestions section and the How calculated line", () => {
    render(<VoiceTranscript state="success" transcript="why did sales drop" lastResult={makeAnsweredResult(makeAiChatResult())} role="md" />);
    expect(screen.getByText("Suggestions")).toBeTruthy();
    expect(screen.getByText(/Follow up the open quotation with BEML LTD - KGF/)).toBeTruthy();
    expect(screen.getByText(/How calculated: v_sales_vouchers/)).toBeTruthy();
  });

  it("renders bold markdown as bold rather than asterisks", () => {
    render(<VoiceTranscript state="success" transcript="why did sales drop" lastResult={makeAnsweredResult(makeAiChatResult())} role="md" />);
    expect(screen.getByText("up").tagName).toBe("STRONG");
    expect(screen.queryByText(/\*\*up\*\*/)).toBeNull();
  });

  it("renders the turn's chart alongside the answer", () => {
    render(<VoiceTranscript state="success" transcript="show me the monthly sales trend" lastResult={makeAnsweredResult(makeAiChatResult())} role="md" />);
    expect(screen.getByText("Sales by month, FY 2026-27")).toBeTruthy();
    expect(document.querySelector("figure")).not.toBeNull();
  });

  it("never renders the spoken half on screen", () => {
    // speech_text is for the TTS engine. Putting Devanagari + rounded
    // figures on screen next to the exact ones would be confusing and is
    // not what the owner asked for.
    render(<VoiceTranscript state="success" transcript="sales kam kyun hui" lastResult={makeAnsweredResult(makeAiChatResult())} role="md" />);
    expect(screen.queryByText(/बाकी detail screen पर है/)).toBeNull();
  });
});

describe("non-answered turns are untouched", () => {
  function makeNavigationResult(): VoiceCommandResult {
    return {
      transcript: "open sales",
      recognized: true,
      matchedIntentId: "sales",
      targetRoute: "/sales",
      permission: null,
      executionKind: "navigated",
      responseText: "✅ Opening Sales...",
    };
  }

  it("still shows a navigation outcome as the single-line status it always was", () => {
    render(<VoiceTranscript state="success" transcript="open sales" lastResult={makeNavigationResult()} role="md" />);
    expect(screen.getByText("✅ Opening Sales...")).toBeTruthy();
    // No answer panel, no chart — a navigation turn has no answer body.
    expect(document.querySelector("table")).toBeNull();
    expect(document.querySelector("figure")).toBeNull();
  });

  it("still shows a permission denial as before", () => {
    render(
      <VoiceTranscript
        state="permission-denied"
        transcript="show outstanding"
        lastResult={{
          transcript: "show outstanding",
          recognized: true,
          matchedIntentId: "outstanding",
          targetRoute: "/outstanding",
          permission: { allowed: false, deniedMessage: "You don't have permission to access this section." },
          executionKind: "denied",
          responseText: "You don't have permission to access this section.",
        }}
        role="desk4"
      />
    );
    expect(screen.getByText("You don't have permission to access this section.")).toBeTruthy();
  });
});

describe("degradation", () => {
  it("falls back to responseText when the turn carries no aiChatResult", () => {
    render(
      <VoiceTranscript
        state="success"
        transcript="why did sales drop"
        lastResult={{
          transcript: "why did sales drop",
          recognized: true,
          matchedIntentId: null,
          targetRoute: null,
          permission: null,
          executionKind: "answered",
          responseText: "Sales are up 8.3% like-for-like.",
        }}
        role="md"
      />
    );
    expect(screen.getByText("Sales are up 8.3% like-for-like.")).toBeTruthy();
  });

  it("drops an invalid chart spec without losing the answer text", () => {
    render(
      <VoiceTranscript
        state="success"
        transcript="why did sales drop"
        lastResult={makeAnsweredResult(makeAiChatResult({ charts: [{ ...CHART_SPEC, chart_type: "scatter" }] }))}
        role="md"
      />
    );
    expect(document.querySelector("figure")).toBeNull();
    expect(screen.getByText("₹8,63,91,585")).toBeTruthy();
  });

  it("handles a turn with no charts key at all", () => {
    const result = makeAiChatResult();
    delete (result as Partial<AiChatResult>).charts;
    render(<VoiceTranscript state="success" transcript="why did sales drop" lastResult={makeAnsweredResult(result)} role="md" />);
    expect(document.querySelector("figure")).toBeNull();
    expect(screen.getByText("₹8,63,91,585")).toBeTruthy();
  });
});
