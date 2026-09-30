import { apiGet } from "./client";
import type { CashflowData, GstData, OutstandingData, PlData, SalaryData, WorkingCapitalData } from "@/types/accounts";

// Reuses the identical Express routes web/src/pages/Accounts.tsx calls
// (server/src/routes/accounts.routes.ts) — md/desk3 on the backend.
// Every one of these proxies straight through to the same
// smart_accounts.py functions the legacy app already used; no calculation
// is reimplemented here.
export function getPl() {
  return apiGet<PlData>("/api/accounts/pl");
}

export function getCashflow() {
  return apiGet<CashflowData>("/api/accounts/cashflow");
}

export function getGst() {
  return apiGet<GstData>("/api/accounts/gst");
}

// The authoritative outstanding source, system-wide — see
// DATA_AUTHORITY_FINAL_AUDIT.md. Never call any other endpoint (e.g. a
// forecasting/SQLite-backed one) to answer "what is outstanding."
export function getOutstanding() {
  return apiGet<OutstandingData>("/api/accounts/outstanding");
}

export function getSalary() {
  return apiGet<SalaryData>("/api/accounts/salary");
}

// Deferred at Batch 3 (not in your 5-item scope), tracked in
// NEXTAPP_MIGRATION_BACKLOG.md, built here per your explicit instruction
// to keep it a Financial Operations completion item.
export function getWorkingCapital() {
  return apiGet<WorkingCapitalData>("/api/accounts/working-capital");
}
