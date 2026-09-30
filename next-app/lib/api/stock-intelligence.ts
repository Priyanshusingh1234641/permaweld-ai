import { apiGet } from "./client";
import type { DispatchConsumptionTrends, StockComparisonResponse, StockIntelligenceCurrent } from "@/types/stock-intelligence";

// Smart Features Phase 4 — Smart Stock Intelligence. Role comes from the
// authenticated JWT on the Express side. Both endpoints are md/desk4
// (mirrors STOCK_ROLES) — server/src/routes/stockIntelligence.routes.ts.
export function getStockIntelligence() {
  return apiGet<StockIntelligenceCurrent>("/api/stock-intelligence/current");
}

export function getStockComparison() {
  return apiGet<StockComparisonResponse>("/api/stock-intelligence/comparison");
}

// Phase 12, Part 4 — Dispatch Consumption Trends. Same md/desk4 gate.
export function getDispatchConsumptionTrends() {
  return apiGet<DispatchConsumptionTrends>("/api/stock-intelligence/dispatch-trends");
}
