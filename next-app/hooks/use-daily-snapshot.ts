"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { captureSnapshot, getDailyComparison, listSnapshots } from "@/lib/api/daily-snapshot";

// Smart Features Phase 2. The comparison only changes once/day at most (a
// new snapshot), so a generous staleTime avoids re-fetching on every
// dashboard mount — consistent with useDailySummary's own 5-minute window.
export function useDailyComparison() {
  return useQuery({ queryKey: ["daily-comparison"], queryFn: getDailyComparison, staleTime: 5 * 60_000 });
}

export function useSnapshotHistory() {
  return useQuery({ queryKey: ["snapshot-history"], queryFn: listSnapshots, staleTime: 5 * 60_000 });
}

export function useCaptureSnapshotMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (snapshotDate?: string) => captureSnapshot(snapshotDate),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["daily-comparison"] });
      queryClient.invalidateQueries({ queryKey: ["snapshot-history"] });
    },
  });
}
