import { apiPost } from "./client";
import type { SalesIntelligenceCapabilitiesResult } from "@/types/sales-intelligence";

// Smart Features Phase 4 (TOP_PRODUCTS) / Phase 12 Part 5 (PRODUCT_TRENDS).
// Proxies to the existing SalesIntelligenceAgent dispatch endpoint
// (server/src/routes/agentCoreTest.routes.ts::/api/agent-core-test/sales,
// requireRole("md","desk1") — mirrors SALES_ROLES) rather than a new route,
// since that endpoint already accepts an arbitrary capabilities list and
// forwards it unchanged to the agent.
export function getProductSalesIntelligence() {
  return apiPost<SalesIntelligenceCapabilitiesResult>("/api/agent-core-test/sales", {
    capabilities: ["TOP_PRODUCTS", "PRODUCT_TRENDS"],
  });
}
