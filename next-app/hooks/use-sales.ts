"use client";
import { useQuery } from "@tanstack/react-query";
import { getSalesOverview, getSalesYears } from "@/lib/api/sales";

export function useSalesYears() {
  return useQuery({ queryKey: ["sales-years"], queryFn: getSalesYears, staleTime: 5 * 60_000 });
}

export function useSalesOverview(year: string | undefined) {
  return useQuery({
    queryKey: ["sales-overview", year],
    queryFn: () => getSalesOverview(year as string),
    enabled: Boolean(year),
    staleTime: 60_000,
  });
}
