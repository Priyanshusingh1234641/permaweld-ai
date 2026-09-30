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

export function useAiForecastSummaryMutation() {
  return useMutation({ mutationFn: getAiForecastSummary });
}
