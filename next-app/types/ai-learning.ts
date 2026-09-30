// Phase 54 — types for the Phase 51 AI-interaction outcome/evaluation/
// dataset-readiness API (agent_core/llm/outcomes.py, evaluation.py,
// dataset.py, dataset_readiness.py, quality.py). Deliberately a SEPARATE
// type module from types/learning.ts (the Recommendation Evidence system,
// Phase 27-30/34-36) — these are two different domains that this codebase
// has kept apart since Phase 46/48/51, never merged.
import type { ManualOutcomeStatus } from "./learning";

export type { ManualOutcomeStatus };

export type EvaluationVerdict = "CORRECT" | "INCORRECT" | "INCONCLUSIVE";

// agent_core/llm/dataset.py::LearningExample.to_dict() — minimum metadata
// only; no raw question text, no tool payload, no customer record (Phase
// 51 Section 7/22 privacy guarantee, verified by that phase's own tests).
export interface AiLearningExample {
  feedback_id: string;
  request_id: string | null;
  question_category: string | null;
  tools_used: string[];
  tool_call_count: number | null;
  grounded_answer_status: string;
  issue_category: string | null;
  evaluation: EvaluationVerdict;
  evaluation_basis: "manual_outcome" | "issue_category" | "no_evidence";
  has_manual_outcome: boolean;
  outcome_status: ManualOutcomeStatus | null;
  canonical_customer_id: string | null;
  customer_scope_status: "CUSTOMER_SCOPED" | "GENERIC" | "UNRESOLVED" | null;
  is_synthetic: boolean;
  created_at: string;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
}

// GET /api/ai/dataset/export
export interface AiDatasetExport {
  real_count: number;
  synthetic_count: number;
  examples: AiLearningExample[];
}

// agent_core/llm/outcomes.py::OutcomeRecord.to_dict()
export interface AiOutcomeHistoryEvent {
  event_id: string;
  outcome_status: ManualOutcomeStatus;
  note: string;
  username: string;
  role: string;
  timestamp: string;
  is_correction: boolean;
}

export interface AiInteractionOutcome {
  feedback_id: string;
  outcome_status: ManualOutcomeStatus;
  note: string;
  recorded_by: string;
  recorded_by_role: string;
  created_at: string;
  updated_at: string;
  history: AiOutcomeHistoryEvent[];
}

// GET /api/ai/dataset/readiness — agent_core/llm/dataset_readiness.py
export interface AiDatasetReadiness {
  status: "NOT_READY"; // never READY — THRESHOLD_NOT_DEFINED is unconditional (Section 20)
  real_example_count: number;
  synthetic_example_count: number;
  evaluable_count: number;
  temporal_coverage: {
    first_observed: string | null;
    last_observed: string | null;
    distinct_days: number;
    span_days: number;
  };
  category_coverage: {
    categories_represented: number;
    counts: Record<string, number>;
  };
  customer_diversity: {
    distinct_customers: number;
    customer_scoped_examples: number;
    top_concentration: { canonical_customer_id: string; share: number } | null;
  };
  outcome_diversity: {
    examples_with_manual_outcome: number;
    distinct_outcome_values: number;
    // Only ever SUCCESS/FAILURE/INCONCLUSIVE keys — OBSERVED can never
    // appear here (agent_core.llm.outcomes.OutcomeStore's only write path
    // is record_manual_outcome(), which rejects OBSERVED — see that
    // module's VALID_MANUAL_OUTCOME_STATUSES).
    counts: Partial<Record<ManualOutcomeStatus, number>>;
  };
  blockers: string[];
}

// GET /api/ai/quality/summary — agent_core/llm/quality.py::summarize_quality()
export interface AiQualitySummary {
  total_evaluated_interactions: number;
  by_category: Record<string, number>;
  top_recurring_problems: { category: string; tool: string; count: number }[];
  recent_trend:
    | { status: "INSUFFICIENT_DATA"; reason: string }
    | { status: "COMPUTED"; earlier_accept_rate: number; recent_accept_rate: number; earlier_count: number; recent_count: number };
}
