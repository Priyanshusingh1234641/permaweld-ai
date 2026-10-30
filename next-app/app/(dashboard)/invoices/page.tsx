"use client";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { INVOICES_ROLES } from "@/lib/domain/roles";
import { NewInvoiceTab } from "@/components/invoices/new-invoice-tab";
import { InvoiceListTab } from "@/components/invoices/invoice-list-tab";
import { PrintInvoiceTab } from "@/components/invoices/print-invoice-tab";

// Port of web/src/pages/Invoices.tsx — backend gate is
// requireRole("md","desk1") on server/src/routes/invoices.routes.ts
// (the legacy Invoice tab lives inside desk1's Sales page, so desk1 needs
// the same access as md, not md-only).
export function InvoicesContent() {
  usePageHeader("Invoices", "Create sales invoices — auto-deducts stock");
  // Phase 83A — OPEN_INVOICE ui_action support: a "?invoice=<invoice_no>"
  // query param (lib/actions/action-registry.ts) lands directly on the
  // All Invoices tab with that invoice pre-filtered, mirroring
  // quotations/page.tsx's identical OPEN_QUOTATION pattern. Fixes the
  // Phase 83 audit finding that this page previously ignored the param
  // entirely and always opened the unfiltered New Invoice tab.
  const searchParams = useSearchParams();
  const initialInvoice = searchParams.get("invoice") ?? undefined;
  const [tab, setTab] = React.useState(() => (initialInvoice ? "list" : "new"));

  return (
    // UI-match pass (app-wide rollout, batch 3) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; the Phase 83A OPEN_INVOICE tab/search wiring above is
    // untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="new">New Invoice</TabsTrigger>
          <TabsTrigger value="list">All Invoices</TabsTrigger>
          <TabsTrigger value="print">Print</TabsTrigger>
        </TabsList>
        <TabsContent value="new">
          <NewInvoiceTab />
        </TabsContent>
        <TabsContent value="list">
          <InvoiceListTab initialSearch={initialInvoice} />
        </TabsContent>
        <TabsContent value="print">
          <PrintInvoiceTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function InvoicesPage() {
  return (
    <RequireRole allow={INVOICES_ROLES}>
      <InvoicesContent />
    </RequireRole>
  );
}
