import { apiGet, apiPost } from "./client";
import type {
  BillingEntryFormState,
  DataEntryMeta,
  DuplicateCheckResult,
  EntriesData,
  OutstandingPendingClient,
  OutstandingUpdateFormState,
  SalesEntryFormState,
  StockDispatchFormState,
  StockInFormState,
  TenderEntryFormState,
  TenderSubmissionFormState,
  TenderSubmissionsView,
  VoiceParseSalesResult,
} from "@/types/data-entry";

export function getDataEntryMeta() {
  return apiGet<DataEntryMeta>("/api/data-entry/meta");
}

export function checkDuplicate(kind: "sales" | "billing" | "tender" | "quotation" | "outstanding", params: Record<string, string>) {
  const qs = new URLSearchParams(params).toString();
  return apiGet<DuplicateCheckResult>(`/api/data-entry/check-duplicate/${kind}?${qs}`);
}

// MASTER TASK v3, Part 7 — "voice entry with tap-to-save." Never a write
// — only returns a draft for the caller to pre-fill into form state.
export function voiceParseSales(transcript: string) {
  return apiPost<VoiceParseSalesResult>("/api/data-entry/voice-parse/sales", { transcript });
}

export function getEntries(show: string[]) {
  return apiGet<EntriesData>(`/api/data-entry/entries?show=${show.join(",")}`);
}

export function postSalesEntry(data: SalesEntryFormState) {
  return apiPost<{ grand_total: number }>("/api/data-entry/sales", data);
}

export function postBillingEntry(data: BillingEntryFormState) {
  return apiPost<{ status: string }>("/api/data-entry/billing", data);
}

export function postTenderEntry(data: TenderEntryFormState) {
  return apiPost<{ status: string }>("/api/data-entry/tender", data);
}

export function postStockIn(data: StockInFormState) {
  return apiPost<{ status: string }>("/api/data-entry/stock-in", data);
}

export function postStockDispatch(data: StockDispatchFormState) {
  return apiPost<{ status: string }>("/api/data-entry/stock-dispatch", data);
}

export function getTenderSubmissions() {
  return apiGet<TenderSubmissionsView>("/api/data-entry/tender-submissions");
}

export function postTenderSubmission(data: TenderSubmissionFormState) {
  return apiPost<{ status: string }>("/api/data-entry/tender-submission", data);
}

export function getOutstandingSummary() {
  return apiGet<{ pending: OutstandingPendingClient[] }>("/api/data-entry/outstanding-summary");
}

export function getClientListForOutstanding() {
  return apiGet<{ clients: string[] }>("/api/data-entry/client-list-for-outstanding");
}

export function postOutstandingUpdate(data: OutstandingUpdateFormState) {
  return apiPost<{ status: string }>("/api/data-entry/outstanding-update", data);
}
