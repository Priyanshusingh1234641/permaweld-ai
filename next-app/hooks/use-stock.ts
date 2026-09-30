"use client";
import { useQuery } from "@tanstack/react-query";
import { getDispatchLog, getStockProductDetail, getStockProducts, getStockSummary } from "@/lib/api/stock";

export function useStockSummary(enabled = true) {
  return useQuery({ queryKey: ["stock-summary"], queryFn: getStockSummary, enabled, staleTime: 60_000 });
}

export function useStockProducts() {
  return useQuery({ queryKey: ["stock-products"], queryFn: getStockProducts, staleTime: 60_000 });
}

export function useDispatchLog() {
  return useQuery({ queryKey: ["stock-dispatch-log"], queryFn: getDispatchLog, staleTime: 60_000 });
}

// Enabled only once a product name is actually picked — mirrors the
// legacy pages' own "fetch detail on selection" effects rather than
// prefetching every product's price/stock up front.
export function useStockProductDetail(name: string | undefined) {
  return useQuery({
    queryKey: ["stock-product-detail", name],
    queryFn: () => getStockProductDetail(name as string),
    enabled: Boolean(name),
    retry: false,
  });
}
