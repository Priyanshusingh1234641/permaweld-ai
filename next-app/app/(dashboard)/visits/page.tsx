"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { SALES_ROLES } from "@/lib/domain/roles";
import { LogVisitTab } from "@/components/visit-tracker/log-visit-tab";
import { AllVisitsTab } from "@/components/visit-tracker/all-visits-tab";
import { FollowupsDueTab } from "@/components/visit-tracker/followups-due-tab";

// Port of web/src/pages/VisitTracker.tsx — closing an accidental gap from
// Batch 2 (Sales domain): this real feature was never migrated when
// Sales/Quotations/Invoices were. Backend gate: requireRole("md","desk1")
// on server/src/routes/visitTracker.routes.ts — identical to Sales, so
// SALES_ROLES is reused rather than duplicated.
function VisitTrackerContent() {
  usePageHeader("Visit Tracker", "Log client visits and track follow-ups");

  return (
    // UI-match pass (app-wide rollout, batch 9) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; all three tabs' logic is untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="log">
        <TabsList>
          <TabsTrigger value="log">Log Visit</TabsTrigger>
          <TabsTrigger value="all">All Visits</TabsTrigger>
          <TabsTrigger value="followups">Follow-ups Due</TabsTrigger>
        </TabsList>
        <TabsContent value="log">
          <LogVisitTab />
        </TabsContent>
        <TabsContent value="all">
          <AllVisitsTab />
        </TabsContent>
        <TabsContent value="followups">
          <FollowupsDueTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function VisitsPage() {
  return (
    <RequireRole allow={SALES_ROLES}>
      <VisitTrackerContent />
    </RequireRole>
  );
}
