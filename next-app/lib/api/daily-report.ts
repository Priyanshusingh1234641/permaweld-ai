import { apiGet, apiGetBlob, apiPost } from "./client";
import type {
  DailyReport,
  DailyReportConfig,
  DailyReportStatus,
  OpeningBalanceRecord,
  SendReportResult,
} from "@/types/daily-report";

// Phase 57 — md-only (server/src/routes/dailyReport.routes.ts).

export function getDailyReportStatus() {
  return apiGet<DailyReportStatus>("/api/daily-report/status");
}

export function getOpeningBalances() {
  return apiGet<OpeningBalanceRecord | { exists: false }>("/api/daily-report/opening-balances");
}

export interface SetOpeningBalancesInput {
  effectiveDate: string;
  outstandingTotal: number;
  outstandingByCustomer?: Record<string, number>;
  stockByProduct?: Record<string, number>;
  source: string;
  verified?: boolean;
  notes?: string;
  confirmOverwrite?: boolean;
}

export function setOpeningBalances(input: SetOpeningBalancesInput) {
  return apiPost<OpeningBalanceRecord>("/api/daily-report/opening-balances", {
    effective_date: input.effectiveDate,
    outstanding_total: input.outstandingTotal,
    outstanding_by_customer: input.outstandingByCustomer ?? {},
    stock_by_product: input.stockByProduct ?? {},
    source: input.source,
    verified: input.verified ?? false,
    notes: input.notes ?? "",
    confirm_overwrite: input.confirmOverwrite ?? false,
  });
}

export function getDailyReportConfig() {
  return apiGet<DailyReportConfig>("/api/daily-report/config");
}

export function updateDailyReportConfig(changes: Partial<DailyReportConfig>) {
  return apiPost<DailyReportConfig>("/api/daily-report/config", changes);
}

export function previewDailyReport(date?: string) {
  return apiGet<DailyReport>(`/api/daily-report/preview${date ? `?date=${encodeURIComponent(date)}` : ""}`);
}

export function getDailyReportPdf(date?: string) {
  return apiGetBlob(`/api/daily-report/pdf${date ? `?date=${encodeURIComponent(date)}` : ""}`);
}

export interface SendReportInput {
  date?: string;
  recipients?: string[];
  channels?: Array<"email" | "whatsapp">;
  isTest?: boolean;
}

export function sendDailyReport(input: SendReportInput = {}) {
  return apiPost<SendReportResult>("/api/daily-report/send", {
    date: input.date,
    recipients: input.recipients,
    channels: input.channels,
    is_test: input.isTest ?? false,
  });
}

export function getDeliveryHistory(limit = 50) {
  return apiGet<{ deliveries: import("@/types/daily-report").DeliveryRecord[] }>(`/api/daily-report/delivery-history?limit=${limit}`);
}
