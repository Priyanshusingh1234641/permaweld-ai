import { apiGet } from "./client";
import type {
  ContributionContracts,
  ContributionCurrency,
  ContributionPeriods,
  ContributionProducts,
  ContributionShipments,
  ContributionSummary,
} from "@/types/contribution";

// md-only on the backend (server/src/routes/contribution.routes.ts's
// requireRole("md"), and _require_md() in the FastAPI router, which fails
// closed on an absent role). The page's own RequireRole gate is a
// convenience so a desk sees /unavailable instead of an error — it is not
// the enforcement point.

function periodQuery(start?: string, end?: string): string {
  if (!start || !end) return "";
  return `?period_start=${encodeURIComponent(start)}&period_end=${encodeURIComponent(end)}`;
}

export function getContributionPeriods() {
  return apiGet<ContributionPeriods>("/api/contribution/periods");
}

export function getContributionSummary(start?: string, end?: string) {
  return apiGet<ContributionSummary>(`/api/contribution/summary${periodQuery(start, end)}`);
}

export function getContributionProducts(start?: string, end?: string) {
  return apiGet<ContributionProducts>(`/api/contribution/products${periodQuery(start, end)}`);
}

export function getContributionShipments(start?: string, end?: string) {
  return apiGet<ContributionShipments>(`/api/contribution/shipments${periodQuery(start, end)}`);
}

export function getContributionCurrency(start?: string, end?: string, whatIfPct?: number) {
  const base = periodQuery(start, end);
  // Appended with the right separator whether or not a period is set, so
  // a what-if on the default period is not silently dropped.
  const sep = base ? "&" : "?";
  const suffix = whatIfPct === undefined ? "" : `${sep}what_if_pct=${whatIfPct}`;
  return apiGet<ContributionCurrency>(`/api/contribution/currency${base}${suffix}`);
}

export function getContributionContracts(start?: string, end?: string) {
  return apiGet<ContributionContracts>(`/api/contribution/contracts${periodQuery(start, end)}`);
}
