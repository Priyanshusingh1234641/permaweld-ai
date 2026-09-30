import { apiGet } from "./client";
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
export function getTallyOverview() {
  return apiGet<TallyOverview>("/api/tally/overview");
}

export function getTallySales() {
  return apiGet<TallySales>("/api/tally/sales");
}

export function getTallyStock() {
  return apiGet<TallyStock>("/api/tally/stock");
}

export function getTallyOutstanding() {
  return apiGet<TallyOutstanding>("/api/tally/outstanding");
}

export function getTallyPurchases() {
  return apiGet<TallyPurchases>("/api/tally/purchases");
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
