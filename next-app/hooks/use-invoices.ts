"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createInvoice,
  getInvoiceAwarded,
  getInvoiceMeta,
  getInvoices,
  getNextInvoiceNumber,
  updateInvoicePayment,
} from "@/lib/api/invoices";
import type { PaymentStatus } from "@/types/invoices";

export function useInvoiceMeta() {
  // States/codes/rates barely change — cache them for the session.
  return useQuery({ queryKey: ["invoice-meta"], queryFn: getInvoiceMeta, staleTime: 5 * 60_000 });
}

export function useNextInvoiceNumber() {
  return useQuery({ queryKey: ["invoice-next-number"], queryFn: getNextInvoiceNumber });
}

export function useInvoiceAwarded() {
  return useQuery({ queryKey: ["invoice-awarded"], queryFn: getInvoiceAwarded });
}

export function useInvoices() {
  return useQuery({ queryKey: ["invoices"], queryFn: getInvoices });
}

function useInvoiceInvalidation() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["invoices"] });
    qc.invalidateQueries({ queryKey: ["invoice-next-number"] });
    qc.invalidateQueries({ queryKey: ["stock-summary"] });
    qc.invalidateQueries({ queryKey: ["stock-product-detail"] });
    // An invoice changes how much is invoiced against its Awarded entry,
    // and the chain panel shows that — both must refetch.
    qc.invalidateQueries({ queryKey: ["invoice-awarded"] });
    qc.invalidateQueries({ queryKey: ["tender-chain"] });
  };
}

export function useCreateInvoiceMutation() {
  const invalidate = useInvoiceInvalidation();
  return useMutation({ mutationFn: createInvoice, onSuccess: invalidate });
}

export function useUpdateInvoicePaymentMutation() {
  const invalidate = useInvoiceInvalidation();
  return useMutation({
    mutationFn: ({
      invoiceNo,
      ...payload
    }: {
      invoiceNo: string;
      payment_status: PaymentStatus;
      paid_amount?: number;
      paid_date?: string;
    }) => updateInvoicePayment(invoiceNo, payload),
    onSuccess: invalidate,
  });
}
