import { apiGet, apiPost } from "./client";
import type { FollowupsDue, VisitLogFormState } from "@/types/visit-tracker";

// Reuses the identical Express routes web/src/pages/VisitTracker.tsx
// calls (server/src/routes/visitTracker.routes.ts) — md/desk1 on the
// backend.
export function getVisits() {
  return apiGet<{ rows: Record<string, unknown>[] }>("/api/visit-tracker");
}

export function getFollowupsDue(days = 7) {
  return apiGet<FollowupsDue>(`/api/visit-tracker/followups-due?days=${days}`);
}

export function logVisit(data: VisitLogFormState) {
  return apiPost<{ status: string }>("/api/visit-tracker", data);
}
