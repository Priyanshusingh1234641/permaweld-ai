"use client";
import { useQuery } from "@tanstack/react-query";
import { getCustomer360, getCustomerIdentityLookup } from "@/lib/api/customer-360";

export function useCustomerIdentityLookup(name: string | undefined) {
  return useQuery({
    queryKey: ["customer-identity-lookup", name],
    queryFn: () => getCustomerIdentityLookup(name as string),
    enabled: Boolean(name),
  });
}

// Only fetched once identity lookup resolves to a real canonical id
// (status EXACT) — a MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED name has no
// canonical_customer_id yet, so there is nothing safe to fetch.
export function useCustomer360(canonicalCustomerId: string | null | undefined) {
  return useQuery({
    queryKey: ["customer-360", canonicalCustomerId],
    queryFn: () => getCustomer360(canonicalCustomerId as string),
    enabled: Boolean(canonicalCustomerId),
  });
}
