import { apiGet, apiPost } from "./client";
import type { DataIngestionStatusResponse, DataSourceStatus, DataIngestionRefreshAllResponse } from "@/types/data-ingestion";

// Phase 55 — md-only (server/src/routes/dataIngestion.routes.ts).
export function getDataIngestionStatus() {
  return apiGet<DataIngestionStatusResponse>("/api/data-ingestion/status");
}

// Omit sourceId to refresh every registered source at once.
export function refreshDataSource(sourceId?: string) {
  return apiPost<DataSourceStatus | DataIngestionRefreshAllResponse>("/api/data-ingestion/refresh", sourceId ? { source_id: sourceId } : {});
}
