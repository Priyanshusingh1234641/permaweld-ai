"use client";
import { useMutation } from "@tanstack/react-query";
import { predictCashFlow, predictPricing, predictTenderWin } from "@/lib/api/predictions";

export function useTenderWinMutation() {
  return useMutation({ mutationFn: predictTenderWin });
}

export function useCashFlowMutation() {
  return useMutation({ mutationFn: predictCashFlow });
}

export function usePricingMutation() {
  return useMutation({ mutationFn: predictPricing });
}
