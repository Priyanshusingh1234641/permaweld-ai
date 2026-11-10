// Mirrors agent_core/quotation/rfq_agent.py + rfq_draft_store.py return
// shapes exactly — MASTER TASK v4, Phase 1.

export interface RfqLineItem {
  description_raw: string;
  qty: number;
  unit: string | null;
  tally_item_name: string | null;
  item_match_confidence: "high" | "low" | "none";
  rate: number | null;
  price_source: "last_price_to_this_customer" | "last_price_to_any_customer" | "price_list_file" | null;
  price_date: string | null;
  gst_rate_percent: number | null;
  gst_source: "OK" | "DATA_NOT_AVAILABLE" | null;
  stock_available_qty: number | null;
  stock_report_date: string | null;
  needs_review: boolean;
}

export interface RfqDraftContent {
  status: "OK";
  customer_name: string | null;
  customer_canonical_id: string | null;
  customer_match_status: string;
  delivery_place: string | null;
  line_items: RfqLineItem[];
  any_line_needs_review: boolean;
}

export interface RfqDraftRecord {
  draft_id: string;
  status: "draft" | "approved" | "rejected";
  created_at: string;
  created_by: string;
  rfq_text: string;
  draft: RfqDraftContent;
  decided_at: string | null;
  decided_by: string | null;
  quote_no: string | null;
}
