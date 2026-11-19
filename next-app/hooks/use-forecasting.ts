"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { getAiForecastSummary, getBusinessRisks, getRevenueForecast, getStockDemand } from "@/lib/api/forecasting";

export function useRevenueForecast() {
  return useQuery({ queryKey: ["forecasting-revenue"], queryFn: getRevenueForecast, staleTime: 5 * 60_000 });
}

export function useStockDemand() {
  return useQuery({ queryKey: ["forecasting-demand"], queryFn: getStockDemand, staleTime: 5 * 60_000 });
}

export function useBusinessRisks() {
  return useQuery({ queryKey: ["forecasting-risks"], queryFn: getBusinessRisks, staleTime: 5 * 60_000 });
}

// RBAC audit fix (2026-11-19, Fix 5) — stays a manual, on-demand
// mutation (never auto-fired on page load) — `regenerate` decides
// whether this call is a normal "get me the current one" (served from
// the backend's 6h cache when available) or an explicit "throw away the
// cache and run the real ~30-35s generation again."
export function useAiForecastSummaryMutation() {
  return useMutation({ mutationFn: (regenerate: boolean = false) => getAiForecastSummary(regenerate) });
}
