// Mirrors fastapi_service/routers/learning.py + agent_core/learning/*
// (Phase 23 — Continuous Learning Foundation). Observational only —
// nothing here is or ever informs an authoritative business figure.

export type FeedbackStatus = "NEW" | "VIEWED" | "ACCEPTED" | "REJECTED";

// Phase 24 — real, human-recorded outcome statuses only. Never set
// automatically; ACCEPTED/REJECTED above never implies one of these.
export type ManualOutcomeStatus = "SUCCESS" | "FAILURE" | "INCONCLUSIVE";

export interface FeedbackEvent {
  status: FeedbackStatus;
  username: string;
  role: string;
  timestamp: string;
}

export interface OutcomeHistoryEntry {
  // Phase 34 — an automatic entry's outcome_status is always "OBSERVED".
  outcome_status: ManualOutcomeStatus | "OBSERVED";
  outcome_id?: string;
  note: string | null;
  username: string;
  role: string;
  source?: "human" | "automatic";
  timestamp: string;
}

export interface LearningEvidenceRecord {
  evidence_id: string;
  evidence_type: "recommendation" | "alert" | "snapshot" | "prediction";
  source: string;
  summary: string;
  data_quality: string;
  category: string | null;
  severity: string | null;
  first_observed_at: string;
  last_observed_at: string;
  observation_count: number;
  feedback_status: FeedbackStatus;
  feedback_events: FeedbackEvent[];
  outcome_status: string | null;
  outcome_checked_at: string | null;
  // Phase 34 — a real automatic observation is also possible now.
  outcome_source: "human" | "automatic" | null;
  outcome_note: string | null;
  outcome_recorded_by: string | null;
  outcome_history: OutcomeHistoryEntry[];
  evaluation_status: string | null;
  schema_version: number;
  // Phase 29 — the authoritative identity reference. Only ever non-null
  // alongside customer_scope_status === "CUSTOMER_SCOPED" (a real VERIFIED
  // canonical customer) — never for MATCH_REVIEW_REQUIRED/CONFLICT/
  // UNMATCHED, which surface as "UNRESOLVED" here.
  canonical_customer_id?: string | null;
  customer_scope_status?: "CUSTOMER_SCOPED" | "GENERIC" | "UNRESOLVED" | null;
}

export interface LearningEvidenceList {
  evidence: LearningEvidenceRecord[];
}

export interface CategoryReadiness {
  status: "NOT_READY" | "COLLECTING_DATA" | "READY_FOR_EVALUATION";
  evidence_count: number;
  evaluable_count?: number;
}

export interface LearningDatasetExample {
  evidence_id: string;
  source: string;
  category: string | null;
  recommendation_type: string;
  timestamp: string;
  severity: string | null;
  data_quality: string;
  recommendation_status: FeedbackStatus;
  feedback_status: FeedbackStatus;
  outcome_status: string | null;
  outcome_source: "human" | null;
  evaluation_status: string;
  evaluation_timestamp: string | null;
  schema_version: number;
}

export interface LearningDataset {
  examples: LearningDatasetExample[];
  total_examples: number;
  evaluable_examples: number;
  // Phase 26, Part 9 — export-readiness metadata only.
  generated_at: string;
  schema_version: number;
  data_quality_status: "HEALTHY" | "WARNING" | "INVALID";
}

// Phase 25, Part 3 — Dataset Quality Validator.
export interface DatasetQualityResult {
  total_records: number;
  valid_records: number;
  invalid_records: number;
  warnings: string[];
  errors: string[];
  data_quality_status: "HEALTHY" | "WARNING" | "INVALID";
  // Phase 26, Part 5 — real timestamp of this specific validation call.
  // No history is persisted; this is not "last known" status.
  validated_at: string;
}

// Phase 26, Part 2 — Learning Accumulation Status. A literal value means
// no real timestamp exists yet — never a fabricated date.
export const DATA_NOT_AVAILABLE = "DATA_NOT_AVAILABLE" as const;

export interface AccumulationStatus {
  total_evidence_records: number;
  total_feedback_records: number;
  viewed_records: number;
  accepted_records: number;
  rejected_records: number;
  pending_feedback_records: number;
  total_outcomes: number;
  evaluable_records: number;
  human_outcomes: number;
  automatic_outcomes: number;
  first_evidence_at: string;
  latest_evidence_at: string;
  latest_feedback_at: string;
  latest_outcome_at: string;
}

// Phase 26, Part 4 — kept as two separate count blocks; never merge these.
export interface LifecycleHealth {
  recommendation_lifecycle: Record<FeedbackStatus, number>;
  outcome_states: Record<ManualOutcomeStatus, number>;
  total_records: number;
}

// Phase 26, Part 3 — objective, threshold-free classification only.
export type PendingFeedbackState = "PENDING_FEEDBACK" | "VIEWED_NO_DECISION" | "OUTCOME_PENDING" | "COMPLETE";

export interface PendingFeedbackItem {
  evidence_id: string;
  summary: string;
  status: PendingFeedbackState;
}

export interface PendingFeedbackResult {
  records: PendingFeedbackItem[];
  counts: Record<PendingFeedbackState, number>;
  total_records: number;
}

// Phase 36A — the SAME pending-feedback data regrouped into the MD-facing
// workflow vocabulary. No new lifecycle status is invented for a
// "recommendation" record — NOT_SUITABLE_FOR_LEARNING only ever holds
// non-"recommendation" evidence_type records (alert/snapshot/prediction).
export type WorkflowGroup = "NEEDS_DECISION" | "OUTCOME_PENDING" | "COMPLETED" | "NOT_SUITABLE_FOR_LEARNING";

export interface WorkflowGroupItem {
  evidence_id: string;
  summary: string;
  reason?: string;
}

export interface WorkflowGroupsResult {
  groups: Record<WorkflowGroup, WorkflowGroupItem[]>;
  counts: Record<WorkflowGroup, number>;
  total_records: number;
}

// Phase 26 — bundled operations view (Parts 2, 3, 4 in one response).
export interface LearningOperations {
  accumulation: AccumulationStatus;
  pending_feedback: PendingFeedbackResult;
  lifecycle: LifecycleHealth;
  workflow_groups: WorkflowGroupsResult;
}

// Phase 26, Part 7 — Express-process-local scheduler/collection health.
export interface JobStatus {
  lastRun: string | null;
  lastResult: "success" | "error" | null;
  lastError?: string;
}

export interface SnapshotSchedulerStatus {
  schedule: string;
  status: JobStatus & { lastSnapshotDate?: string };
}

export interface LearningCaptureStatus {
  schedule: string;
  status: JobStatus & { lastRecordCount?: number; captureActive: boolean };
}

export interface CollectionHealth {
  snapshotScheduler: SnapshotSchedulerStatus;
  learningCapture: LearningCaptureStatus;
}

export interface OutcomeSourceBreakdown {
  human: number;
  automatic: number;
}

// Phase 34.
export interface OutcomeDiversity {
  distinct_outcome_count: number;
  outcomes_represented: string[];
  evaluable_with_outcome_count: number;
  status: "NO_EVALUABLE_OUTCOMES" | "SINGLE_CLASS" | "DIVERSE";
}

export interface CustomerScopeBreakdown {
  customer_scoped: number;
  generic_business_scoped: number;
  unresolved_pending_review: number;
}

export interface ObservationSweepResult {
  checked: number;
  counts: Record<string, number>;
}

// Phase 35 — Learning Dataset Readiness. Deliberately its own type, not
// merged into TrainingReadiness above — a distinct, additive report.
export interface CategoryCoverageEntry {
  evidence_count: number;
  outcome_count: number;
  evaluable_count: number;
  success: number;
  failure: number;
  inconclusive: number;
  observed: number;
  customer_scoped_count: number;
  generic_scoped_count: number;
}

export interface DatasetReadinessReport {
  total_examples: number;
  outcome_labeled_examples: number;
  evaluable_examples: number;
  success_count: number;
  failure_count: number;
  inconclusive_count: number;
  observed_only_count: number;
  customer_scoped_examples: number;
  business_scoped_examples: number;
  data_quality_status: "HEALTHY" | "WARNING" | "INVALID";
  duplicate_count: number;
  leakage_risk: "NO_LEAKAGE_DETECTED" | "LEAKAGE_DETECTED" | "POINT_IN_TIME_UNAVAILABLE";
  temporal_coverage: {
    overall: { earliest: string | null; latest: string | null; span_days: number | null };
    evaluable: { earliest: string | null; latest: string | null; span_days: number | null };
    temporal_split_status: "TEMPORAL_SPLIT_READY" | "TEMPORAL_SPLIT_INSUFFICIENT_DATA";
    split_candidate: { train_candidate_count: number; validation_candidate_count: number; split_boundary_timestamp: string } | null;
  };
  category_coverage: {
    by_category: Record<string, CategoryCoverageEntry>;
    categories_with_evaluable_examples: string[];
    category_separation_required: boolean;
  };
  customer_coverage: {
    unique_customers: number;
    examples_per_customer: Record<string, number>;
    unique_customers_with_evaluable_outcome: number;
    max_customer_share_pct: number | null;
  };
  business_coverage: {
    unique_customers: number;
    recommendation_categories: string[];
    source_types: string[];
    date_range: { earliest: string | null; latest: string | null };
  };
  outcome_diversity: {
    status: "NO_OUTCOMES" | "ONE_CLASS_ONLY" | "DIVERSE_OUTCOMES";
    distinct_label_count: number;
    labels_represented: string[];
    supervised_example_count: number;
  };
  dataset_fingerprint: {
    dataset_version: string;
    generated_at: string;
    record_count: number;
    schema_version: number;
    data_quality_status: string;
    dataset_hash: string;
  };
  threshold_status: "THRESHOLD_NOT_DEFINED";
  blockers: string[];
  generated_at: string;
}

export interface TrainingCandidate {
  example_id: string;
  evidence_id: string;
  outcome_id: string | null;
  evaluation_id: string;
  feature_time: string | null;
  outcome_time: string | null;
  customer_scope: string | null;
  canonical_customer_id: string | null;
  category: string | null;
  feature_metadata: Record<string, unknown> | null;
  label: string | null;
  label_available: boolean;
  provenance: Record<string, unknown>;
  schema_version: number;
}

export interface TrainingCandidateExport {
  export_type: "TRAINING_CANDIDATE";
  generated_at: string;
  dataset_version: string;
  dataset_hash: string;
  candidate_count: number;
  candidates: TrainingCandidate[];
}

export interface TrainingReadiness {
  recommendations: {
    overall: CategoryReadiness;
    by_category: Record<string, CategoryReadiness>;
  };
  predictions: CategoryReadiness;
  alerts: CategoryReadiness;
  snapshots: CategoryReadiness;
  // Phase 25, Part 6 additions.
  data_collection_status: CategoryReadiness["status"];
  data_quality_status: DatasetQualityResult["data_quality_status"];
  data_quality_summary: {
    total_records: number;
    valid_records: number;
    invalid_records: number;
    warning_count: number;
  };
  evaluable_record_count: number;
  outcome_source_breakdown: OutcomeSourceBreakdown;
  // Phase 34 — additive; absent only if this page is pointed at a stale
  // cached response shape, never actually undefined from a current backend.
  outcome_diversity: OutcomeDiversity;
  customer_scope_breakdown: CustomerScopeBreakdown;
  blockers: string[];
  // Phase 26, Part 6 — "active" = at least one real record exists to date.
  collection_status: {
    evidence_collection_active: boolean;
    feedback_collection_active: boolean;
    outcome_collection_active: boolean;
  };
  training_readiness: "THRESHOLD_NOT_DEFINED";
  training_readiness_reason: string;
}
