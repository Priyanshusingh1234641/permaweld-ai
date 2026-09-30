// Mirrors agent_core.customer_identity.matcher.match_customer's result
// shape (GET /api/customer-identity/{name}) and
// agent_core.customer_identity.customer_360.build_customer_360's output
// (GET /api/customer-identity/360/{id}). Every field the backend can't
// safely compute arrives as the literal string "NOT_AVAILABLE" — never a
// fabricated number — so callers must check for that sentinel rather than
// assume every field is numeric/populated.
export const NOT_AVAILABLE = "NOT_AVAILABLE" as const;

export interface CustomerIdentityLookup {
  // Phase 30 fix: agent_core.customer_identity.matcher's EXACT constant is
  // literally the string "VERIFIED" (see matcher.py: `EXACT = "VERIFIED"`)
  // — the API never returns "EXACT". `tier` is TIER_EXACT..TIER_FUZZY
  // (an int 1-4), never a string.
  status: "VERIFIED" | "MATCH_REVIEW_REQUIRED" | "CONFLICT" | "UNMATCHED";
  canonical_customer_id: string | null;
  candidate_canonical_id: string | null;
  conflicting_candidate_id: string | null;
  tier: number | null;
  confidence: number | null;
  reason: string | null;
}

export interface CustomerTimelineEvent {
  event_type: string;
  event_date: string | null;
  source: string;
  customer_key: string;
  raw_name: string | null;
  amount: number | null;
  source_reference: string | null;
  product?: string | null;
  quantity?: number | null;
  payment_status?: string | null;
}

export interface CustomerProductRelationship {
  product: string;
  purchase_count: number;
  total_quantity: number;
  total_amount: number;
}

export interface CustomerLearningRecommendation {
  evidence_id: string;
  category: string;
  summary: string;
  severity?: string;
  first_observed_at: string;
  feedback_status: string | null;
  outcome_status: string | null;
  outcome_source: string | null;
  evaluation_status?: string;
}

export interface Customer360 {
  canonical_customer_id: string;
  status?: "NOT_FOUND";
  identity?: {
    display_name: string;
    normalized_customer_name: string;
    match_method: string;
    match_confidence: number;
  };
  aliases?: string[];
  first_seen?: string | typeof NOT_AVAILABLE;
  last_seen?: string | typeof NOT_AVAILABLE;
  source_records?: { source: string; count: number }[] | typeof NOT_AVAILABLE;
  sales_history?: Record<string, unknown> | typeof NOT_AVAILABLE;
  outstanding_history?: Record<string, unknown> | typeof NOT_AVAILABLE;
  quotation_history?: Record<string, unknown> | typeof NOT_AVAILABLE;
  purchase_relationship?: Record<string, unknown> | typeof NOT_AVAILABLE;
  visit_history?: Record<string, unknown> | typeof NOT_AVAILABLE;
  products_purchased?: CustomerProductRelationship[];
  transaction_counts?: Record<string, number>;
  total_records?: number;
  recent_activity?: CustomerTimelineEvent[];
  historical_activity_timeline?: CustomerTimelineEvent[];
  data_completeness_note?: string;
  learning_history?: {
    canonical_customer_id: string;
    recommendation_count: number;
    recommendations: CustomerLearningRecommendation[];
  };
  available_categories?: string[] | typeof NOT_AVAILABLE;
  unresolved_reviews?: {
    count: number;
    candidates: { review_id: string; candidate_display_name: string; similarity_score: number }[];
  };
}
