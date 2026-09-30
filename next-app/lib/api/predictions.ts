import { apiPost } from "./client";
import type {
  CashFlowRequest,
  CashFlowResult,
  PricingRequest,
  PricingResult,
  TenderWinRequest,
  TenderWinResult,
} from "@/types/predictions";

// Reuses the identical Express routes web/src/pages/Predictions.tsx
// calls (server/src/routes/predictions.routes.ts) — md-only. Each is a
// real Claude call (~30s) — never cached, never auto-fired.
export function predictTenderWin(data: TenderWinRequest) {
  return apiPost<TenderWinResult>("/api/predictions/tender-win", data);
}

export function predictCashFlow(data: CashFlowRequest) {
  return apiPost<CashFlowResult>("/api/predictions/cash-flow", data);
}

export function predictPricing(data: PricingRequest) {
  return apiPost<PricingResult>("/api/predictions/pricing", data);
}
