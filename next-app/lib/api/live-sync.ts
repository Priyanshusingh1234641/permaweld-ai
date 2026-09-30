import { apiGet, apiPost } from "./client";
import type { LiveSyncResult, LiveSyncStatus, LiveSyncTodaySummary } from "@/types/tally";

// Reuses the identical Express routes web/src/pages/LiveSync.tsx calls
// (server/src/routes/liveSync.routes.ts) — md-only on the backend. Loads
// Tally Excel exports into the local SQLite database and generates
// freshness alerts; this is the "Sync" nav item under the Tally group.
export function getLiveSyncStatus() {
  return apiGet<LiveSyncStatus>("/api/live-sync/status");
}

export function getLiveSyncTodaySummary() {
  return apiGet<LiveSyncTodaySummary>("/api/live-sync/today-summary");
}

export function runLiveSync() {
  return apiPost<LiveSyncResult>("/api/live-sync/sync");
}
