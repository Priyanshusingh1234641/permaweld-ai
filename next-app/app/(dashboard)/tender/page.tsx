"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { TENDER_ROLES } from "@/lib/domain/roles";
import { TenderOverviewTab } from "@/components/tender/tender-overview-tab";
import { TenderDataTab } from "@/components/tender/tender-data-tab";
import { NewTenderTab } from "@/components/tender/new-tender-tab";
import { SavedTendersTab } from "@/components/tender/saved-tenders-tab";
import { AwardedTab } from "@/components/tender/awarded-tab";

// Port of web/src/pages/Tender.tsx — Desk2's primary domain page. Backend
// gate is requireRole("md","desk2") on every /api/tender/* route
// (server/src/routes/tender.routes.ts); TENDER_ROLES here matches it
// exactly (see lib/domain/roles.ts / tests/role-permissions.test.ts).
function TenderContent() {
  usePageHeader("Tender", "Tender pipeline, PO status, and value breakdown");

  return (
    // UI-match pass (app-wide rollout, batch 2) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; tab wiring and data/logic below are untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="data">Data</TabsTrigger>
          <TabsTrigger value="new">New Tender</TabsTrigger>
          <TabsTrigger value="saved">Saved Tenders</TabsTrigger>
          <TabsTrigger value="awarded">Awarded</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <TenderOverviewTab />
        </TabsContent>
        <TabsContent value="data">
          <TenderDataTab />
        </TabsContent>
        <TabsContent value="new">
          <NewTenderTab />
        </TabsContent>
        <TabsContent value="saved">
          <SavedTendersTab />
        </TabsContent>
        <TabsContent value="awarded">
          <AwardedTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function TenderPage() {
  return (
    <RequireRole allow={TENDER_ROLES}>
      <TenderContent />
    </RequireRole>
  );
}
