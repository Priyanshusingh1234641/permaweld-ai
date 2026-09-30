import { apiGet } from "./client";
import type {
  CapitalAllocationData,
  FxImpactRow,
  ImportPlanRow,
  RowsWithFreshness,
  StockAgingRow,
  VelocityRow,
} from "@/types/import-planning";

// Reuses the identical Express routes web/src/pages/ImportPlanning.tsx
// calls (server/src/routes/importPlanning.routes.ts) — md-only on the
// backend. Every field is exactly what import_planning.py already
// computes; `source_last_updated` is the one additive field this batch's
// backend change introduced (see BATCH4_COMPLETION_REPORT.md).
export function getVelocity() {
  return apiGet<RowsWithFreshness<VelocityRow>>("/api/import-planning/velocity");
}

export function getStockAging() {
  return apiGet<RowsWithFreshness<StockAgingRow>>("/api/import-planning/stock-aging");
}

export function getImportPlan(budgetInr: number) {
  return apiGet<RowsWithFreshness<ImportPlanRow>>(`/api/import-planning/plan?budget_inr=${budgetInr}`);
}

export function getCapitalAllocation(availableCapital: number) {
  return apiGet<CapitalAllocationData>(`/api/import-planning/capital-allocation?available_capital=${availableCapital}`);
}

export function getFxImpact() {
  return apiGet<RowsWithFreshness<FxImpactRow>>("/api/import-planning/fx-impact");
}

export function getAiImportAdvice(budget: number) {
  return apiGet<{ advice: string }>(`/api/import-planning/ai-import-advice?budget=${budget}`);
}

export function getAiCapitalAdvice(capital: number) {
  return apiGet<{ advice: string }>(`/api/import-planning/ai-capital-advice?capital=${capital}`);
}
