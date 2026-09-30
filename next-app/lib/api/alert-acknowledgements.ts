import { apiGet, apiPost } from "./client";
import type { AcknowledgementRecord, AlertCategory } from "@/types/alerts";

// Smart Features Phase 8 Part 3. Role/username come from the authenticated
// JWT on the Express side, not from these calls — Express forwards both,
// FastAPI re-checks per-category authorization server-side (see
// server/src/routes/alertAcknowledgements.routes.ts).
export function acknowledgeAlert(alertId: string, category: AlertCategory, explanation: string) {
  return apiPost<AcknowledgementRecord>("/api/alert-acknowledgements/acknowledge", { alert_id: alertId, category, explanation });
}

export function listAcknowledgements() {
  return apiGet<{ acknowledgements: AcknowledgementRecord[] }>("/api/alert-acknowledgements/list");
}
