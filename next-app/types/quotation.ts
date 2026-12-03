// Mirrors web/src/pages/Quotation.tsx's local interfaces and HSN map exactly.
export interface QuotationItem {
  sn_no: string;
  product: string;
  description: string;
  qty: number;
  uom: string;
  hsn: string;
  rate: number;
}

export const EMPTY_QUOTATION_ITEM: QuotationItem = { sn_no: "", product: "", description: "", qty: 1, uom: "NOS", hsn: "", rate: 0 };

export const UOM_OPTIONS = ["KG", "LITRE", "NOS", "SET", "PACK", "MTR"];

// Service quotations (2026-12-03, multiple-service-lines feature): the
// same QuotationItem shape as Product, just a different unit vocabulary
// and a fixed default SAC-ish code (9987) instead of a product HSN — this
// is the exact code the old single-line Service flow already hardcoded,
// unchanged here, just no longer buried in a throwaway literal.
export const SERVICE_UOM_OPTIONS = ["Per Valve", "Per Point", "Per Day", "Lump Sum"];
export const EMPTY_SERVICE_ITEM: QuotationItem = { sn_no: "", product: "", description: "", qty: 1, uom: "Lump Sum", hsn: "9987", rate: 0 };

// Auto-fills HSN/SAC when a known product name is picked — mirrors
// login_dashboard.py's show_quotation() HSN_CODES_MAP verbatim.
const HSN_CODES_MAP: Record<string, string> = {
  "OMEGA 51": "34031900",
  "OMEGA 77": "34031900",
  "OMEGA 85": "3403",
  "OMEGA 65": "3403",
  "OMEGA 73": "3403",
  "OMEGA 71": "3403",
  MAGNA: "3403",
  TLV: "84818090",
  CTRL: "3403",
  VELPLEX: "34031900",
};

export function autoHsn(product: string): string {
  const upper = (product || "").toUpperCase();
  if (HSN_CODES_MAP[upper]) return HSN_CODES_MAP[upper];
  for (const [k, v] of Object.entries(HSN_CODES_MAP)) {
    if (upper.startsWith(k)) return v;
  }
  return "34031900";
}

export interface QuotationClient {
  name: string;
  address: string;
  city: string;
  state: string;
  pincode: string;
  gstin: string;
  state_code: string;
}

export const EMPTY_QUOTATION_CLIENT: QuotationClient = {
  name: "",
  address: "",
  city: "",
  state: "Karnataka",
  pincode: "",
  gstin: "",
  state_code: "",
};

export interface EditQuote {
  quote_no: string;
  // The stored quotation date (YYYY-MM-DD) — editable on the Edit screen,
  // so it has to come back out of Past Quotations with the entry.
  date?: string;
  category?: string;
  client_name?: string;
  client?: string;
  client_addr?: string;
  client_city?: string;
  client_state?: string;
  client_pin?: string;
  client_gstin?: string;
  client_state_code?: string;
  items?: QuotationItem[];
  terms?: string[];
  scope?: string;
}

export type QuotationStatus = "draft" | "final";

export interface QuotationHistoryEntry {
  quote_no: string;
  client: string;
  grand_total: number;
  date: string;
  saved_by?: string;
  status?: QuotationStatus;
  last_edited_by?: string;
  updated_at?: string;
  created_at?: string;
  [key: string]: unknown;
}

// Smart Features Phase 5.
export interface QuotationIntelligenceSummary {
  total_quotations: number;
  recent_quotations: { quote_no: string; client: string; date: string; grand_total: number }[];
  draft_quotations: { count: number };
  possible_duplicates: {
    count: number;
    groups: { client: string; date: string; quote_nos: string[]; count: number }[];
  };
  data_source: string;
}
