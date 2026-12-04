"use client";
import { useQuery } from "@tanstack/react-query";
import {
  getTallyAnalytics,
  getTallyOutstanding,
  getTallyOverview,
  getTallyPurchases,
  getTallyQuickQuestions,
  getTallySales,
  getTallyStock,
} from "@/lib/api/tally";
import type { PeriodRange } from "@/lib/period/compute-period";

// Added 2026-12-04 (global period selector) — `period` is included in
// the queryKey so each distinct range gets its own cache entry (never
// one period's cached response served for another's request, the same
// bug class server/src/routes/tally.routes.ts's own cachedPeriodGet()
// fixes server-side). Omit `period` to keep the original full-history/
// current-FY behavior and cache key unchanged.
export function useTallyOverview(period?: PeriodRange) {
  return useQuery({
    queryKey: ["tally-overview", period ?? null],
    queryFn: () => getTallyOverview(period),
    staleTime: 5 * 60_000,
  });
}

export function useTallySales(period?: PeriodRange) {
  return useQuery({
    queryKey: ["tally-sales", period ?? null],
    queryFn: () => getTallySales(period),
    staleTime: 5 * 60_000,
  });
}

export function useTallyStock() {
  return useQuery({ queryKey: ["tally-stock"], queryFn: getTallyStock, staleTime: 5 * 60_000 });
}

export function useTallyOutstanding() {
  return useQuery({ queryKey: ["tally-outstanding"], queryFn: getTallyOutstanding, staleTime: 5 * 60_000 });
}

export function useTallyPurchases(period?: PeriodRange) {
  return useQuery({
    queryKey: ["tally-purchases", period ?? null],
    queryFn: () => getTallyPurchases(period),
    staleTime: 5 * 60_000,
  });
}

export function useTallyAnalytics(currentRate: number, newRate: number) {
  return useQuery({
    queryKey: ["tally-analytics", currentRate, newRate],
    queryFn: () => getTallyAnalytics(currentRate, newRate),
    staleTime: 60_000,
  });
}

export function useTallyQuickQuestions() {
  return useQuery({ queryKey: ["tally-quick-questions"], queryFn: getTallyQuickQuestions, staleTime: 5 * 60_000 });
}
