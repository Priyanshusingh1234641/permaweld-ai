// Mirrors agent_core/agents/sales_intelligence_agent.py's TOP_PRODUCTS and
// PRODUCT_TRENDS capabilities (Smart Features Phase 4 / Phase 12 Part 5).

export interface TopProductsResult {
  status?: "DATA_NOT_AVAILABLE";
  data_quality?: "real";
  top_products?: { product: string; revenue: number }[];
}

export interface ProductTrend {
  product: string;
  data_quality?: "real";
  trend: "INCREASING" | "DECREASING" | "STEADY";
  [revenueKey: string]: string | number | undefined;
}

export interface ProductTrendsResult {
  status?: "DATA_NOT_AVAILABLE";
  reason?: string;
  data_quality?: "real";
  compared_years?: { from: string; to: string };
  excluded_still_accumulating_years?: string[];
  coverage_note?: string;
  trend_classification_rule?: string;
  products?: ProductTrend[];
}

export interface SalesIntelligenceCapabilitiesResult {
  data: {
    top_products?: TopProductsResult;
    product_trends?: ProductTrendsResult;
  };
}
