import { apiGet, apiPost } from "./client";
import type {
  CollectionConfig,
  CollectionDashboard,
  CollectionFollowupDraftsResult,
  CollectionTask,
  CollectionTaskPriority,
  CollectionTaskStatus,
  QueueFollowupDraftsResult,
  RecordedReceipts,
  SweepResult,
} from "@/types/collection-intelligence";

// Phase 59 — md/desk3 (server/src/routes/collectionIntelligence.routes.ts).

export function getCollectionDashboard() {
  return apiGet<CollectionDashboard>("/api/collection-intelligence/dashboard");
}

export function getRecordedReceipts(clientName: string) {
  return apiGet<RecordedReceipts>(`/api/collection-intelligence/receipts/${encodeURIComponent(clientName)}`);
}

export interface CreateCollectionTaskInput {
  customerName: string;
  customerKey?: string | null;
  assignedTo: string;
  dueDate: string;
  priority?: CollectionTaskPriority;
  reason?: string;
  notes?: string;
  relatedReference?: string | null;
  relatedAmount?: number | null;
}

export function createCollectionTask(input: CreateCollectionTaskInput) {
  return apiPost<CollectionTask>("/api/collection-intelligence/tasks", {
    customer_name: input.customerName,
    customer_key: input.customerKey,
    assigned_to: input.assignedTo,
    due_date: input.dueDate,
    priority: input.priority ?? "MEDIUM",
    reason: input.reason ?? "",
    notes: input.notes ?? "",
    related_reference: input.relatedReference,
    related_amount: input.relatedAmount,
  });
}

export function getCollectionTasks() {
  return apiGet<{ tasks: CollectionTask[] }>("/api/collection-intelligence/tasks");
}

export interface UpdateCollectionTaskInput {
  status?: CollectionTaskStatus;
  notes?: string;
  appendNote?: string;
  nextFollowUpDate?: string;
  assignedTo?: string;
  dueDate?: string;
  priority?: CollectionTaskPriority;
}

export function updateCollectionTask(taskId: string, input: UpdateCollectionTaskInput) {
  return apiPost<CollectionTask>(`/api/collection-intelligence/tasks/${encodeURIComponent(taskId)}`, {
    status: input.status,
    notes: input.notes,
    append_note: input.appendNote,
    next_follow_up_date: input.nextFollowUpDate,
    assigned_to: input.assignedTo,
    due_date: input.dueDate,
    priority: input.priority,
  });
}

export function getCollectionConfig() {
  return apiGet<CollectionConfig>("/api/collection-intelligence/config");
}

export function updateCollectionConfig(changes: Partial<CollectionConfig>) {
  return apiPost<CollectionConfig>("/api/collection-intelligence/config", changes);
}

export function runCollectionSweepNow() {
  return apiPost<SweepResult>("/api/collection-intelligence/sweep");
}

// MASTER TASK v3, Part 8 — Collections Agent, draft mode only. Never a
// real send — queue-followup-drafts only ever writes to the local TEST
// MODE outbox.
export function getCollectionFollowupDrafts() {
  return apiGet<CollectionFollowupDraftsResult>("/api/collection-intelligence/draft-followups");
}

export function queueCollectionFollowupDrafts() {
  return apiPost<QueueFollowupDraftsResult>("/api/collection-intelligence/queue-followup-drafts");
}
