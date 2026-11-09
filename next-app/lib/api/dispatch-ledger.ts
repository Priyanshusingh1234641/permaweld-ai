import { apiGet, apiPost } from "./client";
import type {
  ConfirmDispatchResult,
  DispatchLedgerEntry,
  DispatchLedgerStatus,
  OpeningSnapshotResponse,
  QuarantineEntry,
  RawDispatchLogEntry,
} from "@/types/dispatch-ledger";

// Confirmed Dispatch Stock Ledger — Stock Quantity Update directive.
// Every write here requires STOCK_ROLES (md/desk4), enforced again,
// independently, on the backend (server/src/routes/stock.routes.ts) —
// this module is a thin, honest pass-through, never a second permission
// boundary of its own.

export function getOpeningSnapshot() {
  return apiGet<OpeningSnapshotResponse>("/api/stock/dispatch-ledger/opening-snapshot");
}

export function initializeOpeningSnapshot() {
  return apiPost<{ created: boolean; snapshot: OpeningSnapshotResponse["snapshot"] }>(
    "/api/stock/dispatch-ledger/opening-snapshot"
  );
}

export function listDispatchLedger(status?: DispatchLedgerStatus) {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiGet<{ entries: DispatchLedgerEntry[] }>(`/api/stock/dispatch-ledger${qs}`);
}

export function confirmDispatch(ledgerId: string) {
  return apiPost<ConfirmDispatchResult>(`/api/stock/dispatch-ledger/${encodeURIComponent(ledgerId)}/confirm`);
}

export function getQuarantineList() {
  return apiGet<{ entries: QuarantineEntry[] }>("/api/stock/dispatch-quarantine");
}

export function getRawDispatchLog() {
  return apiGet<{ entries: RawDispatchLogEntry[] }>("/api/stock/dispatch-log-raw");
}
