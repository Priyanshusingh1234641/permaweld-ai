// Confirmed Dispatch Stock Ledger — Stock Quantity Update directive.
// Mirrors fastapi_service/services/dispatch_ledger.py's real shapes
// exactly (ledger entries, opening snapshot, quarantine) — nothing here
// is fabricated at the frontend layer.

export type DispatchLedgerStatus =
  | "pending_confirmation"
  | "confirmed"
  | "insufficient_stock_review"
  | "unmapped_product_review"
  | "ambiguous_product_review"
  | "reconciliation_required";

export interface DispatchLedgerEntry {
  ledger_id: string;
  idempotency_key: string;
  product_key: string | null;
  product_candidate_keys: string[];
  product_name_raw: string;
  quantity: number;
  date: string;
  source_type: string;
  source_reference: string;
  client_name: string;
  created_by: string;
  created_at: string;
  status: DispatchLedgerStatus;
  confirmed_by: string | null;
  confirmed_at: string | null;
}

export interface OpeningSnapshotProduct {
  opening_quantity: number;
  category: string;
  sub_category: string;
  product_name: string;
  pack: string;
  grade: string;
  size: string;
}

export interface OpeningSnapshot {
  captured_at: string;
  captured_by: string;
  cutoff_date: string;
  product_count: number;
  products: Record<string, OpeningSnapshotProduct>;
}

export interface OpeningSnapshotResponse {
  initialized: boolean;
  snapshot: OpeningSnapshot | null;
}

export interface CalculatedStockAvailable {
  status: "available";
  opening_quantity: number;
  cutoff_date: string;
  confirmed_dispatched_qty: number;
  calculated_balance: number;
}

export interface CalculatedStockUnavailable {
  status: "reconciliation_required" | DispatchLedgerStatus;
  reason: string;
}

export type CalculatedStock = CalculatedStockAvailable | CalculatedStockUnavailable;

export interface QuarantineEntry {
  fingerprint: string;
  original_record: Record<string, unknown>;
  reason: string;
  status: "quarantined" | string;
  quarantined_by: string;
  quarantined_at: string;
  verified_by: string | null;
  verified_at: string | null;
}

export interface RawDispatchLogEntry {
  date: string;
  product_name: string;
  quantity: number;
  reference: string;
  type: string;
  quarantined: boolean;
  quarantine_reason: string | null;
}

export interface ConfirmDispatchResult {
  ok: true;
  already_confirmed: boolean;
  entry: DispatchLedgerEntry;
}
