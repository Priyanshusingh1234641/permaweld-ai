"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { deleteQuotation, downloadQuotation, generateQuotation, getNextQuoteNumber, getQuotationHistory, getQuotationIntelligenceSummary } from "@/lib/api/quotation";

export function useNextQuoteNumber() {
  return useQuery({ queryKey: ["quotation-next-number"], queryFn: getNextQuoteNumber });
}

export function useQuotationHistory() {
  return useQuery({ queryKey: ["quotation-history"], queryFn: getQuotationHistory });
}

// Smart Features Phase 5.
export function useQuotationIntelligenceSummary() {
  return useQuery({ queryKey: ["quotation-intelligence-summary"], queryFn: getQuotationIntelligenceSummary, staleTime: 30_000 });
}

export function useQuotationMutations() {
  const qc = useQueryClient();
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["quotation-history"] });
    qc.invalidateQueries({ queryKey: ["quotation-next-number"] });
  };
  const generate = useMutation({ mutationFn: generateQuotation, onSuccess: invalidate });
  const remove = useMutation({ mutationFn: deleteQuotation, onSuccess: invalidate });
  return { generate, remove, download: downloadQuotation };
}
