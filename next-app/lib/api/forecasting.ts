import { apiGet } from "./client";
import type { AiForecastSummary, BusinessRisk, DemandRow, RevenueForecast } from "@/types/forecasting";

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
//
// RBAC audit fix (2026-11-19, Fix 5) — this is a genuine Claude call
// (~30-35s observed live, even on a cache miss) — a generous 90s client
// timeout (well above that observed latency) so a real-but-slow response
// is never mistaken for a hang, while a truly stuck request still fails
// cleanly instead of waiting forever. `regenerate` forwards to the
// backend's own cache-bypass (server/src/routes/forecasting.routes.ts /
// fastapi_service/routers/forecasting.py) — omitted (the default), a
// cached result from within the last 6h comes back near-instantly.
export function getAiForecastSummary(regenerate = false) {
  return apiGet<AiForecastSummary>(`/api/forecasting/ai-summary${regenerate ? "?regenerate=true" : ""}`, { timeoutMs: 90_000 });
}
