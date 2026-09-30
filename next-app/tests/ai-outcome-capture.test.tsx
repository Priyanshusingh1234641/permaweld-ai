import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import { AiInteractionOutcomeSection } from "@/components/learning/ai-outcome-capture";
import * as aiLearningApi from "@/lib/api/ai-learning";
import type { AiDatasetExport, AiDatasetReadiness, AiInteractionOutcome, AiLearningExample, AiQualitySummary } from "@/types/ai-learning";

// Phase 54 — AI Interaction Outcome capture UI. Confirms: the pending/
// reviewed split (Section 2), mandatory-explanation validation (Section
// 3/11), the correction-confirmation safety net (Section 4), that
// SUCCESS/FAILURE/INCONCLUSIVE are the only selectable outcomes and
// OBSERVED is never offered (Section 3), that quality/readiness stats
// come straight from the backend with no client-side recomputation
// (Section 5), and that REAL/SYNTHETIC is always visibly distinguished
// (Section 10).

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeExample(overrides: Partial<AiLearningExample> = {}): AiLearningExample {
  return {
    feedback_id: "fb_abc123",
    request_id: "req_abc123",
    question_category: "outstanding",
    tools_used: ["get_outstanding_intelligence"],
    tool_call_count: 1,
    grounded_answer_status: "ok",
    issue_category: null,
    evaluation: "INCONCLUSIVE",
    evaluation_basis: "no_evidence",
    has_manual_outcome: false,
    outcome_status: null,
    canonical_customer_id: null,
    customer_scope_status: null,
    is_synthetic: false,
    created_at: "2026-09-21T10:15:00+00:00",
    latency_ms: 3200,
    input_tokens: 500,
    output_tokens: 120,
    ...overrides,
  };
}

function makeDatasetExport(examples: AiLearningExample[]): AiDatasetExport {
  return {
    real_count: examples.filter((e) => !e.is_synthetic).length,
    synthetic_count: examples.filter((e) => e.is_synthetic).length,
    examples,
  };
}

function makeReadiness(overrides: Partial<AiDatasetReadiness> = {}): AiDatasetReadiness {
  return {
    status: "NOT_READY",
    real_example_count: 6,
    synthetic_example_count: 0,
    evaluable_count: 0,
    temporal_coverage: { first_observed: "2026-09-21", last_observed: "2026-09-22", distinct_days: 2, span_days: 1 },
    category_coverage: { categories_represented: 0, counts: {} },
    customer_diversity: { distinct_customers: 0, customer_scoped_examples: 0, top_concentration: null },
    outcome_diversity: { examples_with_manual_outcome: 0, distinct_outcome_values: 0, counts: {} },
    blockers: ["THRESHOLD_NOT_DEFINED", "NO_OUTCOMES", "INSUFFICIENT_EVALUABLE_EXAMPLES"],
    ...overrides,
  };
}

function makeQualitySummary(): AiQualitySummary {
  return {
    total_evaluated_interactions: 6,
    by_category: { CORRECT: 3, NEEDS_CLARIFICATION: 1, INCORRECT_FACT: 1, WRONG_CUSTOMER: 0, MISSING_DATA: 0, WRONG_TOOL: 0, UNHELPFUL_REASONING: 0, SYSTEM_ERROR: 0, OTHER: 0 },
    top_recurring_problems: [{ category: "INCORRECT_FACT", tool: "get_customer_360", count: 1 }],
    recent_trend: { status: "COMPUTED", earlier_accept_rate: 0.333, recent_accept_rate: 0.667, earlier_count: 3, recent_count: 3 },
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(aiLearningApi, "getAiQualitySummary").mockResolvedValue(makeQualitySummary());
  vi.spyOn(aiLearningApi, "getAiDatasetReadiness").mockResolvedValue(makeReadiness());
  vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(makeDatasetExport([]));
  vi.spyOn(aiLearningApi, "getAiInteractionOutcome").mockResolvedValue(null);
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("AI Interaction Outcome capture", () => {
  it("shows an honest empty state when no AI-chat feedback evidence exists yet", async () => {
    renderWithQueryClient(<AiInteractionOutcomeSection />);
    expect(await screen.findByText("No AI chat interactions with feedback yet")).toBeInTheDocument();
  });

  it("splits interactions into Needs an outcome vs. Already has an outcome", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(
      makeDatasetExport([
        makeExample({ feedback_id: "fb_pending" }),
        makeExample({ feedback_id: "fb_done", has_manual_outcome: true, outcome_status: "SUCCESS", evaluation: "CORRECT", evaluation_basis: "manual_outcome" }),
      ])
    );
    renderWithQueryClient(<AiInteractionOutcomeSection />);
    expect(await screen.findByText("Needs an outcome (1)")).toBeInTheDocument();
    expect(await screen.findByText("Already has an outcome (1)")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Record Outcome" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Review / Correct Outcome" })).toBeInTheDocument();
  });

  it("never offers OBSERVED as a selectable outcome — only SUCCESS/FAILURE/INCONCLUSIVE", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(makeDatasetExport([makeExample()]));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiInteractionOutcomeSection />);

    await user.click(await screen.findByRole("button", { name: "Record Outcome" }));
    expect(await screen.findByText("Record real business outcome")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "SUCCESS" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "FAILURE" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "INCONCLUSIVE" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "OBSERVED" })).not.toBeInTheDocument();
  });

  it("requires a real (>=5 char) explanation before Confirm is enabled", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(makeDatasetExport([makeExample()]));
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiInteractionOutcomeSection />);

    await user.click(await screen.findByRole("button", { name: "Record Outcome" }));
    const confirmButton = screen.getByRole("button", { name: "Confirm" });
    expect(confirmButton).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "SUCCESS" }));
    expect(confirmButton).toBeDisabled(); // status chosen, but no explanation yet

    await user.type(screen.getByLabelText(/explanation/i), "abc");
    expect(confirmButton).toBeDisabled(); // too short
    expect(await screen.findByText(/at least 5 characters/)).toBeInTheDocument();

    await user.type(screen.getByLabelText(/explanation/i), "de customer confirmed payment");
    expect(confirmButton).not.toBeDisabled();
  });

  it("submits a valid outcome with the authenticated actor's context carried server-side, not the form", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(makeDatasetExport([makeExample({ feedback_id: "fb_submit" })]));
    const recordSpy = vi.spyOn(aiLearningApi, "recordAiInteractionOutcome").mockResolvedValue({
      feedback_id: "fb_submit",
      outcome_status: "SUCCESS",
      note: "Customer confirmed payment in full.",
      recorded_by: "md.user",
      recorded_by_role: "md",
      created_at: "2026-09-29T10:00:00+00:00",
      updated_at: "2026-09-29T10:00:00+00:00",
      history: [],
    } satisfies AiInteractionOutcome);

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiInteractionOutcomeSection />);

    await user.click(await screen.findByRole("button", { name: "Record Outcome" }));
    await user.click(screen.getByRole("button", { name: "SUCCESS" }));
    await user.type(screen.getByLabelText(/explanation/i), "Customer confirmed payment in full.");
    await user.click(screen.getByRole("button", { name: "Confirm" }));

    await waitFor(() => expect(recordSpy).toHaveBeenCalledWith("fb_submit", "SUCCESS", "Customer confirmed payment in full."));
  });

  it("blocks submission of a correction until the confirmation checkbox is explicitly checked", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(
      makeDatasetExport([makeExample({ feedback_id: "fb_correct", has_manual_outcome: true, outcome_status: "SUCCESS" })])
    );
    vi.spyOn(aiLearningApi, "getAiInteractionOutcome").mockResolvedValue({
      feedback_id: "fb_correct",
      outcome_status: "SUCCESS",
      note: "Initially looked fine.",
      recorded_by: "other.md",
      recorded_by_role: "md",
      created_at: "2026-09-21T10:00:00+00:00",
      updated_at: "2026-09-21T10:00:00+00:00",
      history: [{ event_id: "e1", outcome_status: "SUCCESS", note: "Initially looked fine.", username: "other.md", role: "md", timestamp: "2026-09-21T10:00:00+00:00", is_correction: false }],
    });
    const recordSpy = vi.spyOn(aiLearningApi, "recordAiInteractionOutcome");

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiInteractionOutcomeSection />);

    await user.click(await screen.findByRole("button", { name: "Review / Correct Outcome" }));
    expect(await screen.findByText(/Current recorded outcome/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "FAILURE" }));
    await user.type(screen.getByLabelText(/explanation/i), "Actually the customer disputed the invoice.");

    const confirmButton = screen.getByRole("button", { name: "Confirm" });
    expect(confirmButton).toBeDisabled(); // a correction (SUCCESS -> FAILURE) needs the checkbox
    expect(screen.getByText(/This changes the previously recorded outcome/)).toBeInTheDocument();

    await user.click(screen.getByRole("checkbox"));
    expect(confirmButton).not.toBeDisabled();

    await user.click(confirmButton);
    await waitFor(() => expect(recordSpy).toHaveBeenCalledWith("fb_correct", "FAILURE", "Actually the customer disputed the invoice."));
  });

  it("re-recording the SAME status as an existing outcome needs no correction checkbox", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(
      makeDatasetExport([makeExample({ feedback_id: "fb_reconfirm", has_manual_outcome: true, outcome_status: "SUCCESS" })])
    );
    vi.spyOn(aiLearningApi, "getAiInteractionOutcome").mockResolvedValue({
      feedback_id: "fb_reconfirm",
      outcome_status: "SUCCESS",
      note: "Confirmed once already.",
      recorded_by: "md.user",
      recorded_by_role: "md",
      created_at: "2026-09-21T10:00:00+00:00",
      updated_at: "2026-09-21T10:00:00+00:00",
      history: [{ event_id: "e1", outcome_status: "SUCCESS", note: "Confirmed once already.", username: "md.user", role: "md", timestamp: "2026-09-21T10:00:00+00:00", is_correction: false }],
    });

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<AiInteractionOutcomeSection />);

    await user.click(await screen.findByRole("button", { name: "Review / Correct Outcome" }));
    await screen.findByText(/Current recorded outcome/);
    await user.click(screen.getByRole("button", { name: "SUCCESS" }));
    await user.type(screen.getByLabelText(/explanation/i), "Re-confirming, still true today.");

    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm" })).not.toBeDisabled();
  });

  it("always labels each interaction REAL or SYNTHETIC, never leaving it ambiguous", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockResolvedValue(
      makeDatasetExport([makeExample({ feedback_id: "fb_real", is_synthetic: false }), makeExample({ feedback_id: "fb_synth", is_synthetic: true })])
    );
    renderWithQueryClient(<AiInteractionOutcomeSection />);
    expect(await screen.findByText("REAL")).toBeInTheDocument();
    expect(await screen.findByText("SYNTHETIC")).toBeInTheDocument();
  });

  it("reports SUCCESS/FAILURE/INCONCLUSIVE counts from the backend and marks OBSERVED as not applicable", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetReadiness").mockResolvedValue(
      makeReadiness({ outcome_diversity: { examples_with_manual_outcome: 3, distinct_outcome_values: 2, counts: { SUCCESS: 2, FAILURE: 1 } } })
    );
    renderWithQueryClient(<AiInteractionOutcomeSection />);
    expect(await screen.findByText("SUCCESS")).toBeInTheDocument();
    expect(await screen.findByText("2")).toBeInTheDocument();
    expect(await screen.findByText(/N\/A — never a manual outcome here/)).toBeInTheDocument();
  });

  it("shows the real dataset readiness blockers, never a fabricated READY status", async () => {
    renderWithQueryClient(<AiInteractionOutcomeSection />);
    expect(await screen.findByText("NOT_READY")).toBeInTheDocument();
    expect(await screen.findByText(/THRESHOLD_NOT_DEFINED/)).toBeInTheDocument();
    expect(screen.queryByText(/^READY$/)).not.toBeInTheDocument();
  });

  it("shows an error state with retry when the worklist fails to load", async () => {
    vi.spyOn(aiLearningApi, "getAiDatasetExport").mockRejectedValue(new Error("network down"));
    renderWithQueryClient(<AiInteractionOutcomeSection />);
    expect(await screen.findByText("Could not load AI interaction evidence.")).toBeInTheDocument();
  });
});
