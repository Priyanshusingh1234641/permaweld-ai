import { apiGet } from "./client";
import type { Customer360, CustomerIdentityLookup } from "@/types/customer-360";

// Reuses the Phase 28/29 customer-identity + customer-history Express
// routes (md-only gate, see server/src/routes/customerIdentity.routes.ts /
// customerHistory.routes.ts) — no new backend logic, this is a thin
// fetch layer only.
export function getCustomerIdentityLookup(name: string) {
  return apiGet<CustomerIdentityLookup>(`/api/customer-identity/${encodeURIComponent(name)}`);
}

export function getCustomer360(canonicalCustomerId: string) {
  return apiGet<Customer360>(`/api/customer-identity/360/${encodeURIComponent(canonicalCustomerId)}`);
}
