"use client";
import { useQuery } from "@tanstack/react-query";
import { getProductSalesIntelligence } from "@/lib/api/sales-intelligence";

// Smart Features Phase 4 / Phase 12 Part 5.
export function useProductSalesIntelligence() {
  return useQuery({ queryKey: ["product-sales-intelligence"], queryFn: getProductSalesIntelligence, staleTime: 5 * 60_000 });
}
