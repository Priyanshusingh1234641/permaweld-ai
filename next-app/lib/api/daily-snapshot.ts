import { apiGet, apiPost } from "./client";
import type { DailyComparison, DailySnapshot, SnapshotListResponse } from "@/types/daily-snapshot";

// Smart Features Phase 2 — Daily Historical Snapshot Infrastructure.
// Role comes from the authenticated JWT on the Express side, not from
// these calls. md-only (server/src/routes/dailySnapshot.routes.ts).

export function captureSnapshot(snapshotDate?: string) {
  return apiPost<DailySnapshot>("/api/daily-snapshot/capture", snapshotDate ? { snapshot_date: snapshotDate } : {});
}

export function listSnapshots() {
  return apiGet<SnapshotListResponse>("/api/daily-snapshot/list");
}

export function getDailyComparison() {
  return apiGet<DailyComparison>("/api/daily-snapshot/comparison");
}
