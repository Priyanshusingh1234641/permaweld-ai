"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  getAiCapitalAdvice,
  getAiImportAdvice,
  getCapitalAllocation,
  getFxImpact,
  getImportPlan,
  getStockAging,
  getVelocity,
} from "@/lib/api/import-planning";

export function useVelocity() {
  return useQuery({ queryKey: ["import-planning-velocity"], queryFn: getVelocity, staleTime: 5 * 60_000 });
}

export function useStockAging() {
  return useQuery({ queryKey: ["import-planning-stock-aging"], queryFn: getStockAging, staleTime: 5 * 60_000 });
}

export function useImportPlan(budgetInr: number) {
  return useQuery({ queryKey: ["import-planning-plan", budgetInr], queryFn: () => getImportPlan(budgetInr), staleTime: 5 * 60_000 });
}

export function useCapitalAllocation(availableCapital: number) {
  return useQuery({
    queryKey: ["import-planning-capital", availableCapital],
    queryFn: () => getCapitalAllocation(availableCapital),
    staleTime: 5 * 60_000,
  });
}

export function useFxImpact() {
  return useQuery({ queryKey: ["import-planning-fx"], queryFn: getFxImpact, staleTime: 5 * 60_000 });
}

// AI advice is fetched on demand (a button), not automatically — it's a
// real Claude call (ask_claude() in import_planning.py), not a cached
// static value, so it shouldn't fire on every render/budget keystroke.
export function useAiImportAdviceMutation() {
  return useMutation({ mutationFn: getAiImportAdvice });
}

export function useAiCapitalAdviceMutation() {
  return useMutation({ mutationFn: getAiCapitalAdvice });
}
