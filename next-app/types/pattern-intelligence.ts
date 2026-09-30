// Phase 32 — Business & Customer Pattern Intelligence. Mirrors
// agent_core/pattern_intelligence/models.py::build_pattern_record() exactly
// — a pattern is an OBSERVATION (status/metrics/provenance), never a
// prediction, score, or classification.

export type PatternStatus = "OBSERVED_CHANGE" | "INSUFFICIENT_DATA" | "NO_DATA" | "UNAVAILABLE";

export interface PatternRecord {
  pattern_id: string;
  scope: "CUSTOMER" | "BUSINESS";
  canonical_customer_id: string | null;
  pattern_type: string;
  status: PatternStatus;
  summary: string;
  metrics: Record<string, unknown>;
  period: Record<string, unknown>;
  evidence_count: number;
  source_categories: string[];
  generated_at: string;
  data_quality_status: string;
  identity_status: string | null;
  provenance: Record<string, unknown>;
}

export interface BusinessPatternIntelligence {
  status: "OK";
  patterns: PatternRecord[];
}

export interface CustomerPatternIntelligence {
  status: "OK" | "NOT_FOUND";
  canonical_customer_id: string;
  display_name?: string | null;
  reason?: string;
  patterns: PatternRecord[];
}
