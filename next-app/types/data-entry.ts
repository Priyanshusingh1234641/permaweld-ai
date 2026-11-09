// Mirrors web/src/lib/useDataEntryMeta.ts's DataEntryMeta verbatim —
// backed by GET /api/data-entry/meta, which sources every dropdown option
// list from the same place the legacy app does (login_dashboard.py's
// hard-coded option lists, unchanged).
export interface DataEntryMeta {
  clients: string[];
  salesperson_options: string[];
  employee_options: string[];
  category_options: string[];
  states: string[];
  payment_status_options: string[];
  po_status_options: string[];
  submission_status_options: string[];
  submission_mode_options: string[];
  payment_mode_options: string[];
}

export const EMPTY_DATA_ENTRY_META: DataEntryMeta = {
  clients: [],
  salesperson_options: [],
  employee_options: [],
  category_options: [],
  states: [],
  payment_status_options: [],
  po_status_options: [],
  submission_status_options: [],
  submission_mode_options: [],
  payment_mode_options: [],
};

// Mirrors web/src/pages/DataEntry.tsx's local form-state shapes exactly —
// same fields, same defaults, so the backend's zod schemas
// (server/src/routes/dataEntry.routes.ts) accept them unchanged.
export interface SalesEntryFormState {
  date: string;
  client_name: string;
  entry_type: string;
  product: string;
  voucher_no: string;
  salesperson: string;
  narration: string;
  quantity: number;
  rate: number;
  state: string;
  gst_pct: number;
}

export interface BillingEntryFormState {
  date: string;
  job_from: string;
  job_to: string;
  client_name: string;
  po_no: string;
  centre: string;
  invoice_no: string;
  amount: number;
  service_type: string;
  executed_by: string;
  days: number;
  payment_status: string;
  payment_received_date: string;
}

export interface TenderEntryFormState {
  date: string;
  client_name: string;
  entry_type: string;
  product: string;
  tender_value: number;
  ref_no: string;
  quantity: number;
  po_status: string;
  po_number: string;
  po_date: string;
  employee: string;
  notes: string;
}

export interface StockInFormState {
  date: string;
  category: string;
  product: string;
  pack: string;
  qty_received: number;
  supplier: string;
  invoice_no: string;
  remarks: string;
}

export interface StockDispatchFormState {
  date: string;
  category: string;
  product: string;
  client_name: string;
  place: string;
  qty_dispatched: number;
  invoice_no: string;
  courier: string;
  docket_no: string;
  remarks: string;
}

export interface TenderSubmissionFormState {
  submission_date: string;
  client_name: string;
  tender_ref: string;
  tender_title: string;
  tender_value: number;
  deadline: string;
  submission_status: string;
  submission_mode: string;
  submitted_by: string;
  remarks: string;
}

export interface OutstandingUpdateFormState {
  payment_date: string;
  client_name: string;
  invoice_no: string;
  amount_received: number;
  payment_mode: string;
  transaction_no: string;
  remarks: string;
}

export interface DuplicateCheckResult {
  found: boolean;
  messages: string[];
}

export interface EntriesData {
  sales?: Record<string, unknown>[];
  billing?: Record<string, unknown>[];
  tender?: Record<string, unknown>[];
  stock?: { rows: Record<string, unknown>[]; total_in: number; total_out: number };
}

export interface SubmissionRow {
  "Client Name"?: string;
  "Tender Ref"?: string;
  "Submission Status"?: string;
  "On Time"?: string;
  [key: string]: unknown;
}

export interface TenderSubmissionsView {
  rows: SubmissionRow[];
  stats: { total: number; submitted: number; pending: number; on_time: number };
  upcoming: { client_name: string; tender_ref: string; deadline: string; days_left: number }[];
}

export interface OutstandingPendingClient {
  client: string;
  amount: number;
}

// MASTER TASK v3, Part 7 — "voice entry with tap-to-save." Mirrors
// fastapi_service/routers/data_entry.py's voice_parse_sales() verbatim.
// Never a write — only a draft the human must review and tap Save on.
export interface VoiceSalesEntryDraft {
  client_name?: string;
  product?: string;
  quantity?: number;
  rate?: number;
  voucher_no?: string;
  state?: string;
  narration?: string;
}

export type VoiceParseSalesResult =
  | { status: "OK"; draft: VoiceSalesEntryDraft; transcript: string }
  | { status: "UNAVAILABLE"; reason: string };
