import { apiGetBlob, apiGet, apiPost } from "./client";
import type { SendStockReportRequest, SendStockReportResult, WhatsappStatus } from "@/types/reports";

// Reuses the identical Express routes web/src/pages/Reports.tsx calls
// (server/src/routes/reports.routes.ts, server/src/routes/notifications.routes.ts) —
// md-only. PDF generation is real and unchanged; downloadReport() below
// never fabricates a report client-side.
export function downloadReportPdf(path: string) {
  return apiGetBlob(path);
}

export function getWhatsappStatus() {
  return apiGet<WhatsappStatus>("/api/notifications/whatsapp-status");
}

// A REAL send — actually dispatches email/WhatsApp to configured
// recipients. The UI must keep the legacy page's confirm-before-send step;
// this function performs no confirmation itself.
export function sendStockReport(data: SendStockReportRequest) {
  return apiPost<SendStockReportResult>("/api/notifications/send-stock-report", data);
}
