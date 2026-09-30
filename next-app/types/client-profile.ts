// Mirrors fastapi_service's GET /client/{name} response — confirmed live
// this session to return more fields than
// web/src/pages/ClientProfile.tsx's own ClientData interface ever
// rendered (sales_history/billing_history/tenders arrays). This app
// shows all of it rather than only the 4 aggregate cards the legacy page
// displayed — real data the API already returns, not new computation.
export interface ClientProfileData {
  client: string;
  sales_revenue: number;
  sales_transactions: number;
  sales_history: Record<string, unknown>[];
  billed: number;
  collected: number;
  billing_history: Record<string, unknown>[];
  tender_count: number;
  tender_value: number;
  tenders: Record<string, unknown>[];
  // Sourced from utils.outstanding_loader.load_outstanding()'s sheet1
  // (client-wise), Phase 9-fixed — consistent with, but a per-client
  // slice of, the authoritative Accounts > Outstanding total.
  outstanding: number;
}
