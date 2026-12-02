"use client";
import * as React from "react";
import { useSearchParams } from "next/navigation";
import { usePageHeader } from "@/hooks/use-page-header";
import { useAuthStore } from "@/stores/auth-store";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { QUOTATION_ROLES } from "@/lib/domain/roles";
import { NewQuotationTab } from "@/components/quotation/new-quotation-tab";
import { PastQuotationsTab } from "@/components/quotation/past-quotations-tab";
import { QuotationIntelligenceTab } from "@/components/quotation/quotation-intelligence-tab";
import { RfqDraftTab } from "@/components/quotation/rfq-draft-tab";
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
  // Mirrors new-quotation-tab.tsx's own "unsaved edits" tracking so this
  // page can warn before switching away from the New Quotation tab —
  // the beforeunload listener inside that component only covers leaving
  // the page/tab entirely, not switching to Past Quotations/RFQ/
  // Intelligence within this same page.
  const [newTabDirty, setNewTabDirty] = React.useState(false);

  // Category is a free dropdown for every desk — just pick a sensible
  // starting value per role (Sales Team quotes Product most often, Tender
  // Team quotes Service most often) so the field isn't blank on load.
  const defaultCategory: "Product" | "Service" = role === "desk2" ? "Service" : "Product";

  // Phase 72's own OPEN_QUOTATION key already relies on this: the real
  // quote_no is kept as-is (never suffixed) so the New Quotation tab's
  // "Save Changes" path (new-quotation-tab.tsx) edits that exact past
  // quotation in place instead of generating a brand-new one.
  function handleEdit(q: EditQuote) {
    setEditQuote(q);
    setTab("new");
  }

  function handleTabChange(next: string) {
    if (tab === "new" && next !== "new" && newTabDirty) {
      if (!window.confirm("You have unsaved changes on this quotation. Leave without saving?")) return;
    }
    setTab(next);
  }

  return (
    // UI-match pass (app-wide rollout, batch 2) — same `.ai-workspace`
    // token scope as Command Deck/Dashboard/Sales. Every element below
    // already reads shared Tabs/Card/form tokens, so this is purely a
    // token-cascade change — zero layout or logic changes, and the
    // Phase 72 OPEN_QUOTATION tab/search wiring above is untouched.
    <div className="ai-workspace">
      {/* MASTER TASK v2, Part A.1 — the explicitly named example: New/Past
          Quotation tabs have no Card of their own (QuotationIntelligenceTab
          does), so a real Card now supplies the white surface the old
          bg-background wrapper used to, instead of raw form fields/tables
          floating on the grey canvas. */}
      <Card>
        <CardContent className="p-5 sm:p-6">
          <Tabs value={tab} onValueChange={handleTabChange}>
            <TabsList>
              <TabsTrigger value="new">New Quotation</TabsTrigger>
              <TabsTrigger value="rfq">RFQ Draft</TabsTrigger>
              <TabsTrigger value="past">Past Quotations</TabsTrigger>
              <TabsTrigger value="intelligence">Intelligence Summary</TabsTrigger>
            </TabsList>
            <TabsContent value="new">
              <NewQuotationTab key={editQuote?.quote_no ?? "new"} defaultCategory={defaultCategory} editQuote={editQuote} onDirtyChange={setNewTabDirty} />
            </TabsContent>
            <TabsContent value="rfq">
              <RfqDraftTab />
            </TabsContent>
            <TabsContent value="past">
              <PastQuotationsTab onEdit={handleEdit} role={role} initialSearch={initialQuote} />
            </TabsContent>
            <TabsContent value="intelligence">
              <QuotationIntelligenceTab />
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </div>
  );
}

export default function QuotationPage() {
  return (
    <RequireRole allow={QUOTATION_ROLES}>
      <QuotationContent />
    </RequireRole>
  );
}
