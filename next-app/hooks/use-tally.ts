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

export function useTallyOverview() {
  return useQuery({ queryKey: ["tally-overview"], queryFn: getTallyOverview, staleTime: 5 * 60_000 });
}

export function useTallySales() {
  return useQuery({ queryKey: ["tally-sales"], queryFn: getTallySales, staleTime: 5 * 60_000 });
}

export function useTallyStock() {
  return useQuery({ queryKey: ["tally-stock"], queryFn: getTallyStock, staleTime: 5 * 60_000 });
}

export function useTallyOutstanding() {
  return useQuery({ queryKey: ["tally-outstanding"], queryFn: getTallyOutstanding, staleTime: 5 * 60_000 });
}

export function useTallyPurchases() {
  return useQuery({ queryKey: ["tally-purchases"], queryFn: getTallyPurchases, staleTime: 5 * 60_000 });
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
