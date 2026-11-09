// Phase 58 — types for the Customer Follow-up & Quotation-to-Order API
// (fastapi_service/services/quotation_followup_service.py,
// agent_core/quotation_followup/*).

export type QuotationFollowUpStatus = "PENDING" | "ACCEPTED" | "REJECTED" | "EXPIRED" | "CONVERTED";
export type TaskStatus = "PENDING" | "COMPLETED" | "POSTPONED" | "CANCELLED";
export type TaskPriority = "LOW" | "MEDIUM" | "HIGH";

export interface QuotationSummary {
  quote_no: string;
  client_name: string;
  date: string | null;
  grand_total: number | null;
  category: string | null;
  validity_date: string | null;
  days_to_expiry: number | null;
  status: QuotationFollowUpStatus;
  stored_status: QuotationFollowUpStatus | null;
  order_reference: string | null;
  notes: string;
}

export interface FollowUpDashboard {
  generated_for_date: string;
  total_active_quotations: number;
  excluded_duplicate_count: number;
  pending: QuotationSummary[];
  nearing_expiry: QuotationSummary[];
  expired_unresolved: QuotationSummary[];
  accepted_awaiting_conversion: QuotationSummary[];
  no_followup_recorded: QuotationSummary[];
  by_quote_no: Record<string, QuotationSummary>;
}

export interface FollowUpTask {
  task_id: string;
  quote_no: string | null;
  customer_name: string;
  customer_key: string | null;
  assigned_to: string;
  due_date: string;
  priority: TaskPriority;
  reason: string;
  notes: string;
  status: TaskStatus;
  next_follow_up_date: string | null;
  requires_external_contact: boolean;
  source: string;
  created_by: string;
  created_role: string;
  created_at: string;
  updated_at: string;
  history: Array<Record<string, unknown>>;
}

export interface QuotationStatusRecord {
  quote_no: string;
  status: QuotationFollowUpStatus;
  order_reference: string | null;
  notes: string;
  updated_by: string;
  updated_role: string;
  created_at: string;
  updated_at: string;
  history: Array<Record<string, unknown>>;
}

export interface QuotationDetail {
  quotation: Record<string, unknown>;
  status: QuotationStatusRecord | { status: "PENDING"; history: [] };
  validity_date: string | null;
  days_to_expiry: number | null;
  tasks: FollowUpTask[];
  customer_context: {
    display_name: string | null;
    known_since: string | null;
    last_interaction: string | null;
    metrics: Record<string, unknown>;
    recent_events: Array<Record<string, unknown>>;
    data_completeness_note: string;
  } | null;
}

export interface FollowUpConfig {
  default_validity_days: number;
  expiry_warning_days: number;
  auto_task_days_after_send: number;
  default_follow_up_interval_days: number;
  auto_task_creation_enabled: boolean;
  updated_at: string | null;
  updated_by: string | null;
  history: Array<Record<string, unknown>>;
}

export interface SweepResult {
  status: "completed" | "skipped";
  reason?: string;
  expired: string[];
  tasks_created: string[];
  notifications_sent: string[];
}

// MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.
// Mirrors agent_core/quotation_followup/followup_draft.py verbatim.
export interface QuotationFollowupDraft {
  quote_no: string;
  client_name: string;
  quote_date: string;
  subject: string;
  body: string;
}

export interface QuotationFollowupDraftsResult {
  status: "OK";
  drafts: QuotationFollowupDraft[];
}

export interface QueueQuotationFollowupDraftsResult {
  status: "OK";
  queued: { quote_no: string; client_name: string; outbox_id: string }[];
}
