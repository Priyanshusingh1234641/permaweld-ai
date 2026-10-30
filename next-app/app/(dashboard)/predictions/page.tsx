"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { TenderWinTab } from "@/components/predictions/tender-win-tab";
import { CashFlowTab } from "@/components/predictions/cash-flow-tab";
import { PricingTab } from "@/components/predictions/pricing-tab";

// Port of web/src/pages/Predictions.tsx — md-only
// (server/src/routes/predictions.routes.ts).
function PredictionsContent() {
  usePageHeader("Predictions", "AI-powered tender win, cash flow, and pricing predictions");

  return (
    // UI-match pass (app-wide sweep, batch 13) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // all three tabs' prediction logic is untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="tender">
        <TabsList>
          <TabsTrigger value="tender">Tender Win</TabsTrigger>
          <TabsTrigger value="cashflow">Cash Flow</TabsTrigger>
          <TabsTrigger value="pricing">Best Pricing</TabsTrigger>
        </TabsList>
        <TabsContent value="tender">
          <TenderWinTab />
        </TabsContent>
        <TabsContent value="cashflow">
          <CashFlowTab />
        </TabsContent>
        <TabsContent value="pricing">
          <PricingTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function PredictionsPage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <PredictionsContent />
    </RequireRole>
  );
}
