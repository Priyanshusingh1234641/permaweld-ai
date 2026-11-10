// MASTER TASK v4, Phase 5 — GeM Chrome Extension. Mirrors
// agent_core/gem_tender_extension/keyword_store.py +
// tender_lead_store.py exactly.

export interface GemKeyword {
  keyword: string;
  owner_confirmed: boolean;
  added_by: string;
  added_at: string;
}

export type GemLeadStatus = "new" | "reviewed";

export interface GemTenderLead {
  lead_id: string;
  offer_no: string;
  client_name: string;
  items_summary: string;
  link: string | null;
  category: string | null;
  validity: string | null;
  captured_by: string;
  captured_at: string;
  status: GemLeadStatus;
}
