// Mirrors agent_core.customer_identity.models.ReviewCandidate.to_dict()
// (GET /api/customer-identity/reviews/pending) exactly — no new backend
// shape invented here. `conflicting_canonical_id` is the sole signal that
// distinguishes a CONFLICT (two comparably-likely candidates) from an
// ordinary MATCH_REVIEW_REQUIRED (one candidate): the backend never stores
// a separate "CONFLICT" status on the review itself (see matcher.py).
export interface PendingIdentityReview {
  review_id: string;
  candidate_display_name: string;
  candidate_normalized_name: string;
  source_system: string;
  matched_canonical_id: string | null;
  similarity_score: number | null;
  status: "REVIEW_REQUIRED" | "VERIFIED" | "REJECTED";
  created_at: string;
  resolved_at: string | null;
  resolved_by: string | null;
  resolution_note: string | null;
  resolution_canonical_id: string | null;
  conflicting_canonical_id: string | null;
  history: Record<string, unknown>[];
}

export interface ResolveIdentityReviewRequest {
  decision: "VERIFIED" | "REJECTED";
  note?: string;
  // Required only to resolve a CONFLICT in favor of the non-default
  // candidate — agent_core.customer_identity.review.resolve_review()
  // rejects any value that isn't one of the review's own two candidates.
  target_canonical_customer_id?: string;
}
