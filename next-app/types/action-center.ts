// Phase 38 — Management Action Center. Mirrors
// agent_core/action_center/service.py's real return shape exactly. Every
// action traces to a real Phase 37 insight; approval/execution status is a
// thin label over the EXISTING agent_core.approval.approval_models
// ApprovalState machine — see that module's ApprovalRecord type in
// types/approvals.ts, reused unchanged below.
import type { ApprovalRecord, RiskCategory } from "./approvals";

export type ActionType =
  | "REVIEW_CUSTOMER"
  | "REVIEW_OUTSTANDING"
  | "REVIEW_QUOTATION"
  | "REVIEW_STOCK"
  | "REVIEW_SALES"
  | "REVIEW_DATA_QUALITY"
  | "REVIEW_TALLY"
  | "CONTACT_CUSTOMER"
  | "CREATE_FOLLOW_UP";

export type ActionLifecycleStatus =
  | "REVIEW_ONLY"
  | "PROPOSED"
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "EXECUTED"
  | "REJECTED"
  | "FAILED"
  | "CANCELLED";

// Phase 39 — persisted, so this record survives a backend process restart.
// ACTIVE means its source Business Intelligence insight is present in the
// CURRENT response; HISTORICAL means it isn't (most often because the
// underlying issue resolved) — the record and its real decided/executed
// status remain visible either way, never silently dropped.
export type ActionSourceStatus = "ACTIVE" | "HISTORICAL";

export interface ActionIntent {
  action_id: string;
  action_type: ActionType;
  title: string;
  reason: string;
  source_insight_id: string;
  // Phase 40 — the human-readable canonical key behind source_insight_id;
  // present only for debugging/audit, never rendered prominently.
  source_issue_key: string | null;
  source_recommendation_id: string | null;
  source_recommendation_reference: { recommendation?: string; source?: string } | null;
  source_modules: string[];
  canonical_customer_id: string | null;
  customer_display_name: string | null;
  required_role: string;
  risk_level: RiskCategory;
  data_quality: string | null;
  approval_required: boolean;
  execution_status: ActionLifecycleStatus;
  safe_action_type: string | null;
  related_page: string;
  created_at: string;
  updated_at: string;
  execution_result: string | null;
  failure_reason: string | null;
  source_status: ActionSourceStatus;
  approval: ApprovalRecord | null;
}

export interface ActionCenterSummary {
  generated_at: string;
  actions: ActionIntent[];
  total_actions: number;
  counts_by_status: Record<string, number>;
  kill_switch_active: boolean;
}
