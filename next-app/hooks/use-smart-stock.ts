"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getSmartStockReport, triggerSmartStockAlertCheck } from "@/lib/api/smart-stock";

// MASTER TASK v3, Part 4 — Smart Stock Calculator. Same 5-minute staleTime
// convention as use-data-accuracy.ts/use-stock-intelligence.ts.
export function useSmartStockReport() {
  return useQuery({ queryKey: ["smart-stock-report"], queryFn: getSmartStockReport, staleTime: 5 * 60_000 });
}

export function useTriggerSmartStockAlertCheckMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: triggerSmartStockAlertCheck,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["smart-stock-report"] });
    },
  });
}
