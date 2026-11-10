// Smart Features Phase 9 — Alert Lifecycle. Mirrors
// agent_core/alerts/alert_lifecycle_service.py::list_lifecycle_for_role()'s
// real response shape verbatim. `data_quality` is deliberately absent from
// LifecycleCategory — Phase 9 Decision 2 excludes it from persisted
// lifecycle tracking entirely (its source, the Approval Engine, is
// in-memory only). See ALERT_LIFECYCLE_ARCHITECTURE.md.
//
// MASTER TASK v3, Part 2 added a 6th observer, `_observe_data_accuracy`,
// to alert_observation.py's `_OBSERVERS` tuple — so the backend has
// already been persisting real `data_accuracy` lifecycle records since
// Part 2. Part 5 found this type (and every place it's used as a lookup
// key below) never updated to match, meaning a real data_accuracy record
// was silently filtered out of /alert-history's own category filter
// (`ALL_CATEGORIES.includes` check) and would have rendered with an
// undefined label/href anywhere else it was looked up by category.

// MASTER TASK v3, Item 8b (2026-11-10) added a 7th observer,
// `_observe_smart_stock`, to alert_observation.py's `_OBSERVERS` tuple —
// the NEW, Tally-based Smart Stock Calculator, distinct from the older
// Excel-sourced "stock" category. Added here (and every lookup below)
// in the SAME commit as the backend change, unlike data_accuracy's own
// history above — never repeat that gap.
export type LifecycleCategory = "outstanding" | "stock" | "smart_stock" | "quotation" | "sales" | "automation" | "data_accuracy";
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
