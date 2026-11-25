// Phase 77 — mirrors agent_core/tally_history/purchase_history.py::
// get_purchase_history_for_party()'s exact real return shape. Only the
// fields the Tally Purchase-voucher source actually has (voucher_no,
// date, amount) — no product/item/quantity/description, because none
// exists in that source (see that module's own docstring).
export interface PurchaseVoucher {
  voucher_no: string | null;
  date: string | null;
  amount: number | null;
}

export type PurchaseHistoryStatus = "OBSERVED" | "NOT_AVAILABLE" | "MATCH_REVIEW_REQUIRED" | "CONFLICT" | "UNMATCHED" | "MISSING_INPUT";

export interface PurchaseHistoryData {
  status: PurchaseHistoryStatus;
  reason?: string;
  canonical_customer_id?: string;
  display_name?: string;
  total_purchase_amount?: number;
  voucher_count?: number;
  vouchers?: PurchaseVoucher[];
  last_tally_sync_at?: string | null;
}
