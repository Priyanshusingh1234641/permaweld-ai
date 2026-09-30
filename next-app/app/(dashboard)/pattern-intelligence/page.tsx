"use client";
import { RequireRole } from "@/components/shared/auth-guard";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { PatternIntelligenceView } from "@/components/pattern-intelligence/pattern-intelligence-view";

// Phase 32 — backend gate: requireRole("md") on
// server/src/routes/patternIntelligence.routes.ts, plus
// agent_core.pattern_intelligence.service's own role check (defense in
// depth). INTELLIGENCE_ROLES is ["md"], matching that gate exactly — same
// pattern as /customer-identity-review.
export default function PatternIntelligencePage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <PatternIntelligenceView />
    </RequireRole>
  );
}
