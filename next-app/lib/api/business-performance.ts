import { apiGet, apiGetBlob, apiPost } from "./client";
import type { BusinessPerformanceOverview, DriverAnalysis, PerformanceTask, PerformanceTaskPriority, PerformanceTaskStatus, SalesPeriodComparison } from "@/types/business-performance";

// Phase 60 — md-only (server/src/routes/businessPerformance.routes.ts).

export function getBusinessPerformanceOverview() {
  return apiGet<BusinessPerformanceOverview>("/api/business-performance/overview");
}

export function getSalesPeriodComparison() {
  return apiGet<SalesPeriodComparison>("/api/business-performance/period-comparison");
}

export function getDriverAnalysis() {
  return apiGet<DriverAnalysis>("/api/business-performance/driver-analysis");
}

export function getExecutiveSummaryReportPdf() {
  return apiGetBlob("/api/business-performance/report");
}

export interface CreatePerformanceTaskInput {
  subject: string;
  relatedReference?: string | null;
  relatedAmount?: number | null;
  assignedTo: string;
  dueDate: string;
  priority?: PerformanceTaskPriority;
  reason?: string;
  notes?: string;
}

export function createPerformanceTask(input: CreatePerformanceTaskInput) {
  return apiPost<PerformanceTask>("/api/business-performance/tasks", {
    subject: input.subject,
    related_reference: input.relatedReference,
    related_amount: input.relatedAmount,
    assigned_to: input.assignedTo,
    due_date: input.dueDate,
    priority: input.priority ?? "MEDIUM",
    reason: input.reason ?? "",
    notes: input.notes ?? "",
  });
}

export function getPerformanceTasks() {
  return apiGet<{ tasks: PerformanceTask[] }>("/api/business-performance/tasks");
}

export interface UpdatePerformanceTaskInput {
  status?: PerformanceTaskStatus;
  notes?: string;
  appendNote?: string;
  assignedTo?: string;
  dueDate?: string;
  priority?: PerformanceTaskPriority;
}

export function updatePerformanceTask(taskId: string, input: UpdatePerformanceTaskInput) {
  return apiPost<PerformanceTask>(`/api/business-performance/tasks/${encodeURIComponent(taskId)}`, {
    status: input.status,
    notes: input.notes,
    append_note: input.appendNote,
    assigned_to: input.assignedTo,
    due_date: input.dueDate,
    priority: input.priority,
  });
}
