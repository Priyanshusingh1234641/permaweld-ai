import { apiGet, apiPost } from "./client";
import type { DailyBriefing, DollarIntelligence } from "@/types/daily-intelligence";
import type { DailySummary } from "@/types/daily-summary";

// Reuses the identical Express routes web/src/pages/CommandCenter.tsx
// calls (server/src/routes/commandCenter.routes.ts) — md-only. Named
// "Daily Intelligence" here, never "AI Command Center" (that name is
// reserved for the unrelated Agent Core registry/health page at /agents).
export function getDailyBriefing(forceRefresh = false) {
  return apiGet<DailyBriefing>(`/api/command-center/daily-briefing${forceRefresh ? "?force_refresh=true" : ""}`);
}

export function getDollarIntelligence() {
  return apiGet<DollarIntelligence>("/api/command-center/dollar");
}

// Smart Features Phase 1 — Daily Business Intelligence summary. Composed
// server-side from 4 already-verified agent_core agents; role comes from
// the authenticated JWT on the Express side, not from this call. md-only
// (server/src/routes/agentCoreTest.routes.ts).
export function getDailySummary() {
  return apiPost<DailySummary>("/api/agent-core-test/daily-summary", {});
}
