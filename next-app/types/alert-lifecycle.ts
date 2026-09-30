// Smart Features Phase 9 — Alert Lifecycle. Mirrors
// agent_core/alerts/alert_lifecycle_service.py::list_lifecycle_for_role()'s
// real response shape verbatim. `data_quality` is deliberately absent from
// LifecycleCategory — Phase 9 Decision 2 excludes it from persisted
// lifecycle tracking entirely (its source, the Approval Engine, is
// in-memory only). See ALERT_LIFECYCLE_ARCHITECTURE.md.

export type LifecycleCategory = "outstanding" | "stock" | "quotation" | "sales" | "automation";
export type LifecycleStatus = "ACTIVE" | "RESOLVED";
export type LifecycleAcknowledgementStatus = "ACTIVE" | "ACKNOWLEDGED";

export interface LifecycleHistoryEvent {
  event: "first_seen" | "resolved" | "reactivated" | string;
  timestamp: string;
}

export interface LifecycleAcknowledgement {
  acknowledged_by: string;
  role: string;
  acknowledged_at: string;
}

export interface AlertLifecycleRecord {
  alert_id: string;
  category: LifecycleCategory;
  type: string;
  source: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  explanation: string;
  first_seen_at: string;
  last_seen_at: string;
  status: LifecycleStatus;
  history: LifecycleHistoryEvent[];
  acknowledgement_status: LifecycleAcknowledgementStatus;
  acknowledgement: LifecycleAcknowledgement | null;
}

export interface AlertLifecycleMeta {
  /** null until the scheduled observation job has run at least once —
   * the honest "HISTORY STARTS FROM..." boundary. Never backfilled. */
  activation_date: string | null;
  last_run_at: string | null;
  run_count: number;
}

export interface ObservationGap {
  gap_start: string;
  gap_end: string;
  missed_minutes: number;
}

export interface AlertHistoryResponse {
  records: AlertLifecycleRecord[];
  meta: AlertLifecycleMeta;
  observation_gaps: ObservationGap[];
}

// Not a stored status — a real, derived read of whether the most recent
// history event for this record was a genuine "reactivated" transition
// (see agent_core/alerts/alert_lifecycle_store.py's own docstring on why
// REACTIVATED is a transient event, not a persistent status).
export function wasRecentlyReactivated(record: AlertLifecycleRecord): boolean {
  const last = record.history[record.history.length - 1];
  return last?.event === "reactivated";
}
