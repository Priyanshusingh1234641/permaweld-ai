"use client";
import { RequireRole } from "@/components/shared/auth-guard";
import { Card, CardContent } from "@/components/ui/card";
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
      {/* MASTER TASK v2, Part A.1 — PatternIntelligenceView has no Card of
          its own, so a real Card now supplies the white surface the old
          bg-background wrapper used to. */}
      <div className="ai-workspace">
        <Card>
          <CardContent className="p-5 sm:p-6">
            <PatternIntelligenceView />
          </CardContent>
        </Card>
      </div>
    </RequireRole>
  );
}
