"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { useDataEntryMeta } from "@/hooks/use-data-entry-meta";
import { useAuthStore } from "@/stores/auth-store";
import { RequireRole } from "@/components/shared/auth-guard";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { tabsForRole, viewEntriesShowFor } from "@/lib/domain/data-entry-tabs";
import { DATA_ENTRY_ROLES } from "@/lib/domain/roles";
import { SalesEntryForm } from "@/components/data-entry/sales-entry-form";
import { BillingEntryForm } from "@/components/data-entry/billing-entry-form";
import { TenderEntryForm } from "@/components/data-entry/tender-entry-form";
import { TenderSubmissionForm } from "@/components/data-entry/tender-submission-form";
import { StockInForm } from "@/components/data-entry/stock-in-form";
import { StockDispatchForm } from "@/components/data-entry/stock-dispatch-form";
import { OutstandingUpdateForm } from "@/components/data-entry/outstanding-update-form";
import { ViewEntriesTab } from "@/components/data-entry/view-entries-tab";
import type { DataEntryTabKey } from "@/lib/domain/data-entry-tabs";

// Port of web/src/pages/DataEntry.tsx — the only page open to every desk
// role on the backend (no requireRole call on
// server/src/routes/dataEntry.routes.ts beyond requireAuth), matching
// login_dashboard.py's show_data_entry() giving every desk its own entry
// forms. RequireRole here is intentionally the widest allow-list in the
// app (all 5 roles) rather than absent, so the page still degrades to
// /unavailable for a role that somehow doesn't match any known role.
function DataEntryContent() {
  usePageHeader("Data Entry", "Add new sales, billing, tender, and stock records");
  const role = useAuthStore((s) => s.user?.role);
  const { meta, loading, isError, refetch } = useDataEntryMeta();

  if (loading) return <SectionSkeleton rows={6} />;
  if (isError) return <ErrorState description="Could not load Data Entry dropdown options." onRetry={() => refetch()} />;

  const tabs = tabsForRole(role);
  const show = viewEntriesShowFor(role);

  function renderTab(value: DataEntryTabKey) {
    switch (value) {
      case "sales":
        return <SalesEntryForm meta={meta} />;
      case "billing":
        return <BillingEntryForm meta={meta} />;
      case "tender":
        return <TenderEntryForm meta={meta} />;
      case "submission":
        return <TenderSubmissionForm meta={meta} />;
      case "stock-in":
        return <StockInForm meta={meta} />;
      case "stock-dispatch":
        return <StockDispatchForm meta={meta} />;
      case "outstanding":
        return <OutstandingUpdateForm meta={meta} />;
      case "view":
        return <ViewEntriesTab show={show} />;
    }
  }

  return (
    // UI-match pass (app-wide rollout, batch 9) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; every entry form's fields, validation, and submission
    // logic below is untouched.
    <div className="ai-workspace">
      {/* MASTER TASK v2, Part A.1 — see admin/users/page.tsx's identical
          comment: these entry forms have no Card of their own, so a real
          Card now supplies the white surface the old bg-background
          wrapper used to. */}
      <Card>
        <CardContent className="p-5 sm:p-6">
          <Tabs defaultValue={tabs[0].value}>
            <TabsList>
              {tabs.map((t) => (
                <TabsTrigger key={t.value} value={t.value}>
                  {t.label}
                </TabsTrigger>
              ))}
            </TabsList>
            {tabs.map((t) => (
              <TabsContent key={t.value} value={t.value}>
                {renderTab(t.value)}
              </TabsContent>
            ))}
          </Tabs>
        </CardContent>
      </Card>
    </div>
  );
}

export default function DataEntryPage() {
  return (
    <RequireRole allow={DATA_ENTRY_ROLES}>
      <DataEntryContent />
    </RequireRole>
  );
}
