import { apiGet, apiPost } from "./client";
import type { AnalyticsStoreRebuildResult, DataAccuracyReport } from "@/types/data-accuracy";

// MASTER TASK v3, Part 2 — Data Accuracy Agent. Role comes from the
// authenticated JWT on the Express side (server/src/routes/
// dataAccuracy.routes.ts) — md-only (mirrors INTELLIGENCE_ROLES).
export function getDataAccuracyReport() {
  return apiGet<DataAccuracyReport>("/api/data-accuracy/report");
}

export function rebuildAnalyticsStore() {
  return apiPost<AnalyticsStoreRebuildResult>("/api/data-accuracy/rebuild");
}
