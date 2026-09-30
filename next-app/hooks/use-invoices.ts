"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createInvoice, getInvoiceAwarded, getInvoices, getNextInvoiceNumber } from "@/lib/api/invoices";

export function useNextInvoiceNumber() {
  return useQuery({ queryKey: ["invoice-next-number"], queryFn: getNextInvoiceNumber });
}

export function useInvoiceAwarded() {
  return useQuery({ queryKey: ["invoice-awarded"], queryFn: getInvoiceAwarded });
}

export function useInvoices() {
  return useQuery({ queryKey: ["invoices"], queryFn: getInvoices });
}

export function useCreateInvoiceMutation() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: createInvoice,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["invoices"] });
      qc.invalidateQueries({ queryKey: ["invoice-next-number"] });
      qc.invalidateQueries({ queryKey: ["stock-summary"] });
      qc.invalidateQueries({ queryKey: ["stock-product-detail"] });
    },
  });
}
