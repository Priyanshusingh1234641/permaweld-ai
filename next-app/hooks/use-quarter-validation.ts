"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { getAiQuarterValidation, getQuarterValidationReport } from "@/lib/api/quarter-validation";

export function useQuarterValidationReport() {
  return useQuery({ queryKey: ["quarter-validation-report"], queryFn: getQuarterValidationReport, staleTime: 5 * 60_000 });
}

export function useAiQuarterValidationMutation() {
  return useMutation({ mutationFn: getAiQuarterValidation });
}
