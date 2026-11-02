"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { TALLY_ROLES } from "@/lib/domain/roles";
import { PlanTab } from "@/components/import-planning/plan-tab";
import { CapitalTab } from "@/components/import-planning/capital-tab";
import { VelocityTab } from "@/components/import-planning/velocity-tab";
import { StockAgingTab } from "@/components/import-planning/stock-aging-tab";
import { FxImpactTab } from "@/components/import-planning/fx-impact-tab";

// Port of web/src/pages/ImportPlanning.tsx — md-only
// (server/src/routes/importPlanning.routes.ts). Every tab reads the
// SQLite `stock` table (data/permaweld.db), confirmed stale this session
// — every tab shows a FreshnessNotice; the Sales Velocity tab additionally
// flags its `velocity_score` field as HEURISTIC (see velocity-tab.tsx).
function ImportPlanningContent() {
  usePageHeader("Import Planning", "Sales velocity, stock aging, import budgeting, and FX impact");

  return (
    // UI-match pass (app-wide sweep, batch 12) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // every tab's freshness notice and heuristic labeling is untouched.
    <div className="ai-workspace">
      {/* MASTER TASK v2, Part A.1 — see admin/users/page.tsx's identical
          comment: a real Card now supplies the white surface TabsContent
          itself doesn't. */}
      <Card>
        <CardContent className="p-5 sm:p-6">
          <Tabs defaultValue="plan">
            <TabsList>
              <TabsTrigger value="plan">Import Plan</TabsTrigger>
              <TabsTrigger value="capital">Capital Allocation</TabsTrigger>
              <TabsTrigger value="velocity">Sales Velocity</TabsTrigger>
              <TabsTrigger value="aging">Stock Aging</TabsTrigger>
              <TabsTrigger value="fx">FX Impact</TabsTrigger>
            </TabsList>
            <TabsContent value="plan">
              <PlanTab />
            </TabsContent>
            <TabsContent value="capital">
              <CapitalTab />
            </TabsContent>
            <TabsContent value="velocity">
              <VelocityTab />
            </TabsContent>
            <TabsContent value="aging">
              <StockAgingTab />
            </TabsContent>
            <TabsContent value="fx">
              <FxImpactTab />
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </div>
  );
}

export default function ImportPlanningPage() {
  return (
    <RequireRole allow={TALLY_ROLES}>
      <ImportPlanningContent />
    </RequireRole>
  );
}
