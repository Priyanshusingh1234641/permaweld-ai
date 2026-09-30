import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import { renderWithQueryClient } from "./test-utils";
import { useAuthStore } from "@/stores/auth-store";
import LearningIntelligencePage from "@/app/(dashboard)/learning-intelligence/page";
import * as learningApi from "@/lib/api/learning";
import type { LearningEvidenceRecord, TrainingReadiness } from "@/types/learning";

// Phase 23 — Continuous Learning Foundation page. Confirms: md-only gate,
// honest empty/insufficient-data messaging (never a fabricated chart or
// trend), and that the readiness section never shows a manufactured
// "READY_FOR_TRAINING" value.

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

function makeReadiness(overrides: Partial<TrainingReadiness> = {}): TrainingReadiness {
  return {
    recommendations: {
      overall: { status: "NOT_READY", evidence_count: 0 },
      by_category: {
        outstanding: { status: "NOT_READY", evidence_count: 0 },
        "stock-intelligence": { status: "NOT_READY", evidence_count: 0 },
        sales: { status: "NOT_READY", evidence_count: 0 },
        "command-center": { status: "NOT_READY", evidence_count: 0 },
      },
    },
    predictions: { status: "NOT_READY", evidence_count: 0 },
    alerts: { status: "NOT_READY", evidence_count: 0 },
    snapshots: { status: "NOT_READY", evidence_count: 0 },
    data_collection_status: "NOT_READY",
    data_quality_status: "HEALTHY",
    data_quality_summary: { total_records: 0, valid_records: 0, invalid_records: 0, warning_count: 0 },
    evaluable_record_count: 0,
    outcome_source_breakdown: { human: 0, automatic: 0 },
    outcome_diversity: { distinct_outcome_count: 0, outcomes_represented: [], evaluable_with_outcome_count: 0, status: "NO_EVALUABLE_OUTCOMES" },
    customer_scope_breakdown: { customer_scoped: 0, generic_business_scoped: 0, unresolved_pending_review: 0 },
    blockers: ["threshold_not_defined", "insufficient_evaluable_records", "no_automatic_outcome_source"],
    collection_status: {
      evidence_collection_active: false,
      feedback_collection_active: false,
      outcome_collection_active: false,
    },
    training_readiness: "THRESHOLD_NOT_DEFINED",
    training_readiness_reason: "No MD-approved minimum dataset size exists for any category.",
    ...overrides,
  };
}

function makeDatasetReadiness(overrides: Partial<import("@/types/learning").DatasetReadinessReport> = {}): import("@/types/learning").DatasetReadinessReport {
  return {
    total_examples: 0,
    outcome_labeled_examples: 0,
    evaluable_examples: 0,
    success_count: 0,
    failure_count: 0,
    inconclusive_count: 0,
    observed_only_count: 0,
    customer_scoped_examples: 0,
    business_scoped_examples: 0,
    data_quality_status: "HEALTHY",
    duplicate_count: 0,
    leakage_risk: "POINT_IN_TIME_UNAVAILABLE",
    temporal_coverage: {
      overall: { earliest: null, latest: null, span_days: null },
      evaluable: { earliest: null, latest: null, span_days: null },
      temporal_split_status: "TEMPORAL_SPLIT_INSUFFICIENT_DATA",
      split_candidate: null,
    },
    category_coverage: { by_category: {}, categories_with_evaluable_examples: [], category_separation_required: false },
    customer_coverage: { unique_customers: 0, examples_per_customer: {}, unique_customers_with_evaluable_outcome: 0, max_customer_share_pct: null },
    business_coverage: { unique_customers: 0, recommendation_categories: [], source_types: [], date_range: { earliest: null, latest: null } },
    outcome_diversity: { status: "NO_OUTCOMES", distinct_label_count: 0, labels_represented: [], supervised_example_count: 0 },
    dataset_fingerprint: {
      dataset_version: "v1-0rec-abc123",
      generated_at: "2026-09-17T00:00:00Z",
      record_count: 0,
      schema_version: 1,
      data_quality_status: "HEALTHY",
      dataset_hash: "abc123",
    },
    threshold_status: "THRESHOLD_NOT_DEFINED",
    blockers: ["THRESHOLD_NOT_DEFINED", "NO_OUTCOMES"],
    generated_at: "2026-09-17T00:00:00Z",
    ...overrides,
  };
}

beforeEach(() => {
  useAuthStore.setState({ accessToken: "t", user: { username: "md.user", role: "md", name: "MD" } });
  vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [] });
  vi.spyOn(learningApi, "getTrainingReadiness").mockResolvedValue(makeReadiness());
  vi.spyOn(learningApi, "getDatasetReadiness").mockResolvedValue(makeDatasetReadiness());
  vi.spyOn(learningApi, "getLearningDataset").mockResolvedValue({
    examples: [],
    total_examples: 0,
    evaluable_examples: 0,
    generated_at: "2026-09-06T09:00:00Z",
    schema_version: 1,
    data_quality_status: "HEALTHY",
  });
  vi.spyOn(learningApi, "getDatasetQuality").mockResolvedValue({
    total_records: 0,
    valid_records: 0,
    invalid_records: 0,
    warnings: [],
    errors: [],
    data_quality_status: "HEALTHY",
    validated_at: "2026-09-06T09:00:00Z",
  });
  vi.spyOn(learningApi, "getLearningOperations").mockResolvedValue({
    accumulation: {
      total_evidence_records: 0,
      total_feedback_records: 0,
      viewed_records: 0,
      accepted_records: 0,
      rejected_records: 0,
      pending_feedback_records: 0,
      total_outcomes: 0,
      evaluable_records: 0,
      human_outcomes: 0,
      automatic_outcomes: 0,
      first_evidence_at: "DATA_NOT_AVAILABLE",
      latest_evidence_at: "DATA_NOT_AVAILABLE",
      latest_feedback_at: "DATA_NOT_AVAILABLE",
      latest_outcome_at: "DATA_NOT_AVAILABLE",
    },
    pending_feedback: {
      records: [],
      counts: { PENDING_FEEDBACK: 0, VIEWED_NO_DECISION: 0, OUTCOME_PENDING: 0, COMPLETE: 0 },
      total_records: 0,
    },
    lifecycle: {
      recommendation_lifecycle: { NEW: 0, VIEWED: 0, ACCEPTED: 0, REJECTED: 0 },
      outcome_states: { SUCCESS: 0, FAILURE: 0, INCONCLUSIVE: 0 },
      total_records: 0,
    },
    workflow_groups: {
      groups: { NEEDS_DECISION: [], OUTCOME_PENDING: [], COMPLETED: [], NOT_SUITABLE_FOR_LEARNING: [] },
      counts: { NEEDS_DECISION: 0, OUTCOME_PENDING: 0, COMPLETED: 0, NOT_SUITABLE_FOR_LEARNING: 0 },
      total_records: 0,
    },
  });
  vi.spyOn(learningApi, "getCollectionHealth").mockResolvedValue({
    snapshotScheduler: { schedule: "0 7 * * *", status: { lastRun: null, lastResult: null } },
    learningCapture: { schedule: "0 7 * * *", status: { lastRun: null, lastResult: null, captureActive: false } },
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  useAuthStore.setState({ accessToken: null, user: null });
});

describe("Learning Intelligence page", () => {
  it("remains md-only — a desk role sees nothing", () => {
    useAuthStore.setState({ accessToken: "t", user: { username: "desk1.user", role: "desk1", name: "Desk One" } });
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(screen.queryByText("Learning Status")).not.toBeInTheDocument();
  });

  it("shows an honest empty state when no evidence has been collected yet", async () => {
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("No evidence collected yet")).toBeInTheDocument();
  });

  it("shows DATA NOT AVAILABLE for predictions when zero real predictions are tracked", async () => {
    renderWithQueryClient(<LearningIntelligencePage />);
    await waitFor(() => expect(screen.getAllByText(/DATA NOT AVAILABLE/).length).toBeGreaterThan(0));
  });

  it("never shows a fabricated READY_FOR_TRAINING status — always THRESHOLD_NOT_DEFINED", async () => {
    renderWithQueryClient(<LearningIntelligencePage />);
    await waitFor(() => expect(screen.getAllByText("THRESHOLD_NOT_DEFINED").length).toBeGreaterThan(0));
    expect(screen.queryByText("READY_FOR_TRAINING")).not.toBeInTheDocument();
  });

  it("renders real evidence with its actual feedback status, never assuming ACCEPTED", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "abc123",
      evidence_type: "recommendation",
      source: "OutstandingAgent (collection_priority)",
      summary: "Review Acme Corp",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "NEW",
      feedback_events: [],
      outcome_status: null,
      outcome_checked_at: null,
      outcome_source: null,
      outcome_note: null,
      outcome_recorded_by: null,
      outcome_history: [],
      evaluation_status: null,
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Review Acme Corp")).toBeInTheDocument();
    expect(screen.getAllByText("NEW").length).toBeGreaterThan(0);
  });

  it("Phase 24: shows manual outcome buttons and never pre-fills a fabricated outcome", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "abc123",
      evidence_type: "recommendation",
      source: "OutstandingAgent (collection_priority)",
      summary: "Review Acme Corp",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "ACCEPTED",
      feedback_events: [],
      outcome_status: null,
      outcome_checked_at: null,
      outcome_source: null,
      outcome_note: null,
      outcome_recorded_by: null,
      outcome_history: [],
      evaluation_status: null,
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByRole("button", { name: "Record Outcome" })).toBeInTheDocument();
    expect(screen.getByText("Outcome: Not yet checked")).toBeInTheDocument();
    expect(screen.getByText("Evaluation: Not yet evaluated")).toBeInTheDocument();
  });

  it("Phase 36A: the outcome dialog requires an explanation and offers SUCCESS/FAILURE/INCONCLUSIVE", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "abc123",
      evidence_type: "recommendation",
      source: "OutstandingAgent (collection_priority)",
      summary: "Review Acme Corp",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "ACCEPTED",
      feedback_events: [],
      outcome_status: null,
      outcome_checked_at: null,
      outcome_source: null,
      outcome_note: null,
      outcome_recorded_by: null,
      outcome_history: [],
      evaluation_status: null,
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });
    const outcomeSpy = vi.spyOn(learningApi, "recordRecommendationOutcome").mockResolvedValue(record);

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<LearningIntelligencePage />);

    await user.click(await screen.findByRole("button", { name: "Record Outcome" }));
    expect(await screen.findByText("Record real business outcome")).toBeInTheDocument();

    const confirmButton = screen.getByRole("button", { name: "Confirm" });
    expect(confirmButton).toBeDisabled(); // no outcome selected, no explanation yet

    await user.click(screen.getByRole("button", { name: "SUCCESS" }));
    expect(confirmButton).toBeDisabled(); // still no explanation

    await user.type(screen.getByLabelText(/explanation/i), "Customer placed an order.");
    expect(confirmButton).not.toBeDisabled();

    await user.click(confirmButton);
    expect(outcomeSpy).toHaveBeenCalledWith("abc123", "SUCCESS", "Customer placed an order.", false);
  });

  it("Phase 24: a real human-recorded outcome is shown clearly labeled as human feedback", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "abc123",
      evidence_type: "recommendation",
      source: "OutstandingAgent (collection_priority)",
      summary: "Review Acme Corp",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "ACCEPTED",
      feedback_events: [],
      outcome_status: "SUCCESS",
      outcome_checked_at: "2026-09-06T10:00:00Z",
      outcome_source: "human",
      outcome_note: "Customer paid in full.",
      outcome_recorded_by: "md.user",
      outcome_history: [{ outcome_status: "SUCCESS", note: "Customer paid in full.", username: "md.user", role: "md", timestamp: "2026-09-06T10:00:00Z" }],
      evaluation_status: "CORRECT",
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText(/recorded by md\.user/)).toBeInTheDocument();
    expect(screen.getByText("Evaluation: CORRECT")).toBeInTheDocument();
  });

  it("Phase 25: shows real Dataset Quality metrics and blockers, never a fabricated readiness", async () => {
    vi.spyOn(learningApi, "getTrainingReadiness").mockResolvedValue(
      makeReadiness({
        data_quality_status: "HEALTHY",
        data_quality_summary: { total_records: 11, valid_records: 11, invalid_records: 0, warning_count: 0 },
        evaluable_record_count: 1,
        outcome_source_breakdown: { human: 1, automatic: 0 },
        blockers: ["threshold_not_defined", "insufficient_outcome_diversity", "no_automatic_outcome_source"],
      })
    );

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Dataset Quality")).toBeInTheDocument();
    expect(await screen.findByText("11")).toBeInTheDocument(); // Total Evidence
    // Phase 35's own Training Dataset Readiness card also legitimately
    // shows a real "HEALTHY" badge, so this now matches 2+ elements.
    expect((await screen.findAllByText("HEALTHY")).length).toBeGreaterThan(0);
    expect(await screen.findByText(/insufficient_outcome_diversity/)).toBeInTheDocument();
  });

  it("Phase 25: Run Full Validation shows real warnings/errors, never claims clean when they exist", async () => {
    vi.spyOn(learningApi, "getDatasetQuality").mockResolvedValue({
      total_records: 5,
      valid_records: 4,
      invalid_records: 1,
      warnings: ["evidence_id=xyz: category 'foo' is not one of the currently recognized categories"],
      errors: ["evidence_id=abc: missing required field 'source'"],
      data_quality_status: "INVALID",
      validated_at: "2026-09-06T09:00:00Z",
    });

    renderWithQueryClient(<LearningIntelligencePage />);
    const button = await screen.findByRole("button", { name: "Run Full Validation" });
    button.click();
    expect(await screen.findByText(/missing required field 'source'/)).toBeInTheDocument();
    expect(screen.getByText(/not one of the currently recognized categories/)).toBeInTheDocument();
  });

  it("Phase 26: shows real accumulation counts and DATA NOT AVAILABLE for missing timestamps", async () => {
    vi.spyOn(learningApi, "getLearningOperations").mockResolvedValue({
      accumulation: {
        total_evidence_records: 2,
        total_feedback_records: 1,
        viewed_records: 0,
        accepted_records: 1,
        rejected_records: 0,
        pending_feedback_records: 1,
        total_outcomes: 1,
        evaluable_records: 1,
        human_outcomes: 1,
        automatic_outcomes: 0,
        first_evidence_at: "2026-09-01T09:00:00Z",
        latest_evidence_at: "2026-09-06T09:00:00Z",
        latest_feedback_at: "2026-09-06T09:00:00Z",
        latest_outcome_at: "DATA_NOT_AVAILABLE",
      },
      pending_feedback: {
        records: [],
        counts: { PENDING_FEEDBACK: 1, VIEWED_NO_DECISION: 0, OUTCOME_PENDING: 1, COMPLETE: 0 },
        total_records: 2,
      },
      lifecycle: {
        recommendation_lifecycle: { NEW: 1, VIEWED: 0, ACCEPTED: 1, REJECTED: 0 },
        outcome_states: { SUCCESS: 1, FAILURE: 0, INCONCLUSIVE: 0 },
        total_records: 2,
      },
      workflow_groups: {
        groups: { NEEDS_DECISION: [], OUTCOME_PENDING: [{ evidence_id: "e1", summary: "Pending item" }], COMPLETED: [], NOT_SUITABLE_FOR_LEARNING: [] },
        counts: { NEEDS_DECISION: 0, OUTCOME_PENDING: 1, COMPLETED: 0, NOT_SUITABLE_FOR_LEARNING: 0 },
        total_records: 2,
      },
    });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Data Accumulation")).toBeInTheDocument();
    expect((await screen.findAllByText("2")).length).toBeGreaterThan(0); // total_evidence_records
    expect((await screen.findAllByText(/DATA NOT AVAILABLE/)).length).toBeGreaterThan(0); // latest_outcome_at
  });

  it("Phase 26: Learning Lifecycle keeps recommendation lifecycle and outcome states visually separate", async () => {
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Learning Lifecycle")).toBeInTheDocument();
    expect(await screen.findByText("Recommendation Lifecycle")).toBeInTheDocument();
    expect(await screen.findByText("Outcome States")).toBeInTheDocument();
  });

  it("Phase 26: shows scheduler/collection health from the real running server process", async () => {
    vi.spyOn(learningApi, "getCollectionHealth").mockResolvedValue({
      snapshotScheduler: { schedule: "0 7 * * *", status: { lastRun: "2026-09-06T07:00:00Z", lastResult: "success" } },
      learningCapture: { schedule: "0 7 * * *", status: { lastRun: "2026-09-06T07:00:00Z", lastResult: "success", captureActive: true, lastRecordCount: 11 } },
    });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Scheduler & Collection Health")).toBeInTheDocument();
    expect(await screen.findByText("ACTIVE")).toBeInTheDocument();
  });

  it("Phase 26: never shows a collection status derived from elapsed time — only real active/inactive flags", async () => {
    renderWithQueryClient(<LearningIntelligencePage />);
    await screen.findByText("Training Readiness");
    expect((await screen.findAllByText("INACTIVE")).length).toBeGreaterThan(0);
  });

  it("Phase 34: shows outcome diversity as SINGLE CLASS when every evaluable outcome shares one status — never reads as ready", async () => {
    vi.spyOn(learningApi, "getTrainingReadiness").mockResolvedValue(
      makeReadiness({
        outcome_diversity: { distinct_outcome_count: 1, outcomes_represented: ["SUCCESS"], evaluable_with_outcome_count: 100, status: "SINGLE_CLASS" },
      })
    );
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("SINGLE CLASS")).toBeInTheDocument();
  });

  it("Phase 34: shows customer-scoped vs business-scoped example counts, with unresolved never counted as verified", async () => {
    vi.spyOn(learningApi, "getTrainingReadiness").mockResolvedValue(
      makeReadiness({
        customer_scope_breakdown: { customer_scoped: 3, generic_business_scoped: 7, unresolved_pending_review: 2 },
      })
    );
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Customer-Scoped Examples")).toBeInTheDocument();
    expect(await screen.findByText(/2 pending identity review \(never counted as verified\)/)).toBeInTheDocument();
  });

  it("Phase 35: shows Training Dataset Readiness with real counts and never a Train/Activate control", async () => {
    vi.spyOn(learningApi, "getDatasetReadiness").mockResolvedValue(
      makeDatasetReadiness({ total_examples: 11, outcome_labeled_examples: 0, evaluable_examples: 0 })
    );
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Training Dataset Readiness")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /train model/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /activate model/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/risk score/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/churn/i)).not.toBeInTheDocument();
  });

  it("Phase 35: shows THRESHOLD_NOT_DEFINED and real blockers, never a fabricated readiness", async () => {
    vi.spyOn(learningApi, "getDatasetReadiness").mockResolvedValue(makeDatasetReadiness());
    renderWithQueryClient(<LearningIntelligencePage />);
    await screen.findByText("Training Dataset Readiness");
    expect(await screen.findByText("THRESHOLD NOT DEFINED")).toBeInTheDocument();
    expect(screen.getByText(/· NO_OUTCOMES/)).toBeInTheDocument();
  });

  it("Phase 35: shows category coverage and flags category separation when 2+ categories have evaluable examples", async () => {
    vi.spyOn(learningApi, "getDatasetReadiness").mockResolvedValue(
      makeDatasetReadiness({
        category_coverage: {
          by_category: {
            outstanding: { evidence_count: 3, outcome_count: 1, evaluable_count: 1, success: 1, failure: 0, inconclusive: 0, observed: 0, customer_scoped_count: 1, generic_scoped_count: 2 },
            sales: { evidence_count: 2, outcome_count: 1, evaluable_count: 1, success: 0, failure: 1, inconclusive: 0, observed: 0, customer_scoped_count: 0, generic_scoped_count: 2 },
          },
          categories_with_evaluable_examples: ["outstanding", "sales"],
          category_separation_required: true,
        },
      })
    );
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText(/fundamentally different tasks/)).toBeInTheDocument();
  });

  it("Phase 34: running the automatic observation sweep reports real, non-fabricated results", async () => {
    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    const sweepSpy = vi
      .spyOn(learningApi, "runObservationSweep")
      .mockResolvedValue({ checked: 5, counts: { OBSERVED: 1, NO_RELIABLE_OUTCOME_SOURCE: 4 } });

    renderWithQueryClient(<LearningIntelligencePage />);
    await user.click(await screen.findByRole("button", { name: "Run Automatic Observation Sweep" }));

    expect(await screen.findByText(/Checked 5 record\(s\)/)).toBeInTheDocument();
    expect(screen.getByText(/Never a SUCCESS\/FAILURE claim/)).toBeInTheDocument();
    expect(sweepSpy).toHaveBeenCalled();
  });

  it("Phase 36A: Pending Learning Outcomes shows an honest empty state when nothing needs attention", async () => {
    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Pending Learning Outcomes")).toBeInTheDocument();
    expect(await screen.findByText("Nothing needs attention right now")).toBeInTheDocument();
  });

  it("Phase 36A: NEEDS_DECISION items show View/Accept/Reject, never an outcome dialog", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "e-needs-decision",
      evidence_type: "recommendation",
      source: "OutstandingAgent",
      summary: "Review a new account",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "NEW",
      feedback_events: [],
      outcome_status: null,
      outcome_checked_at: null,
      outcome_source: null,
      outcome_note: null,
      outcome_recorded_by: null,
      outcome_history: [],
      evaluation_status: null,
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });
    vi.spyOn(learningApi, "getLearningOperations").mockResolvedValue({
      accumulation: {
        total_evidence_records: 1, total_feedback_records: 0, viewed_records: 0, accepted_records: 0, rejected_records: 0,
        pending_feedback_records: 1, total_outcomes: 0, evaluable_records: 0, human_outcomes: 0, automatic_outcomes: 0,
        first_evidence_at: "2026-09-06T09:00:00Z", latest_evidence_at: "2026-09-06T09:00:00Z",
        latest_feedback_at: "DATA_NOT_AVAILABLE", latest_outcome_at: "DATA_NOT_AVAILABLE",
      },
      pending_feedback: { records: [], counts: { PENDING_FEEDBACK: 1, VIEWED_NO_DECISION: 0, OUTCOME_PENDING: 0, COMPLETE: 0 }, total_records: 1 },
      lifecycle: { recommendation_lifecycle: { NEW: 1, VIEWED: 0, ACCEPTED: 0, REJECTED: 0 }, outcome_states: { SUCCESS: 0, FAILURE: 0, INCONCLUSIVE: 0 }, total_records: 1 },
      workflow_groups: {
        groups: { NEEDS_DECISION: [{ evidence_id: "e-needs-decision", summary: "Review a new account" }], OUTCOME_PENDING: [], COMPLETED: [], NOT_SUITABLE_FOR_LEARNING: [] },
        counts: { NEEDS_DECISION: 1, OUTCOME_PENDING: 0, COMPLETED: 0, NOT_SUITABLE_FOR_LEARNING: 0 },
        total_records: 1,
      },
    });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Needs Decision (1)")).toBeInTheDocument();
    const pendingSection = screen.getByText("Needs Decision (1)").closest("div")!;
    expect(within(pendingSection).getByRole("button", { name: "Mark Viewed" })).toBeInTheDocument();
    expect(within(pendingSection).getByRole("button", { name: "Accept" })).toBeInTheDocument();
    expect(within(pendingSection).getByRole("button", { name: "Reject" })).toBeInTheDocument();
    // Not yet a decided item — no outcome-capture affordance in this group.
    expect(within(pendingSection).queryByRole("button", { name: /record outcome/i })).not.toBeInTheDocument();
  });

  it("Phase 36A: OUTCOME_PENDING items show the outcome-capture dialog trigger", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "e-outcome-pending",
      evidence_type: "recommendation",
      source: "OutstandingAgent",
      summary: "Collect from a decided account",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "ACCEPTED",
      feedback_events: [],
      outcome_status: null,
      outcome_checked_at: null,
      outcome_source: null,
      outcome_note: null,
      outcome_recorded_by: null,
      outcome_history: [],
      evaluation_status: null,
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });
    vi.spyOn(learningApi, "getLearningOperations").mockResolvedValue({
      accumulation: {
        total_evidence_records: 1, total_feedback_records: 1, viewed_records: 0, accepted_records: 1, rejected_records: 0,
        pending_feedback_records: 0, total_outcomes: 0, evaluable_records: 0, human_outcomes: 0, automatic_outcomes: 0,
        first_evidence_at: "2026-09-06T09:00:00Z", latest_evidence_at: "2026-09-06T09:00:00Z",
        latest_feedback_at: "2026-09-06T09:00:00Z", latest_outcome_at: "DATA_NOT_AVAILABLE",
      },
      pending_feedback: { records: [], counts: { PENDING_FEEDBACK: 0, VIEWED_NO_DECISION: 0, OUTCOME_PENDING: 1, COMPLETE: 0 }, total_records: 1 },
      lifecycle: { recommendation_lifecycle: { NEW: 0, VIEWED: 0, ACCEPTED: 1, REJECTED: 0 }, outcome_states: { SUCCESS: 0, FAILURE: 0, INCONCLUSIVE: 0 }, total_records: 1 },
      workflow_groups: {
        groups: { NEEDS_DECISION: [], OUTCOME_PENDING: [{ evidence_id: "e-outcome-pending", summary: "Collect from a decided account" }], COMPLETED: [], NOT_SUITABLE_FOR_LEARNING: [] },
        counts: { NEEDS_DECISION: 0, OUTCOME_PENDING: 1, COMPLETED: 0, NOT_SUITABLE_FOR_LEARNING: 0 },
        total_records: 1,
      },
    });

    renderWithQueryClient(<LearningIntelligencePage />);
    expect(await screen.findByText("Outcome Pending (1)")).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: "Record Outcome" }).length).toBeGreaterThan(0);
  });

  it("Phase 36A: a 409 conflict from the API is surfaced, never silently overwritten", async () => {
    const record: LearningEvidenceRecord = {
      evidence_id: "abc123",
      evidence_type: "recommendation",
      source: "OutstandingAgent",
      summary: "Review Acme Corp",
      data_quality: "derived",
      category: "outstanding",
      severity: "high",
      first_observed_at: "2026-09-06T09:00:00Z",
      last_observed_at: "2026-09-06T09:00:00Z",
      observation_count: 1,
      feedback_status: "ACCEPTED",
      feedback_events: [],
      outcome_status: null,
      outcome_checked_at: null,
      outcome_source: null,
      outcome_note: null,
      outcome_recorded_by: null,
      outcome_history: [],
      evaluation_status: null,
      schema_version: 1,
    };
    vi.spyOn(learningApi, "getLearningEvidence").mockResolvedValue({ evidence: [record] });
    const { ApiError } = await import("@/lib/api/client");
    vi.spyOn(learningApi, "recordRecommendationOutcome").mockRejectedValue(
      new ApiError(409, { detail: { existing_outcome_status: "SUCCESS", existing_recorded_by: "other.md" } })
    );

    const { default: userEvent } = await import("@testing-library/user-event");
    const user = userEvent.setup();
    renderWithQueryClient(<LearningIntelligencePage />);

    await user.click(await screen.findByRole("button", { name: "Record Outcome" }));
    await user.click(screen.getByRole("button", { name: "FAILURE" }));
    await user.type(screen.getByLabelText(/explanation/i), "Trying again.");
    await user.click(screen.getByRole("button", { name: "Confirm" }));

    expect(await screen.findByText(/Already recorded as SUCCESS by other\.md/)).toBeInTheDocument();
    // Confirm stays blocked until the correction checkbox is explicitly checked.
    expect(screen.getByRole("button", { name: "Confirm" })).toBeDisabled();
  });
});
