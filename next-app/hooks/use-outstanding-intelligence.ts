"use client";
import { useQuery } from "@tanstack/react-query";
import { getOutstandingComparison, getOutstandingIntelligence, getPayables } from "@/lib/api/outstanding-intelligence";

// Smart Features Phase 3. 5-minute staleTime matches Phase 1/2's own
// composed-endpoint caching convention.
export function useOutstandingIntelligence() {
  return useQuery({ queryKey: ["outstanding-intelligence"], queryFn: getOutstandingIntelligence, staleTime: 5 * 60_000 });
}

// `enabled` must be passed by the caller (desk3 is authorized for
// useOutstandingIntelligence above but NOT for this md-only comparison
// endpoint — the caller decides based on the current user's role so this
// hook never fires an unauthorized request that would just 403).
export function useOutstandingComparison(enabled: boolean) {
  return useQuery({
    queryKey: ["outstanding-intelligence-comparison"],
    queryFn: getOutstandingComparison,
    staleTime: 5 * 60_000,
    enabled,
  });
}

// Payables (Sundry Creditors) — same role gate as useOutstandingIntelligence
// above (md/desk3), no separate `enabled` needed.
export function usePayables() {
  return useQuery({ queryKey: ["outstanding-payables"], queryFn: getPayables, staleTime: 5 * 60_000 });
}
