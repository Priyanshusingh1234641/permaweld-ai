"use client";
import { useMutation, useQuery } from "@tanstack/react-query";
import { getWhatsappStatus, sendStockReport } from "@/lib/api/reports";

export function useWhatsappStatus() {
  return useQuery({ queryKey: ["whatsapp-status"], queryFn: getWhatsappStatus });
}

export function useSendStockReportMutation() {
  return useMutation({ mutationFn: sendStockReport });
}
