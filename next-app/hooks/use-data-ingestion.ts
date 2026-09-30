"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getDataIngestionStatus, refreshDataSource } from "@/lib/api/data-ingestion";

// Phase 55 — Continuous Business Data Ingestion & Freshness.
export function useDataIngestionStatus() {
  return useQuery({ queryKey: ["data-ingestion-status"], queryFn: getDataIngestionStatus, staleTime: 15_000 });
}

export function useRefreshDataSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (sourceId?: string) => refreshDataSource(sourceId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["data-ingestion-status"] }),
  });
}
