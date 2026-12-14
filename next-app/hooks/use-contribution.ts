"use client";
import { useQuery } from "@tanstack/react-query";
import {
  getContributionContracts,
  getContributionCurrency,
  getContributionPeriods,
  getContributionProducts,
  getContributionShipments,
  getContributionSummary,
} from "@/lib/api/contribution";

// Contribution rebuilds from the Tally store and two spreadsheets on
// every call — a few seconds, not milliseconds — and the underlying data
// only changes on a Tally sync. A 10-minute staleTime keeps tab-switching
// instant without serving a figure from a previous sync for long.
const STALE_TIME = 10 * 60_000;

export function useContributionPeriods() {
  // The period list only changes when a quarter ends.
  return useQuery({ queryKey: ["contribution-periods"], queryFn: getContributionPeriods, staleTime: 60 * 60_000 });
}

export function useContributionSummary(start?: string, end?: string) {
  return useQuery({
    queryKey: ["contribution-summary", start ?? "", end ?? ""],
    queryFn: () => getContributionSummary(start, end),
    staleTime: STALE_TIME,
  });
}

export function useContributionProducts(start?: string, end?: string, enabled = true) {
  return useQuery({
    queryKey: ["contribution-products", start ?? "", end ?? ""],
    queryFn: () => getContributionProducts(start, end),
    staleTime: STALE_TIME,
    enabled,
  });
}

export function useContributionShipments(start?: string, end?: string, enabled = true) {
  return useQuery({
    queryKey: ["contribution-shipments", start ?? "", end ?? ""],
    queryFn: () => getContributionShipments(start, end),
    staleTime: STALE_TIME,
    enabled,
  });
}

export function useContributionCurrency(start?: string, end?: string, whatIfPct?: number, enabled = true) {
  return useQuery({
    queryKey: ["contribution-currency", start ?? "", end ?? "", whatIfPct ?? "none"],
    queryFn: () => getContributionCurrency(start, end, whatIfPct),
    staleTime: STALE_TIME,
    enabled,
  });
}

export function useContributionContracts(start?: string, end?: string, enabled = true) {
  return useQuery({
    queryKey: ["contribution-contracts", start ?? "", end ?? ""],
    queryFn: () => getContributionContracts(start, end),
    staleTime: STALE_TIME,
    enabled,
  });
}
