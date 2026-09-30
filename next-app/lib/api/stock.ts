import { apiGet } from "./client";
import type { DispatchLogRow, StockSummary } from "@/types/inventory";

export interface StockProductDetail {
  unit?: string;
  price_per_unit?: number;
  current_stock?: number;
}

export type { StockSummary };

// Read-only product catalog/pricing lookups — open to every desk on the
// backend (server/src/routes/stock.routes.ts), reused as-is by Tender,
// Quotation, Invoices, and Data Entry's Stock In tab. Never a separate
// price/catalog source.
export function getStockSummary() {
  return apiGet<StockSummary>("/api/stock/summary");
}

export function getStockProducts() {
  return apiGet<{ products: string[] }>("/api/stock/products");
}

export function getStockProductDetail(name: string) {
  return apiGet<StockProductDetail>(`/api/stock/products/${encodeURIComponent(name)}`);
}

// New this batch — see BATCH4_COMPLETION_REPORT.md's Stock Movement
// verification section. Real per-event dispatch/delivery rows.
export function getDispatchLog() {
  return apiGet<{ rows: DispatchLogRow[] }>("/api/stock/dispatch-log");
}
