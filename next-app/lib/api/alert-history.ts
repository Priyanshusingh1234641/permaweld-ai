import { apiGet } from "./client";
import type { AlertHistoryResponse } from "@/types/alert-lifecycle";

// Smart Features Phase 9. Role comes from the authenticated JWT on the
// Express side — server/src/routes/alertHistory.routes.ts forwards it to
// FastAPI, which re-checks per-category authorization server-side
// (agent_core/alerts/alert_lifecycle_service.py). There is no "observe"
// call here at all — observation is scheduler-only (see
// ALERT_OBSERVATION_SCHEDULER.md); the frontend only ever reads.
export function getAlertHistory() {
  return apiGet<AlertHistoryResponse>("/api/alert-history/list");
}
