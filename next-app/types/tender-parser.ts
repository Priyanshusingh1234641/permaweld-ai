// MASTER TASK v4, Phase 4 — Tender Parser. Mirrors document_reader.py's
// TENDER_PROMPT shape + agent_core/tender_parser/tender_draft_store.py +
// fastapi_service/services/tender_parser_service.py exactly.

export type Confidence = "high" | "medium" | "low";

export interface TenderField<T = string | null> {
  value: T;
  confidence: Confidence;
}

export interface TenderBoqItem {
  description: string;
  qty: number | null;
  unit: string | null;
  confidence: Confidence;
}

export interface TenderExtraction {
  tender_no: TenderField;
  buyer: TenderField;
  emd_amount: TenderField<number | null>;
  bid_end_date: TenderField;
  pre_bid_date: TenderField;
  opening_date: TenderField;
  eligibility_notes: TenderField;
  boq_items: TenderBoqItem[];
}

export type TenderDraftStatus = "draft" | "approved" | "rejected";

export interface TenderDraft {
  draft_id: string;
  status: TenderDraftStatus;
  created_at: string;
  created_by: string;
  source_filename: string;
  extraction: TenderExtraction;
  decided_at: string | null;
  decided_by: string | null;
  saved_offer_no: string | null;
}

export type TenderDeadlineType = "pre_bid_date" | "bid_end_date" | "opening_date";

export interface UpcomingTenderDeadline {
  draft_id: string;
  tender_no: string | null;
  buyer: string | null;
  deadline_type: TenderDeadlineType;
  deadline_label: string;
  deadline_date: string;
  days_remaining: number;
}
