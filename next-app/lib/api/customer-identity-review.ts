import { apiGet, apiPost } from "./client";
import type { PendingIdentityReview, ResolveIdentityReviewRequest } from "@/types/customer-identity-review";

// Reuses the Phase 28 customer-identity Express route (md-only, see
// server/src/routes/customerIdentity.routes.ts) — thin fetch layer only,
// no review logic duplicated here.
export function getPendingIdentityReviews() {
  return apiGet<{ reviews: PendingIdentityReview[] }>("/api/customer-identity/reviews/pending");
}

export function resolveIdentityReview(reviewId: string, body: ResolveIdentityReviewRequest) {
  return apiPost<PendingIdentityReview>(`/api/customer-identity/reviews/${encodeURIComponent(reviewId)}/resolve`, body);
}
