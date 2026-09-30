"use client";
import { useQueries, useQuery } from "@tanstack/react-query";
import { getOverview, getOverviewYears } from "@/lib/api/dashboard";

export function useOverviewYears() {
  return useQuery({ queryKey: ["overview-years"], queryFn: getOverviewYears, staleTime: 5 * 60_000 });
}

export function useOverview(year: string | undefined) {
  return useQuery({
    queryKey: ["overview", year],
    queryFn: () => getOverview(year as string),
    enabled: Boolean(year),
    staleTime: 60_000,
  });
}

// Real per-year revenue history for the dashboard's revenue trend chart —
// each point is a genuine GET /api/overview?year= call, never a fabricated
// series (Part 14).
export function useOverviewHistory(years: string[]) {
  return useQueries({
    queries: years.map((year) => ({
      queryKey: ["overview", year],
      queryFn: () => getOverview(year),
      staleTime: 5 * 60_000,
    })),
  });
}
