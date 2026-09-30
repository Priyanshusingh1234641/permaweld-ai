import { apiGet } from "./client";
import type { BusinessPatternIntelligence, CustomerPatternIntelligence } from "@/types/pattern-intelligence";

// Reuses the Phase 32 pattern-intelligence Express route (md-only, see
// server/src/routes/patternIntelligence.routes.ts) — thin fetch layer only,
// no pattern-computation logic duplicated here.
export function getBusinessPatternIntelligence() {
  return apiGet<BusinessPatternIntelligence>("/api/pattern-intelligence");
}

export function getCustomerPatternIntelligence(canonicalCustomerId: string) {
  return apiGet<CustomerPatternIntelligence>(`/api/pattern-intelligence/customer/${encodeURIComponent(canonicalCustomerId)}`);
}
