import { apiGet, apiPost } from "./client";
import type {
  FollowUpConfig,
  FollowUpDashboard,
  FollowUpTask,
  QueueQuotationFollowupDraftsResult,
  QuotationDetail,
  QuotationFollowupDraftsResult,
  QuotationFollowUpStatus,
  QuotationStatusRecord,
  SweepResult,
  TaskPriority,
  TaskStatus,
} from "@/types/quotation-followup";

// Phase 58 — md/desk1/desk2 (server/src/routes/quotationFollowup.routes.ts).

export function getFollowUpDashboard() {
  return apiGet<FollowUpDashboard>("/api/quotation-followup/dashboard");
}

export function getQuotationDetail(quoteNo: string) {
  return apiGet<QuotationDetail>(`/api/quotation-followup/quotations/${encodeURIComponent(quoteNo)}`);
}

export function setQuotationStatus(quoteNo: string, status: QuotationFollowUpStatus, notes = "") {
  return apiPost<QuotationStatusRecord>(`/api/quotation-followup/quotations/${encodeURIComponent(quoteNo)}/status`, { status, notes });
}

export function convertQuotation(quoteNo: string, orderReference: string, notes = "") {
  return apiPost<Record<string, unknown>>(`/api/quotation-followup/quotations/${encodeURIComponent(quoteNo)}/convert`, {
    order_reference: orderReference,
    notes,
  });
}

export interface CreateTaskInput {
  quoteNo?: string | null;
  customerName: string;
  customerKey?: string | null;
  assignedTo: string;
  dueDate: string;
  priority?: TaskPriority;
  reason?: string;
  notes?: string;
  requiresExternalContact?: boolean;
}

export function createTask(input: CreateTaskInput) {
  return apiPost<FollowUpTask>("/api/quotation-followup/tasks", {
    quote_no: input.quoteNo,
    customer_name: input.customerName,
    customer_key: input.customerKey,
    assigned_to: input.assignedTo,
    due_date: input.dueDate,
    priority: input.priority ?? "MEDIUM",
    reason: input.reason ?? "",
    notes: input.notes ?? "",
    requires_external_contact: input.requiresExternalContact ?? false,
  });
}

export function getTasks() {
  return apiGet<{ tasks: FollowUpTask[] }>("/api/quotation-followup/tasks");
}

export interface UpdateTaskInput {
  status?: TaskStatus;
  notes?: string;
  appendNote?: string;
  nextFollowUpDate?: string;
  assignedTo?: string;
  dueDate?: string;
  priority?: TaskPriority;
}

export function updateTask(taskId: string, input: UpdateTaskInput) {
  return apiPost<FollowUpTask>(`/api/quotation-followup/tasks/${encodeURIComponent(taskId)}`, {
    status: input.status,
    notes: input.notes,
    append_note: input.appendNote,
    next_follow_up_date: input.nextFollowUpDate,
    assigned_to: input.assignedTo,
    due_date: input.dueDate,
    priority: input.priority,
  });
}

export function getFollowUpConfig() {
  return apiGet<FollowUpConfig>("/api/quotation-followup/config");
}

export function updateFollowUpConfig(changes: Partial<FollowUpConfig>) {
  return apiPost<FollowUpConfig>("/api/quotation-followup/config", changes);
}

export function runSweepNow() {
  return apiPost<SweepResult>("/api/quotation-followup/sweep");
}

// MASTER TASK v3, Part 8 — Tender & Quotation Agent, draft mode only.
// Never a real send — queue-followup-drafts only ever writes to the
// local TEST MODE outbox.
export function getQuotationFollowupDrafts() {
  return apiGet<QuotationFollowupDraftsResult>("/api/quotation-followup/draft-followups");
}

export function queueQuotationFollowupDrafts() {
  return apiPost<QueueQuotationFollowupDraftsResult>("/api/quotation-followup/queue-followup-drafts");
}
