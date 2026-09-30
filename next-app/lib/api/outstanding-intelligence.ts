import { apiGet } from "./client";
import type { OutstandingComparisonResponse, OutstandingIntelligenceCurrent } from "@/types/outstanding-intelligence";

// Smart Features Phase 3 — Outstanding Intelligence. Role comes from the
// authenticated JWT on the Express side. /current is md/desk3 (mirrors
// ACCOUNTS_ROLES); /comparison is md-only (mirrors Phase 2's snapshot
// endpoints exactly) — server/src/routes/outstandingIntelligence.routes.ts.
export function getOutstandingIntelligence() {
  return apiGet<OutstandingIntelligenceCurrent>("/api/outstanding-intelligence/current");
}

export function getOutstandingComparison() {
  return apiGet<OutstandingComparisonResponse>("/api/outstanding-intelligence/comparison");
}
