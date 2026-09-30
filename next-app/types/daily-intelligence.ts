// Mirrors web/src/pages/CommandCenter.tsx's local shapes and
// fastapi_service/routers/command_center.py's actual return dicts.
export interface DailyBriefing {
  critical_count: number;
  high_count: number;
  ai_summary: string;
  top_actions?: { priority: string; action: string }[];
}

export interface DollarIntelligence {
  current_rate: number;
  // Additive fields from this batch's fix — see BATCH5_COMPLETION_REPORT.md.
  // "live" = a genuine exchangerate-api.com quote this request; any other
  // value (e.g. "cached") means the hardcoded 96.13 emergency fallback.
  rate_status: string;
  rate_source: string;
  change_1_year: string;
  change_1_month: string;
  trend: "UP" | "DOWN";
  alert: boolean;
  recommendation: string;
}
