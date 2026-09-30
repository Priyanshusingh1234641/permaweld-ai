// Mirrors fastapi_service/routers/overview.py::_compute_kpis() verbatim —
// GET /api/overview?year=YYYY-YY. Do not add a field the backend doesn't
// compute (e.g. there is no "gross_margin" or "cash_flow" field today —
// see PHASE8_COMPLETION_REPORT.md §"APIs Not Available").

export interface OverviewData {
  year: string;
  total_revenue: number;
  total_clients: number;
  total_transactions: number;
  total_billed: number;
  total_collected: number;
  pending_invoices: number;
  total_tenders: number;
  po_received: number;
  tender_value: number;
  total_outstanding: number;
  out_of_stock: number;
  low_stock: number;
}

export interface OverviewYears {
  years: string[];
}
