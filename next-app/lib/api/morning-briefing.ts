import { apiGet } from "./client";
import type { MorningBriefing } from "@/types/morning-briefing";

// MASTER TASK v3, Part 6 — MD Morning Briefing. md-only (server/src/routes/
// morningBriefing.routes.ts). Idempotent per IST calendar date — safe to
// call on every dashboard mount.
export function getTodaysMorningBriefing() {
  return apiGet<MorningBriefing>("/api/morning-briefing/today");
}
