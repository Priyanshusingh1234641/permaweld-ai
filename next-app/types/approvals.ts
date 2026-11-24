// Mirrors agent_core/approval/approval_models.py (ApprovalContext,
// ApprovalRecord) and agent_core/actions/{action_types,
// safe_action_executor}.py (SafeActionType, ExecutionStatus, ActionRecord)
// verbatim — see APPROVAL_STATE_MACHINE.md / SAFE_ACTION_CAPABILITY_REPORT.md
// for the full semantics.

export type RiskCategory = "low" | "medium" | "high" | "critical";

export type ApprovalState =
  | "pending"
  | "under_review"
  | "approved"
  | "rejected"
  | "expired"
  | "executed"
  | "failed";

// The exhaustive transition table from agent_core/approval/approval_rules.py
// — used to decide which actions the UI offers for a given state, never
// guessed. The backend re-validates every transition regardless.
export const VALID_TRANSITIONS: Record<ApprovalState, ApprovalState[]> = {
  pending: ["under_review", "approved", "rejected", "expired"],
  under_review: ["approved", "rejected", "expired"],
  approved: ["executed", "failed", "expired"],
  rejected: [],
  expired: [],
  executed: [],
  failed: ["executed"],
};

export interface ApprovalContext {
  candidate_id: string;
  event_id: string;
  recommended_action: string;
  reason: string;
  risk_level: RiskCategory;
  supporting_agents: string[];
  data_quality: "HIGH" | "MEDIUM" | "LOW" | null;
  captured_at: string;
}

export interface ApprovalHistoryEntry {
  event: string;
  timestamp: string;
  state: string;
  [key: string]: unknown;
}

export interface ApprovalRecord {
  approval_id: string;
  context: ApprovalContext;
  state: ApprovalState;
  created_at: string;
  expires_at: string | null;
  reviewer: string | null;
  reviewer_role: string | null;
  // Multi-person accounts — the real person behind `reviewer` (a shared
  // login like "md" can be several people). Absent on a record reviewed
  // before this field existed — fall back to `reviewer` for display.
  reviewer_name: string | null;
  decision_reason: string | null;
  decided_at: string | null;
  executed_action_type: string | null;
  history: ApprovalHistoryEntry[];
}

export type SafeActionType =
  | "create_internal_task"
  | "create_review_item"
  | "generate_report"
  | "generate_followup_reminder"
  | "mark_followup_required"
  | "create_action_draft";

export const SAFE_ACTION_TYPES: { value: SafeActionType; label: string }[] = [
  { value: "create_internal_task", label: "Create internal task" },
  { value: "create_review_item", label: "Create review item" },
  { value: "generate_report", label: "Generate report" },
  { value: "generate_followup_reminder", label: "Generate follow-up reminder" },
  { value: "mark_followup_required", label: "Mark follow-up required" },
  { value: "create_action_draft", label: "Create action draft" },
];

// Phase 38 — kill_switch_active added: SafeActionExecutor now checks the
// automation Kill Switch before executing (agent_core/actions/
// safe_action_executor.py), never cached under an idempotency key since
// the switch can be deactivated later.
export type ExecutionStatus = "executed" | "failed" | "action_not_available" | "forbidden" | "not_approved" | "kill_switch_active";

export interface ActionRecord {
  action_id: string;
  approval_id: string;
  action_type: string;
  idempotency_key: string;
  execution_status: ExecutionStatus;
  created_at: string;
  result_summary: string;
  error: string | null;
}

// agent_core/orchestration/insight_combiner.py::check_outstanding_discrepancy()
// — Part 13's critical data-authority warning shape, verbatim.
export interface OutstandingDiscrepancyWarning {
  warning: "OUTSTANDING_DATA_SOURCE_DISCREPANCY";
  authoritative_source: string;
  authoritative_value: number;
  non_authoritative_source: string;
  non_authoritative_value_description: unknown;
  resolution: string;
}

// MASTER TASK v4, Phase 7 — unified pending-actions list. Mirrors
// fastapi_service/services/unified_approvals_service.py exactly.
export type UnifiedSourceType = "rfq" | "payment_chaser" | "challan" | "tender" | "whatsapp_outbound" | "management_action";

export interface UnifiedPendingItem {
  source_type: UnifiedSourceType;
  item_id: string;
  title: string;
  summary: string;
  created_at: string;
  created_by: string | null;
  related_page: string;
}

export interface UnifiedPendingResponse {
  pending: UnifiedPendingItem[];
  total_pending: number;
  counts_by_source: Record<string, number>;
  source_errors: Record<string, string>;
}
