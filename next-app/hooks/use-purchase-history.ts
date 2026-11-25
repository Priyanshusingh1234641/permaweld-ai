"use client";
import { useQuery } from "@tanstack/react-query";
import { getPurchaseHistory } from "@/lib/api/purchase-history";

// Phase 77 — mirrors use-client-profile.ts's own useClientProfile()
// shape exactly: disabled until a party name is actually chosen, so
// arriving at the page with no ?party= query param shows the picker,
// never a premature "not available" flash.
export function usePurchaseHistory(party: string | undefined) {
  return useQuery({
    queryKey: ["purchase-history", party],
    queryFn: () => getPurchaseHistory(party as string),
    enabled: Boolean(party),
  });
}
