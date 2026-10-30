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
      {/* UI-match pass (app-wide sweep, batch 11) — same `.ai-workspace`
          token scope as the other pages. Purely a token-cascade change;
          the detection logic inside PatternIntelligenceView is untouched. */}
      <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
        <PatternIntelligenceView />
      </div>
    </RequireRole>
  );
}
