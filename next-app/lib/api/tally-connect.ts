import { apiGet, apiPost } from "./client";
import type {
  TallyAgentQueryResult,
  TallyBusinessSummary,
  TallyConnectFetchResult,
  TallyConnectStatus,
  TallyDataQuality,
  TallyIngestionStatus,
} from "@/types/tally";

// Reuses the identical Express routes web/src/pages/TallyConnect.tsx
// calls (server/src/routes/tallyConnect.routes.ts) — md-only on the
// backend. Live HTTP connection to TallyPrime's own built-in server —
// distinct from, and not to be confused with, the Excel-export-based
// Tally tabs.
export function getTallyConnectStatus() {
  return apiGet<TallyConnectStatus>("/api/tally-connect/status");
}

export function saveTallyConnectConfig(host: string, port: number) {
  return apiPost<TallyConnectStatus>("/api/tally-connect/config", { host, port });
}

export function fetchTallyConnect(type: "sales" | "stock" | "outstanding") {
  return apiGet<TallyConnectFetchResult>(`/api/tally-connect/fetch/${type}`);
}

// Tally AI Agent — real, native Tally intelligence (agent_core.
// tally_history / agent_core.tally_intelligence). md-only, same backend
// gate as everything else in this router.
export function getTallyIngestionStatus() {
  return apiGet<TallyIngestionStatus>("/api/tally-connect/ingestion-status");
}

export function runTallyHistoricalIngestion(fromDate?: string, toDate?: string) {
  return apiPost<{ status: string; records_fetched: number; records_added: number; duplicates_skipped: number; errors: string[] }>(
    "/api/tally-connect/ingest-historical",
    { from_date: fromDate, to_date: toDate }
  );
}

export function getTallyDataQuality() {
  return apiGet<TallyDataQuality>("/api/tally-connect/data-quality");
}

export function getTallyBusinessSummary() {
  return apiGet<TallyBusinessSummary>("/api/tally-connect/business-summary");
}

export function queryTallyAgent(question: string, canonicalCustomerId?: string) {
  return apiPost<TallyAgentQueryResult>("/api/tally-connect/query", { question, canonical_customer_id: canonicalCustomerId });
}
