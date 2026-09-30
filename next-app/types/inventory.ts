// Mirrors utils/stock_loader.py's get_stock_summary()/get_dispatch_df()
// return shapes exactly, field-for-field.

export interface StockSubCategory {
  count: number;
  balance: number;
}

export interface StockCategorySummary {
  count: number;
  total_bal: number;
  out_of_stock: number;
  sub_categories: Record<string, StockSubCategory>;
}

export interface StockSummary {
  total_products: number;
  // ALWAYS 0 — get_stock_summary() hardcodes this field and never
  // computes a real currency value (confirmed by reading
  // utils/stock_loader.py:480 this batch). Deliberately not rendered
  // anywhere in this app, matching web/src/pages/StockIntelligence.tsx,
  // which also never displays it — never present a ₹0 as if it meant
  // "stock is worthless."
  total_value: number;
  low_stock: number;
  out_of_stock: number;
  categories: Record<string, StockCategorySummary>;
}

// One real dispatch/delivery event, parsed from the stock workbook's own
// "Billing & Dispatch" sheet (utils/stock_loader.py::_parse_dispatch_sheet()) —
// genuine per-event movement data, not a heuristic or a snapshot column.
// A blank delivery_date/remarks means the shipment has not been marked
// delivered yet, not missing data.
export interface DispatchLogRow {
  sl_no: number;
  inv_date: string | null;
  inv_no: string;
  customer: string;
  delivery_place: string;
  product: string;
  qty: number;
  qty_display: string;
  courier: string;
  dkt_no: string;
  dkt_date: string;
  delivery_date: string | null;
  remarks: string | null;
  sheet_name: string;
}
