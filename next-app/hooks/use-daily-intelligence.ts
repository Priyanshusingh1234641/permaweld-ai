"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getDailyBriefing, getDailySummary, getDollarIntelligence } from "@/lib/api/daily-intelligence";

export function useDailyBriefing() {
  return useQuery({ queryKey: ["daily-briefing"], queryFn: () => getDailyBriefing(false), staleTime: 30 * 60_000 });
}

// A separate mutation-shaped refetch would over-complicate this — the
// legacy page's "Refresh" button just re-requests with force_refresh=true
// and replaces the cached result, so a manual refetch with that flag does
// the same thing without a second hook shape.
export function useForceRefreshDailyBriefing() {
  const qc = useQueryClient();
  return async () => {
    const data = await getDailyBriefing(true);
    qc.setQueryData(["daily-briefing"], data);
    return data;
  };
}

export function useDollarIntelligence() {
  return useQuery({ queryKey: ["dollar-intelligence"], queryFn: getDollarIntelligence, staleTime: 30 * 60_000 });
}

// Smart Features Phase 1. Composes 4 agents server-side — real work, so a
// generous staleTime avoids re-running it on every dashboard mount; the
// existing Automation Status card on the same dashboard already polls
// separately at its own interval and is not duplicated here.
export function useDailySummary() {
  return useQuery({ queryKey: ["daily-summary"], queryFn: getDailySummary, staleTime: 5 * 60_000 });
}
