import { apiGet } from "./client";
import type { QuarterValidationReport } from "@/types/quarter-validation";

// Reuses the identical Express routes web/src/pages/QuarterValidation.tsx
// calls (server/src/routes/quarterValidation.routes.ts) — md-only.
export function getQuarterValidationReport() {
  return apiGet<QuarterValidationReport>("/api/quarter-validation/report");
}

export function getAiQuarterValidation() {
  return apiGet<{ validation: string }>("/api/quarter-validation/ai-validation");
}
