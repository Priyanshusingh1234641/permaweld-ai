"use client";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { INVOICES_ROLES, INVOICES_WRITE_ROLES } from "@/lib/domain/roles";
import { useAuthStore } from "@/stores/auth-store";
import { NewInvoiceTab } from "@/components/invoices/new-invoice-tab";
import { InvoiceListTab } from "@/components/invoices/invoice-list-tab";
import { PrintInvoiceTab } from "@/components/invoices/print-invoice-tab";
import type { Role } from "@/types/auth";

// Port of web/src/pages/Invoices.tsx. Backend write gate is `salesWriters`
// (md,desk1,desk2) on server/src/routes/invoices.routes.ts — Bug 1, urgent
// fix 2026-12-03: this used to be md,desk1 only, so Mani (desk2) saving an
// invoice hit a 403 that the frontend then mislabelled as "permission to
// view this" (see lib/utils/error.ts's describeError fix). desk3
// (Accounts) stays read-only, which is also new here: the "New Invoice"
// tab used to be shown to every role in INVOICES_ROLES unconditionally, so
// desk3 could open it and would only discover they couldn't save AFTER
// trying.
export function InvoicesContent() {
  // "auto-deducts stock" removed from the subtitle, same fix as the
  // backend's stock_deduction_gate — Tally is the real source of truth
  // for stock, and these invoices are also entered in Tally, so this
  // never actually deducts anything unless PORTAL_STOCK_DEDUCTION_ENABLED
  // is explicitly turned on.
  usePageHeader("Invoices", "Create sales invoices");
  const role = useAuthStore((s) => s.user?.role);
  const canWrite = INVOICES_WRITE_ROLES.includes(role as Role);

  // Phase 83A — OPEN_INVOICE ui_action support: a "?invoice=<invoice_no>"
  // query param (lib/actions/action-registry.ts) lands directly on the
  // All Invoices tab with that invoice pre-filtered, mirroring
  // quotations/page.tsx's identical OPEN_QUOTATION pattern. Fixes the
  // Phase 83 audit finding that this page previously ignored the param
  // entirely and always opened the unfiltered New Invoice tab.
  const searchParams = useSearchParams();
  const initialInvoice = searchParams.get("invoice") ?? undefined;
  const [tab, setTab] = React.useState(() => (initialInvoice || !canWrite ? "list" : "new"));

  return (
    // UI-match pass (app-wide rollout, batch 3) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; the Phase 83A OPEN_INVOICE tab/search wiring above is
    // untouched.
    <div className="ai-workspace">
      {/* MASTER TASK v2, Part A.1 — see admin/users/page.tsx's identical
          comment: NewInvoiceTab has no Card of its own, so a real Card now
          supplies the white surface the old bg-background wrapper used to. */}
      <Card>
        <CardContent className="p-5 sm:p-6">
          <Tabs value={tab} onValueChange={setTab}>
            <TabsList>
              {/* Read-only (desk3) gets no "New Invoice" tab at all — there
                  is no read-only view of a blank creation form to show,
                  same pattern Awarded/Tender already use for their own
                  write-only tabs. */}
              {canWrite && <TabsTrigger value="new">New Invoice</TabsTrigger>}
              <TabsTrigger value="list">All Invoices</TabsTrigger>
              <TabsTrigger value="print">Print</TabsTrigger>
            </TabsList>
            {canWrite && (
              <TabsContent value="new">
                <NewInvoiceTab />
              </TabsContent>
            )}
            <TabsContent value="list">
              <InvoiceListTab initialSearch={initialInvoice} />
            </TabsContent>
            <TabsContent value="print">
              <PrintInvoiceTab />
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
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
