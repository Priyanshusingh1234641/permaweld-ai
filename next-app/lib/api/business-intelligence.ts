import { apiGet } from "./client";
import type { BusinessIntelligenceSummary } from "@/types/business-intelligence";

// Phase 37 — Unified Business Intelligence. md-only (server/src/routes/
// businessIntelligence.routes.ts). Optional canonical_customer_id adds a
// single VERIFIED customer's own intelligence to the same response.
export function getBusinessIntelligence(canonicalCustomerId?: string) {
  const suffix = canonicalCustomerId ? `?canonical_customer_id=${encodeURIComponent(canonicalCustomerId)}` : "";
  return apiGet<BusinessIntelligenceSummary>(`/api/business-intelligence${suffix}`);
}
