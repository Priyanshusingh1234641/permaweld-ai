import { apiGet } from "./client";
import type { BusinessRisk, DemandRow, RevenueForecast } from "@/types/forecasting";

// Reuses the identical Express routes web/src/pages/Forecasting.tsx
// calls (server/src/routes/forecasting.routes.ts) — md-only.
export function getRevenueForecast() {
  return apiGet<RevenueForecast>("/api/forecasting/revenue");
}

export function getStockDemand() {
  return apiGet<{ rows: DemandRow[] }>("/api/forecasting/demand");
}

export function getBusinessRisks() {
  return apiGet<{ risks: BusinessRisk[] }>("/api/forecasting/risks");
}

// Real endpoint the legacy page never called — surfaced this batch as an
// on-demand "Get AI Summary" button, same pattern as Batch 4's Import
// Planning AI-advice buttons.
export function getAiForecastSummary() {
  return apiGet<{ summary: string }>("/api/forecasting/ai-summary");
}
