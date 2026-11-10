// MASTER TASK v4, Phase 3 — Challan Vision OCR. Mirrors
// document_reader.py's CHALLAN_PROMPT shape +
// agent_core/document_intake/challan_draft_store.py +
// fastapi_service/services/challan_intake_service.py exactly.

export type Confidence = "high" | "medium" | "low";

export interface ChallanField<T = string | null> {
  value: T;
  confidence: Confidence;
}

export interface ChallanItem {
  description: string;
  qty: number | null;
  unit: string | null;
  confidence: Confidence;
}

export interface ChallanExtraction {
  challan_no: ChallanField;
  challan_date: ChallanField;
  customer_name: ChallanField;
  vehicle_no: ChallanField;
  transporter: ChallanField;
  lr_no: ChallanField;
  items: ChallanItem[];
}

export interface DispatchMatchRecord {
  inv_date: string;
  inv_no: string;
  customer: string;
  [key: string]: unknown;
}

export interface TallyMatchRecord {
  party?: string;
  date?: string;
  amount?: number;
  voucher_no?: string;
}

export interface ChallanMatchReport {
  dispatch_match: { found: boolean; record: DispatchMatchRecord | null; mismatches: string[] };
  tally_match: { found: boolean; record: TallyMatchRecord | null; mismatches: string[] };
}

export type ChallanDraftStatus = "draft" | "approved" | "rejected";

export interface ChallanStockDispatchEntry {
  date: string;
  category?: string;
  product: string;
  client_name: string;
  place?: string;
  qty_dispatched: number;
  invoice_no?: string;
  courier?: string;
  docket_no?: string;
  remarks?: string;
}

export interface ChallanDraft {
  draft_id: string;
  status: ChallanDraftStatus;
  created_at: string;
  created_by: string;
  source_filename: string;
  extraction: ChallanExtraction;
  match_report: ChallanMatchReport;
  decided_at: string | null;
  decided_by: string | null;
  saved_entries: ChallanStockDispatchEntry[] | null;
}
