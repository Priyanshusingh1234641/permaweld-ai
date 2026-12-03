// Mirrors web/src/pages/Tender.tsx's local interfaces exactly.
export interface TenderOverview {
  total_tenders: number;
  total_value: number;
  po_received: number;
  top_client: string;
  win_rate: number;
  po_status_breakdown: { status: string; count: number }[];
  top_clients: { client: string; value: number }[];
  top_products: { product: string; value: number }[];
}

// The "New Tender / Saved Tenders / Awarded" tabs are a quotation-style
// tracker backed by modules_data.py's tenders.json/awarded.json, separate
// from the Excel-based tender_data.xlsx that the Overview/Data tabs read.
export interface TenderRecord {
  offer_no: string;
  date: string;
  category: string;
  client_name: string;
  address: string;
  // Mani's 21 May email asked for these; the API already stores them,
  // this adds them to the screen.
  city: string;
  pincode: string;
  state: string;
  state_code: string;
  client_gstin: string;
  contact_person: string;
  phone: string;
  email: string;
  tender_value: number;
  status: string;
  status_date: string;
  validity: string;
  remarks: string;
  other_details: string;
  product_type?: string;
  quantity?: string;
  unit?: string;
  service_type?: string;
  audit_type?: string;
  no_audits?: string;
}

export function emptyTender(offerNo: string): TenderRecord {
  return {
    offer_no: offerNo,
    date: new Date().toISOString().slice(0, 10),
    category: "Product",
    client_name: "",
    address: "",
    city: "",
    pincode: "",
    state: "Karnataka",
    state_code: "29",
    client_gstin: "",
    contact_person: "",
    phone: "",
    email: "",
    tender_value: 0,
    status: "Draft",
    status_date: "",
    validity: "30",
    remarks: "",
    other_details: "",
    product_type: "",
    quantity: "",
    unit: "KG",
    service_type: "",
    audit_type: "",
    no_audits: "",
  };
}

export interface AwardedRecord {
  offer_no: string;
  category: string;
  client_name: string;
  address: string;
  // Was never stored, so the Awarded form could never auto-fill it from
  // the linked quotation (Mani's 21 May email asks it to).
  state: string;
  state_code: string;
  awarded_value: number;
  po_no: string;
  po_date: string;
  // --- Product. The Awarded form had NO product fields at all before. ---
  product_type: string;
  quantity: string;
  unit: string;
  delivery_date: string;
  // --- Service ---
  service_type: string;
  type_of_audit: string;
  no_of_audits: string;
  // "Validity (from date - to date)". po_validity was a single "months"
  // box; it stays for the records already stored against it.
  validity_from: string;
  validity_to: string;
  po_validity: string;
  frequency: string;
  scope: string;
  location: string;
  remarks: string;
  other_details: string;
}

// Mani's email: "Type of Audit (dropdown, editable list, e.g. Energy
// Audit, Safety Audit, AMC, Other)". Editable = the field accepts a typed
// value too, so this is a datalist rather than a closed <select>.
export const AUDIT_TYPE_OPTIONS = [
  "Energy Audit",
  "Safety Audit",
  "Thermography Audit",
  "AMC",
  "Other",
];

export const AWARDED_UNIT_OPTIONS = ["KG", "LITRE", "NOS", "SET", "PACK", "MTR"];

// Mani's email: Draft -> Final -> Awarded / Lost / Cancelled. The backend
// maps the older stored values (Pending -> Draft, Won -> Awarded) on read,
// so no existing record had to be rewritten.
export const TENDER_STATUS_OPTIONS = ["Draft", "Final", "Awarded", "Lost", "Cancelled"];

export const EMPTY_AWARDED: AwardedRecord = {
  offer_no: "",
  category: "Product",
  client_name: "",
  address: "",
  state: "Karnataka",
  state_code: "29",
  awarded_value: 0,
  po_no: "",
  po_date: new Date().toISOString().slice(0, 10),
  product_type: "",
  quantity: "",
  unit: "KG",
  delivery_date: "",
  service_type: "",
  type_of_audit: "",
  no_of_audits: "",
  validity_from: "",
  validity_to: "",
  po_validity: "12",
  frequency: "Monthly",
  scope: "",
  location: "",
  remarks: "",
  other_details: "",
};
