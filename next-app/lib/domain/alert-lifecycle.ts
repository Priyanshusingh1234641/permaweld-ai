import type { AlertLifecycleRecord } from "@/types/alert-lifecycle";
import { wasRecentlyReactivated } from "@/types/alert-lifecycle";

// Smart Features Phase 9 Part C/F — Alert Lifecycle Intelligence. Every
// function here is a plain, literal computation over REAL persisted
// timestamps/counts already returned by the backend — no weighting, no
// invented risk score, no arbitrary formula. If there isn't enough real
// history to make a computation meaningful, the caller shows "DATA NOT
// AVAILABLE" rather than calling these functions on too little data — see
// ALERT_HISTORY_DATA_MODEL.md.

export function daysActive(record: AlertLifecycleRecord, now: Date = new Date()): number {
  const first = new Date(record.first_seen_at).getTime();
  return Math.max(0, (now.getTime() - first) / (1000 * 60 * 60 * 24));
}

export function countReactivations(record: AlertLifecycleRecord): number {
  return record.history.filter((h) => h.event === "reactivated").length;
}

// "Longest active" — a plain sort of currently-ACTIVE records by their
// real first_seen_at, oldest first. Never a computed urgency score.
export function longestActiveFirst(records: AlertLifecycleRecord[]): AlertLifecycleRecord[] {
  return records
    .filter((r) => r.status === "ACTIVE")
    .sort((a, b) => new Date(a.first_seen_at).getTime() - new Date(b.first_seen_at).getTime());
}

// "Repeated problems" — records with at least one genuine reactivation
// (i.e. resolved, then genuinely observed again), sorted by how many
// times, most-repeated first. Never a fabricated frequency estimate.
export function mostRepeatedFirst(records: AlertLifecycleRecord[]): { record: AlertLifecycleRecord; reactivations: number }[] {
  return records
    .map((record) => ({ record, reactivations: countReactivations(record) }))
    .filter((r) => r.reactivations > 0)
    .sort((a, b) => b.reactivations - a.reactivations);
}

// "Recently resolved" — RESOLVED records whose own real `resolved` history
// event falls within the given window. Never inferred from last_seen_at
// alone (a record could be RESOLVED long after it was last truly active
// if the scheduler had a gap — see Part D).
export function recentlyResolved(records: AlertLifecycleRecord[], withinHours: number, now: Date = new Date()): AlertLifecycleRecord[] {
  const cutoff = now.getTime() - withinHours * 60 * 60 * 1000;
  return records.filter((r) => {
    if (r.status !== "RESOLVED") return false;
    const resolvedEvent = [...r.history].reverse().find((h) => h.event === "resolved");
    if (!resolvedEvent) return false;
    return new Date(resolvedEvent.timestamp).getTime() >= cutoff;
  });
}

export function recentlyReactivated(records: AlertLifecycleRecord[]): AlertLifecycleRecord[] {
  return records.filter(wasRecentlyReactivated);
}

export { wasRecentlyReactivated };

function humanizeType(type: string): string {
  return type.replace(/_/g, " ");
}

// Smart Features Phase 9 Part G — "Show alert history" / "What issues are
// still active?" etc. A short spoken summary only, built from the SAME
// real persisted records the /alert-history page renders — never a
// hallucinated summary, never reading the full record list aloud.
export function buildAlertHistorySpokenSummary(response: { records: AlertLifecycleRecord[]; meta: { activation_date: string | null } }): string {
  if (response.meta.activation_date === null) {
    return "Alert history is still being collected. Check back after the observation scheduler completes its first run.";
  }
  const active = response.records.filter((r) => r.status === "ACTIVE").length;
  const resolvedRecently = recentlyResolved(response.records, 7 * 24).length;
  const reappearing = mostRepeatedFirst(response.records).length;
  const longest = longestActiveFirst(response.records)[0];

  const parts: string[] = [`There ${active === 1 ? "is" : "are"} ${active} active alert${active === 1 ? "" : "s"}`];
  if (longest) {
    const days = Math.floor(daysActive(longest));
    parts.push(`the longest-active is ${humanizeType(longest.type)}, active for ${days} day${days === 1 ? "" : "s"}`);
  }
  parts.push(`${resolvedRecently} resolved in the last 7 days`);
  if (reappearing > 0) {
    parts.push(`${reappearing} alert${reappearing === 1 ? "" : "s"} reappeared after resolving`);
  }
  return `${parts.join("; ")}.`;
}
