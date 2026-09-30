"use client";
import { useQuery } from "@tanstack/react-query";
import { getDispatchConsumptionTrends, getStockComparison, getStockIntelligence } from "@/lib/api/stock-intelligence";

// Smart Features Phase 4. 5-minute staleTime matches the composed-endpoint
// caching convention already used by Phases 1-3.
export function useStockIntelligence() {
  return useQuery({ queryKey: ["stock-intelligence"], queryFn: getStockIntelligence, staleTime: 5 * 60_000 });
}

export function useStockComparison() {
  return useQuery({ queryKey: ["stock-intelligence-comparison"], queryFn: getStockComparison, staleTime: 5 * 60_000 });
}

// Phase 12, Part 4. The Dispatch Log is a fixed historical window, not a
// live feed, so a long staleTime is appropriate — it will not change
// between requests unless the underlying file is re-loaded.
export function useDispatchConsumptionTrends() {
  return useQuery({ queryKey: ["dispatch-consumption-trends"], queryFn: getDispatchConsumptionTrends, staleTime: 5 * 60_000 });
}
