"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getLiveSyncStatus, getLiveSyncTodaySummary, runLiveSync } from "@/lib/api/live-sync";

export function useLiveSyncStatus() {
  return useQuery({ queryKey: ["live-sync-status"], queryFn: getLiveSyncStatus, staleTime: 30_000 });
}

export function useLiveSyncTodaySummary() {
  return useQuery({ queryKey: ["live-sync-today"], queryFn: getLiveSyncTodaySummary, staleTime: 30_000 });
}

export function useRunLiveSyncMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: runLiveSync,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["live-sync-status"] });
      qc.invalidateQueries({ queryKey: ["live-sync-today"] });
    },
  });
}
