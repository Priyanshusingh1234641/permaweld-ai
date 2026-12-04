import { apiGet } from "./client";
import type { PeriodRange } from "@/lib/period/compute-period";
import type {
  TallyAnalytics,
  TallyOutstanding,
  TallyOverview,
  TallyPurchases,
  TallyQuickQuestions,
  TallySales,
  TallyStock,
} from "@/types/tally";

// Reuses the identical Express routes web/src/pages/Tally.tsx calls
// (server/src/routes/tally.routes.ts) — md-only on the backend.

// Added 2026-12-04 (global period selector) — overview/sales/purchases
// now accept an optional explicit date range (server/src/routes/
// tally.routes.ts's cachedPeriodGet() forwards it to fastapi_service/
// routers/tally.py's own from_date/to_date params). Omitting `period`
// keeps the original full-history/current-FY behavior unchanged.
// stock/outstanding have no period of their own (current-balance
// snapshots — see tally.py's own docstrings) and keep their original,
// unparameterized signatures below.
function periodQueryString(period?: PeriodRange): string {
  if (!period) return "";
  const params = new URLSearchParams({ from_date: period.from, to_date: period.to });
  return `?${params.toString()}`;
}

export function getTallyOverview(period?: PeriodRange) {
  return apiGet<TallyOverview>(`/api/tally/overview${periodQueryString(period)}`);
}

export function getTallySales(period?: PeriodRange) {
  return apiGet<TallySales>(`/api/tally/sales${periodQueryString(period)}`);
}

export function getTallyStock() {
  return apiGet<TallyStock>("/api/tally/stock");
}

export function getTallyOutstanding() {
  return apiGet<TallyOutstanding>("/api/tally/outstanding");
}

export function getTallyPurchases(period?: PeriodRange) {
  return apiGet<TallyPurchases>(`/api/tally/purchases${periodQueryString(period)}`);
}

export function getTallyAnalytics(currentRate: number, newRate: number) {
  return apiGet<TallyAnalytics>(`/api/tally/analytics?current_rate=${currentRate}&new_rate=${newRate}`);
}

export function getTallyQuickQuestions() {
  return apiGet<TallyQuickQuestions>("/api/tally/quick-questions");
}

// No dedicated "ask" wrapper — the AI Chat tab reuses Batch 1's shared
// AgentChat component pointed at POST /api/tally/ask directly (same
// {query, history} -> {answer} shape it was generalized from).
