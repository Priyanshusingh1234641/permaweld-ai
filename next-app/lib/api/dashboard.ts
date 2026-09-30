import { apiGet } from "./client";
import type { OverviewData, OverviewYears } from "@/types/dashboard";

export function getOverviewYears() {
  return apiGet<OverviewYears>("/api/overview/years");
}

export function getOverview(year: string) {
  return apiGet<OverviewData>(`/api/overview?year=${encodeURIComponent(year)}`);
}
