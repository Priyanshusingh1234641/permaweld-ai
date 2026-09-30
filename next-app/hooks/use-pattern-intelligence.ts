"use client";
import { useQuery } from "@tanstack/react-query";
import { getBusinessPatternIntelligence, getCustomerPatternIntelligence } from "@/lib/api/pattern-intelligence";

export function useBusinessPatternIntelligence() {
  return useQuery({
    queryKey: ["pattern-intelligence-business"],
    queryFn: getBusinessPatternIntelligence,
  });
}

export function useCustomerPatternIntelligence(canonicalCustomerId: string | null) {
  return useQuery({
    queryKey: ["pattern-intelligence-customer", canonicalCustomerId],
    queryFn: () => getCustomerPatternIntelligence(canonicalCustomerId as string),
    enabled: Boolean(canonicalCustomerId),
  });
}
