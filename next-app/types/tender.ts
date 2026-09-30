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
  state: string;
  tender_value: number;
  status: string;
  validity: string;
  remarks: string;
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
    state: "Karnataka",
    tender_value: 0,
    status: "Pending",
    validity: "30",
    remarks: "",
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
  awarded_value: number;
  po_no: string;
  po_date: string;
  service_type: string;
  type_of_audit: string;
  no_of_audits: string;
  po_validity: string;
  frequency: string;
  scope: string;
  location: string;
  remarks: string;
}

export const EMPTY_AWARDED: AwardedRecord = {
  offer_no: "",
  category: "Product",
  client_name: "",
  address: "",
  awarded_value: 0,
  po_no: "",
  po_date: new Date().toISOString().slice(0, 10),
  service_type: "",
  type_of_audit: "",
  no_of_audits: "",
  po_validity: "12",
  frequency: "Monthly",
  scope: "",
  location: "",
  remarks: "",
};
