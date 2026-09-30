export interface WhatsappStatus {
  any_configured: boolean;
  active_provider: string;
}

export interface SendStockReportRequest {
  send_email: boolean;
  send_whatsapp: boolean;
}

export interface SendStockReportResult {
  email?: { success: boolean };
  whatsapp?: { success: boolean };
}
