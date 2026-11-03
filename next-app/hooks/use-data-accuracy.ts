"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getDataAccuracyReport, rebuildAnalyticsStore } from "@/lib/api/data-accuracy";

// MASTER TASK v3, Part 2 — Data Accuracy Agent. 5-minute staleTime matches
// the other composed-endpoint pages (command-center, stock-intelligence).
export function useDataAccuracyReport() {
  return useQuery({ queryKey: ["data-accuracy-report"], queryFn: getDataAccuracyReport, staleTime: 5 * 60_000 });
}

export function useRebuildAnalyticsStoreMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: rebuildAnalyticsStore,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["data-accuracy-report"] });
    },
  });
}
