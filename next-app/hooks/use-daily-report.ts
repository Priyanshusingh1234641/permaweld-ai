"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getDailyReportConfig,
  getDailyReportPdf,
  getDailyReportStatus,
  getDeliveryHistory,
  getOpeningBalances,
  previewDailyReport,
  sendDailyReport,
  setOpeningBalances,
  updateDailyReportConfig,
  type SendReportInput,
  type SetOpeningBalancesInput,
} from "@/lib/api/daily-report";
import type { DailyReportConfig } from "@/types/daily-report";

// Phase 57 — Daily Business Intelligence & Automated PDF Reporting.

export function useDailyReportStatus() {
  return useQuery({ queryKey: ["daily-report-status"], queryFn: getDailyReportStatus, staleTime: 30_000 });
}

export function useOpeningBalances() {
  return useQuery({ queryKey: ["daily-report-opening-balances"], queryFn: getOpeningBalances, staleTime: 30_000 });
}

export function useSetOpeningBalances() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: SetOpeningBalancesInput) => setOpeningBalances(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["daily-report-opening-balances"] });
      queryClient.invalidateQueries({ queryKey: ["daily-report-status"] });
    },
  });
}

export function useDailyReportConfig() {
  return useQuery({ queryKey: ["daily-report-config"], queryFn: getDailyReportConfig, staleTime: 30_000 });
}

export function useUpdateDailyReportConfig() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<DailyReportConfig>) => updateDailyReportConfig(changes),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["daily-report-config"] });
      queryClient.invalidateQueries({ queryKey: ["daily-report-status"] });
    },
  });
}

export function useDailyReportPreview(date?: string) {
  return useQuery({ queryKey: ["daily-report-preview", date ?? "today"], queryFn: () => previewDailyReport(date), staleTime: 30_000 });
}

export function useDailyReportPdf() {
  return useMutation({ mutationFn: (date?: string) => getDailyReportPdf(date) });
}

export function useSendDailyReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: SendReportInput = {}) => sendDailyReport(input),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["daily-report-status"] });
      queryClient.invalidateQueries({ queryKey: ["daily-report-delivery-history"] });
    },
  });
}

export function useDeliveryHistory(limit = 50) {
  return useQuery({ queryKey: ["daily-report-delivery-history", limit], queryFn: () => getDeliveryHistory(limit), staleTime: 15_000 });
}
