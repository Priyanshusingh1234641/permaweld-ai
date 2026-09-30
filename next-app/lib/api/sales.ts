import { apiGet } from "./client";
import type { SalesOverview } from "@/types/sales";

// Reuses the identical Express routes web/src/pages/Sales.tsx calls
// (server/src/routes/sales.routes.ts) — md/desk1-only on the backend.
export function getSalesYears() {
  return apiGet<{ years: string[] }>("/api/sales/years");
}

export function getSalesOverview(year: string) {
  return apiGet<SalesOverview>(`/api/sales/overview?year=${encodeURIComponent(year)}`);
}
