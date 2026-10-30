// Mirrors fastapi_service/routers/agent_core_test.py::daily_summary()'s
// actual return dict (Smart Features Phase 1). Each agent's own `data`
// shape varies by field — every field the UI reads is optional/nullable
// here rather than assumed present, since an agent can legitimately return
// DATA_NOT_AVAILABLE or omit a key on partial failure (see AgentResult in
// agent_core/base/agent_result.py: status can be success/partial/failed).

export interface AgentFinding {
  type?: string;
  severity?: "high" | "medium" | "low" | string;
  message?: string;
  value?: number;
  threshold?: number;
  signal?: string;
}

export interface DispatchedAgentResult {
  status: "success" | "partial" | "failed" | "skipped";
  summary: string;
  data: Record<string, unknown>;
  findings: AgentFinding[];
  recommendations: string[];
  risk_level: "low" | "medium" | "high" | "critical";
  errors: string[];
}

export interface MostRecentSalesDay {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  date?: string;
  is_today?: boolean;
  revenue?: number;
  transaction_count?: number;
  freshness_warning?: string | null;
  note?: string | null;
  error?: string;
}

export interface SalesResult extends DispatchedAgentResult {
  most_recent_day: MostRecentSalesDay;
}

export interface TotalOutstanding {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  source?: string;
  total_outstanding?: number;
  overdue_count?: number;
}

export interface RiskCounts {
  LOW?: number;
  MEDIUM?: number;
  HIGH?: number;
  CRITICAL?: number;
}

// Mirrors agent_core/agents/_shared_outstanding_risk.py::classify_client_risk —
// one row per client with pending outstanding, used for both the
// collection-priority list and the risk-count gauge.
export interface CollectionPriorityClient {
  client: string;
  total_pending: number;
  risk: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
}

export interface OutstandingResult extends DispatchedAgentResult {
  data: DispatchedAgentResult["data"] & {
    total_outstanding?: TotalOutstanding;
    aging_analysis?: { status?: string; buckets?: Record<string, number>; reconciles_with_total?: boolean };
    overdue_analysis?: { status?: string; overdue_90_plus_days?: number; overdue_90_plus_pct_of_total?: number };
    risk_analysis?: { status?: string; counts_by_risk?: RiskCounts };
    collection_priority?: { status?: string; top_priority?: CollectionPriorityClient[] };
    trend_analysis?: { status: "DATA_NOT_AVAILABLE"; reason: string };
  };
}

export interface StockSummary {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  total_products?: number;
  low_stock?: number;
  out_of_stock?: number;
  categories?: string[];
}

export interface StockResult extends DispatchedAgentResult {
  data: DispatchedAgentResult["data"] & { summary?: StockSummary };
  stock_value_sqlite_freshness_warning: string | null;
}

export interface DailyBriefing {
  generated_by: string;
  sections: {
    sales: string[];
    outstanding: string[];
    stock: string[];
    risks: string[];
    actions: string[];
  };
}

// Phase 12, Part 3 — Smart Business Recommendation Engine. Deterministic,
// non-LLM: every item traces to real data already present elsewhere in this
// same response (see fastapi_service/services/daily_summary.py::build_recommendation_feed).
export interface RecommendationFeedItem {
  recommendation: string;
  why: string;
  source: string;
  data_quality: string;
  severity: "critical" | "high" | "medium" | "low" | string;
  related_page: string;
}

export interface AutomationStatusSnapshot {
  system_status?: "healthy" | "degraded" | "failed" | "unknown";
  kill_switch?: { active: boolean };
  active_workflows?: number;
  failed_workflows?: number;
  status?: "DATA_NOT_AVAILABLE";
}

export interface DailySummary {
  generated_at: string;
  role: string;
  sales: SalesResult;
  outstanding: OutstandingResult;
  stock: StockResult;
  risks: DispatchedAgentResult;
  automation_status: AutomationStatusSnapshot;
  briefing: DailyBriefing;
  recommendation_feed: RecommendationFeedItem[];
  data_authority_note: string;
}
