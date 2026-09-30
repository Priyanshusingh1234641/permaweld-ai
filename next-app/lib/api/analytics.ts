import { apiGet } from "./client";
import type { GrowthData, SeasonalData, YearComparisonData } from "@/types/analytics";

// Reuses the identical Express routes web/src/pages/Analytics.tsx calls
// (server/src/routes/analytics.routes.ts) — md-only. All 3 read
// utils/sales_loader.py's Excel-based sales register — the same real,
// current-fiscal-year source the already-migrated Sales page uses, never
// the stale SQLite tables Forecasting/Import Planning warn about.
export function getYearComparison(year1: string, year2: string) {
  return apiGet<YearComparisonData>(`/api/analytics/year-comparison?year1=${encodeURIComponent(year1)}&year2=${encodeURIComponent(year2)}`);
}

export function getGrowth(year: string) {
  return apiGet<GrowthData>(`/api/analytics/growth?year=${encodeURIComponent(year)}`);
}

export function getSeasonal(year: string) {
  return apiGet<SeasonalData>(`/api/analytics/seasonal?year=${encodeURIComponent(year)}`);
}
