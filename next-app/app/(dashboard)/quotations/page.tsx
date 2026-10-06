"use client";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import { usePageHeader } from "@/hooks/use-page-header";
import { useAuthStore } from "@/stores/auth-store";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { QUOTATION_ROLES } from "@/lib/domain/roles";
import { NewQuotationTab } from "@/components/quotation/new-quotation-tab";
import { PastQuotationsTab } from "@/components/quotation/past-quotations-tab";
import { QuotationIntelligenceTab } from "@/components/quotation/quotation-intelligence-tab";
import type { EditQuote } from "@/types/quotation";

// Port of web/src/pages/Quotation.tsx — shared by md/desk1/desk2 (backend
// gate: requireRole("md","desk1","desk2") on
// server/src/routes/quotation.routes.ts).
function QuotationContent() {
  usePageHeader("Quotation Generator", "Permaweld format — professional PDF");
  const role = useAuthStore((s) => s.user?.role);
  // Phase 72 — OPEN_QUOTATION ui_action support: a "?quote=<quote_no>"
  // query param (lib/actions/action-registry.ts) lands directly on the
  // Past Quotations tab with that reference pre-filled in its own search
  // box, instead of the default New Quotation tab.
  const searchParams = useSearchParams();
  const initialQuote = searchParams.get("quote") ?? undefined;
  const [tab, setTab] = React.useState(() => (initialQuote ? "past" : "new"));
  const [editQuote, setEditQuote] = React.useState<EditQuote | null>(null);

  // Category is a free dropdown for every desk — just pick a sensible
  // starting value per role (Sales Team quotes Product most often, Tender
  // Team quotes Service most often) so the field isn't blank on load.
  const defaultCategory: "Product" | "Service" = role === "desk2" ? "Service" : "Product";

  function handleEdit(q: EditQuote) {
    setEditQuote({ ...q, quote_no: `${q.quote_no}-edit-${Date.now()}` });
    setTab("new");
  }

  return (
    <Tabs value={tab} onValueChange={setTab}>
      <TabsList>
        <TabsTrigger value="new">New Quotation</TabsTrigger>
        <TabsTrigger value="past">Past Quotations</TabsTrigger>
        <TabsTrigger value="intelligence">Intelligence Summary</TabsTrigger>
      </TabsList>
      <TabsContent value="new">
        <NewQuotationTab key={editQuote?.quote_no ?? "new"} defaultCategory={defaultCategory} editQuote={editQuote} />
      </TabsContent>
      <TabsContent value="past">
        <PastQuotationsTab onEdit={handleEdit} role={role} initialSearch={initialQuote} />
      </TabsContent>
      <TabsContent value="intelligence">
        <QuotationIntelligenceTab />
      </TabsContent>
    </Tabs>
  );
}

export default function QuotationPage() {
  return (
    <RequireRole allow={QUOTATION_ROLES}>
      <QuotationContent />
    </RequireRole>
  );
}
