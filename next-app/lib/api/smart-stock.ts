import { apiGet, apiPost } from "./client";
import type { SmartStockPlan, StockAlertCheckResult } from "@/types/smart-stock";

// MASTER TASK v3, Part 4 — Smart Stock Calculator. Role comes from the
// authenticated JWT on the Express side (server/src/routes/
// smartStock.routes.ts) — md/desk4, mirrors stock-intelligence.ts.
export function getSmartStockReport() {
  return apiGet<SmartStockPlan>("/api/smart-stock/report");
}

// TEST MODE only — queues local-outbox notifications, never a real send.
export function triggerSmartStockAlertCheck() {
  return apiPost<StockAlertCheckResult>("/api/smart-stock/check-alerts");
}
