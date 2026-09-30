"use client";
import { useQuery } from "@tanstack/react-query";
import { getCashflow, getGst, getOutstanding, getPl, getSalary, getWorkingCapital } from "@/lib/api/accounts";

// 5-minute staleTime matches these values' own 600s (10min) server-side
// cache TTL closely enough to avoid refetch storms without serving very
// stale financial figures.
const STALE_TIME = 5 * 60_000;

export function usePl() {
  return useQuery({ queryKey: ["accounts-pl"], queryFn: getPl, staleTime: STALE_TIME });
}

export function useCashflow() {
  return useQuery({ queryKey: ["accounts-cashflow"], queryFn: getCashflow, staleTime: STALE_TIME });
}

export function useGst() {
  return useQuery({ queryKey: ["accounts-gst"], queryFn: getGst, staleTime: STALE_TIME });
}

export function useOutstanding() {
  return useQuery({ queryKey: ["accounts-outstanding"], queryFn: getOutstanding, staleTime: STALE_TIME });
}

export function useSalary() {
  return useQuery({ queryKey: ["accounts-salary"], queryFn: getSalary, staleTime: STALE_TIME });
}

export function useWorkingCapital() {
  return useQuery({ queryKey: ["accounts-working-capital"], queryFn: getWorkingCapital, staleTime: STALE_TIME });
}
