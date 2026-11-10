import { apiGet, apiPostForm } from "./client";
import type {
  StockManagerDispatchResponse,
  StockManagerLatestReportResponse,
  StockManagerReportUploadResult,
} from "@/types/stock-manager-reports";

// MASTER TASK v3, Stock Manager Excel ingestion STEP 2. Upload is
// desk4/md-only on the backend (server/src/routes/stockManagerReports.
// routes.ts); reads are open to every authenticated desk.
export function uploadStockManagerReport(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiPostForm<StockManagerReportUploadResult>("/api/stock-manager-reports/upload", form);
}

export function getLatestStockManagerReport() {
  return apiGet<StockManagerLatestReportResponse>("/api/stock-manager-reports/latest");
}

export function getStockManagerDispatch(needsReview?: boolean) {
  const query = needsReview !== undefined ? `?needs_review=${needsReview}` : "";
  return apiGet<StockManagerDispatchResponse>(`/api/stock-manager-reports/dispatch${query}`);
}
