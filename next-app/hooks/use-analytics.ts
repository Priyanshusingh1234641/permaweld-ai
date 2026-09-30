"use client";
import { useQuery } from "@tanstack/react-query";
import { getGrowth, getSeasonal, getYearComparison } from "@/lib/api/analytics";

export function useYearComparison(year1: string | undefined, year2: string | undefined) {
  return useQuery({
    queryKey: ["analytics-year-comparison", year1, year2],
    queryFn: () => getYearComparison(year1 as string, year2 as string),
    enabled: Boolean(year1 && year2),
  });
}

export function useGrowth(year: string | undefined) {
  return useQuery({ queryKey: ["analytics-growth", year], queryFn: () => getGrowth(year as string), enabled: Boolean(year) });
}

export function useSeasonal(year: string | undefined) {
  return useQuery({ queryKey: ["analytics-seasonal", year], queryFn: () => getSeasonal(year as string), enabled: Boolean(year) });
}
