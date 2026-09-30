"use client";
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
function InvoicesContent() {
  usePageHeader("Invoices", "Create sales invoices — auto-deducts stock");

  return (
    <Tabs defaultValue="new">
      <TabsList>
        <TabsTrigger value="new">New Invoice</TabsTrigger>
        <TabsTrigger value="list">All Invoices</TabsTrigger>
        <TabsTrigger value="print">Print</TabsTrigger>
      </TabsList>
      <TabsContent value="new">
        <NewInvoiceTab />
      </TabsContent>
      <TabsContent value="list">
        <InvoiceListTab />
      </TabsContent>
      <TabsContent value="print">
        <PrintInvoiceTab />
      </TabsContent>
    </Tabs>
  );
}

export default function InvoicesPage() {
  return (
    <RequireRole allow={INVOICES_ROLES}>
      <InvoicesContent />
    </RequireRole>
  );
}
