// Mirrors fastapi_service/routers/collection_intelligence.py +
// fastapi_service/services/collection_intelligence_service.py (Phase 59).
import type { OutstandingCustomerRow } from "./outstanding-intelligence";

export interface CollectionPriorityRow extends OutstandingCustomerRow {
  customer_key: string | null;
  has_open_collection_task: boolean;
}

export interface CashVisibilityBucket {
  label: string;
  amount: number;
  bill_count: number;
}

export interface CashVisibility {
  as_of: string;
  status: "AVAILABLE" | "DATA_NOT_AVAILABLE";
  reason?: string;
  buckets: CashVisibilityBucket[];
  bucket_order: string[];
  excluded_unknown_due_date: { amount: number; bill_count: number };
  total_scheduled_amount: number;
  data_authority_note: string;
}

export interface SourceFreshness {
  source_id: string;
  path?: string;
  status: "FRESH" | "STALE" | "NOT_AVAILABLE" | "FAILED" | "NEVER_SYNCED";
  last_checked_at: string | null;
  last_successful_refresh_at: string | null;
}

export interface CollectionConfig {
  auto_task_creation_enabled: boolean;
  auto_task_min_risk: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  default_task_due_in_days: number;
  updated_at: string | null;
  updated_by: string | null;
  history: Array<{ timestamp: string; username: string; changes: Record<string, unknown> }>;
}

export interface CollectionDashboard {
  generated_for_date: string;
  collection_priorities: CollectionPriorityRow[];
  number_of_customers_with_outstanding: number;
  cash_visibility: CashVisibility;
  outstanding_freshness: SourceFreshness;
  config: CollectionConfig;
  data_authority_note: string;
}

export interface ManualPaymentEntry {
  date: string | null;
  client: string | null;
  invoice_no: string | null;
  amount_received: number | null;
  payment_mode: string | null;
  transaction_no: string | null;
  remarks: string | null;
  saved_at: string | null;
  source: "manual_entry_desk3";
}

export interface TallyReceiptEvent {
  event_type: "RECEIPT" | "PAYMENT";
  date: string | null;
  amount: number | null;
  voucher_no: string | null;
  raw_name: string | null;
  source: "tally_history";
}

export interface RecordedReceipts {
  client_name: string;
  customer_key: string | null;
  manual_entries: ManualPaymentEntry[];
  manual_entries_note: string;
  tally_vouchers: TallyReceiptEvent[];
  tally_vouchers_note: string;
  bill_level_settlement_available: boolean;
  bill_level_settlement_note: string;
}

export type CollectionTaskStatus = "PENDING" | "COMPLETED" | "POSTPONED" | "CANCELLED";
export type CollectionTaskPriority = "LOW" | "MEDIUM" | "HIGH";

export interface CollectionTask {
  task_id: string;
  quote_no: string | null;
  customer_name: string;
  customer_key: string | null;
  assigned_to: string;
  due_date: string;
  priority: CollectionTaskPriority;
  reason: string;
  notes: string;
  status: CollectionTaskStatus;
  next_follow_up_date: string | null;
  requires_external_contact: boolean;
  source: string;
  task_type: "collection";
  related_reference: string | null;
  related_amount: number | null;
  created_by: string;
  created_role: string;
  created_at: string;
  updated_at: string;
  history: Array<Record<string, unknown>>;
}

export interface SweepResult {
  status: "completed" | "skipped";
  reason?: string;
  tasks_created: string[];
  notifications_sent: string[];
}

// MASTER TASK v3, Part 8 — Collections Agent, draft mode only. Mirrors
// agent_core/collection_intelligence/followup_draft.py verbatim.
export interface CollectionFollowupDraft {
  client_name: string;
  risk: string;
  total_outstanding: number;
  subject: string;
  body: string;
}

export interface CollectionFollowupDraftsResult {
  status: "OK";
  drafts: CollectionFollowupDraft[];
}

export interface QueueFollowupDraftsResult {
  status: "OK";
  queued: { client_name: string; outbox_id: string }[];
}
