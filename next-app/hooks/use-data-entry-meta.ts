"use client";
import { useQuery } from "@tanstack/react-query";
import { getDataEntryMeta } from "@/lib/api/data-entry";
import { EMPTY_DATA_ENTRY_META } from "@/types/data-entry";

// Port of web/src/lib/useDataEntryMeta.ts — fetched once and shared by
// every Data Entry / Quotation / Invoices form's dropdowns (clients,
// salesperson, employee, category, state, status/mode options).
export function useDataEntryMeta() {
  const { data, isLoading, isError, refetch } = useQuery({
    queryKey: ["data-entry-meta"],
    queryFn: getDataEntryMeta,
    staleTime: 5 * 60_000,
  });
  return { meta: data ?? EMPTY_DATA_ENTRY_META, loading: isLoading, isError, refetch };
}
