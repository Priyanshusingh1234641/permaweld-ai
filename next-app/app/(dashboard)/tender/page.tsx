"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { AttentionList, sortByUrgency, type AttentionItem } from "@/components/dashboard/attention-list";
import { TENDER_ROLES, TENDER_WRITE_ROLES } from "@/lib/domain/roles";
import { useAuthStore } from "@/stores/auth-store";
import type { Role } from "@/types/auth";
import { TenderOverviewTab } from "@/components/tender/tender-overview-tab";
import { TenderDataTab } from "@/components/tender/tender-data-tab";
import { NewTenderTab } from "@/components/tender/new-tender-tab";
import { SavedTendersTab } from "@/components/tender/saved-tenders-tab";
import { AwardedTab } from "@/components/tender/awarded-tab";
import { TenderParserTab } from "@/components/tender/tender-parser-tab";
import { GemKeywordsTab } from "@/components/tender/gem-keywords-tab";
import { GemLeadsTab } from "@/components/tender/gem-leads-tab";
import { useTenderOverview } from "@/hooks/use-tender";
import { MetricCard } from "@/components/dashboard/metric-card";
import { HeroStackCard } from "@/components/dashboard/hero-stack-card";
import { Reveal } from "@/components/motion/stagger";
import { Target, TrendingUp, FileCheck } from "lucide-react";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { fullNameTitleCase } from "@/components/dashboard/desk-page-header";

// Port of web/src/pages/Tender.tsx — Desk2's primary domain page, now
// also readable (not writable) by desk1 per the final access matrix,
// urgent fix 2026-12-03 (Bug 2: desk1's sidebar "Awarded" link used to
// land on /unavailable because this page's own RequireRole did not
// include desk1 even though the sidebar's own role list did). Backend
// read gate is `deskReaders` (md,desk2,desk1) on tender.routes.ts;
// TENDER_ROLES here matches it exactly (see lib/domain/roles.ts /
// tests/role-permissions.test.ts / tests/role-permissions-contract.test.ts).
function TenderContent() {
  // Read-only users (desk1/Lijo per the final matrix) get the whole page
  // minus every write-only surface: creating/editing a tender entry,
  // the PDF parser, and GeM leads/keywords all have no desk1 UI path at
  // all — hiding the TAB, not just a button inside it, since there is
  // nothing read-only to show on any of those four.
  const role = useAuthStore((s) => s.user?.role);
  const canWrite = TENDER_WRITE_ROLES.includes(role as Role);

  // MASTER TASK v2, Part A.3 — TopBar now renders the real greeting +
  // role + AI search + bell + avatar header row itself (greeting=true);
  // this page no longer renders its own duplicate DeskPageHeader.
  usePageHeader("Tender", "Tender pipeline, PO status, and value breakdown", true);
  // Same queryKey/cache TenderOverviewTab's own useTenderOverview() call
  // already uses (hooks/use-tender.ts) — TanStack Query dedupes this to
  // one real request, never a second fetch, so the new header section
  // below and the existing Overview tab always show the identical figures.
  const overview = useTenderOverview();
  const topTenderClient = overview.data?.top_clients?.[0];
  const pendingTenders = overview.data ? Math.max(0, overview.data.total_tenders - overview.data.po_received) : 0;
  const attentionItems: AttentionItem[] = overview.data
    ? [
        {
          id: "po-conversion",
          severity: pendingTenders > 0 ? "medium" : "low",
          text: `${overview.data.po_received} of ${formatNumber(overview.data.total_tenders)} tenders have converted to a received PO (${overview.data.win_rate}%), with ${formatNumber(pendingTenders)} still pending/undecided.`,
          actionLabel: "Review",
          href: "/tender",
        },
      ]
    : [];

  return (
    // UI-match pass (app-wide rollout, batch 2) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; tab wiring and data/logic below are untouched.
    // Visual review pass — dashboard-canvas (app/globals.css), not
    // bg-background (a leftover lavender from a different, older scope);
    // no padding/rounding on this div — <main> already provides it, and
    // adding a second rounded/padded wrapper read as a card nested inside
    // a bigger card.
    <div className="ai-workspace dashboard-canvas">
      <div className="mb-8 space-y-8">
        {overview.data && (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <Reveal index={0}>
                <MetricCard
                  label="Total Value"
                  value={overview.data.total_value}
                  numericValue={overview.data.total_value}
                  formatValue={formatCompactInr}
                  icon={Target}
                  highlight
                />
              </Reveal>
              <Reveal index={1}>
                <MetricCard
                  label="Total Tenders"
                  value={overview.data.total_tenders}
                  numericValue={overview.data.total_tenders}
                  formatValue={formatNumber}
                  icon={FileCheck}
                  hint={`${overview.data.po_received} PO received`}
                />
              </Reveal>
              <Reveal index={2}>
                {/* Visual review pass — the real underlying figure here is
                    po_received ÷ total_tenders (utils/tender_loader.py::
                    get_tender_summary()), i.e. of every tender submitted,
                    what share ended in a received PO — it does NOT
                    distinguish "lost" from merely still-undecided/not-yet-
                    processed, because no "Lost" status exists anywhere in
                    the real po_status data (confirmed against the live
                    data: only "Not Processed"/"Processed"/"Order Received"
                    variants, no rejection/loss category). Calling that a
                    "Win Rate" implied a competitive loss rate that isn't
                    actually being measured; "PO Conversion" names the
                    real calculation honestly, and a low value here isn't
                    necessarily bad news (it may just mean most tenders
                    are still undecided) — so this never uses danger red,
                    only a neutral tone. The pending count is now shown
                    directly as its own hint so that distinction is
                    visible, not implied by a red number.
                */}
                <MetricCard
                  label="PO Conversion"
                  value={`${overview.data.win_rate}%`}
                  icon={TrendingUp}
                  hint={`${Math.max(0, overview.data.total_tenders - overview.data.po_received)} pending/undecided`}
                />
              </Reveal>
            </div>

            <Reveal index={3}>
              <Card>
                <CardContent className="p-5">
                  <HeroStackCard
                    eyebrow="Top client by tender value"
                    title={topTenderClient ? fullNameTitleCase(topTenderClient.client) : overview.data.top_client ? fullNameTitleCase(overview.data.top_client) : null}
                    value={topTenderClient ? formatCompactInr(topTenderClient.value) : undefined}
                    moreLabel={overview.data.top_clients.length > 1 ? `+${overview.data.top_clients.length - 1} more in Top Clients` : null}
                    href="/tender"
                    hrefLabel="Open full tender pipeline"
                    emptyTitle="No tender client value yet"
                    emptyDescription="Tender data has no client-level value to show."
                  />
                </CardContent>
              </Card>
            </Reveal>

            {/* MASTER TASK v2, Part C — same real "needs attention" visual
                language as /dashboard, built from this page's own
                already-computed PO-conversion insight. */}
            <Reveal index={4}>
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Needs attention</CardTitle>
                  {/* Live-review fix — was "Real, computed from the tender
                      pipeline" (developer-facing wording); a plain,
                      concrete number says the same thing honestly. */}
                  <CardDescription>
                    {overview.data.po_received} of {formatNumber(overview.data.total_tenders)} tenders converted to PO ({overview.data.win_rate}%) ·{" "}
                    {formatNumber(pendingTenders)} pending
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <AttentionList items={sortByUrgency(attentionItems)} />
                </CardContent>
              </Card>
            </Reveal>
          </>
        )}
      </div>

      <Tabs defaultValue="overview">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="data">Data</TabsTrigger>
          {canWrite && <TabsTrigger value="new">New Tender</TabsTrigger>}
          {canWrite && <TabsTrigger value="parser">Parse Tender PDF</TabsTrigger>}
          {canWrite && <TabsTrigger value="gem-leads">GeM Leads</TabsTrigger>}
          {canWrite && <TabsTrigger value="gem-keywords">GeM Keywords</TabsTrigger>}
          <TabsTrigger value="saved">Saved Tenders</TabsTrigger>
          <TabsTrigger value="awarded">Awarded</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <TenderOverviewTab />
        </TabsContent>
        <TabsContent value="data">
          <TenderDataTab />
        </TabsContent>
        {/* These four are write-only surfaces with no read-only view of
            their own (there is nothing to "look at" in a parser upload or
            a new-tender form) — hidden entirely for a read-only role
            rather than rendered disabled, same as the sidebar/tab pattern
            Awarded already used for its own "Add Awarded" sub-tab. */}
        {canWrite && (
          <TabsContent value="new">
            <NewTenderTab />
          </TabsContent>
        )}
        {/* MASTER TASK v4, Phase 4 — Tender Parser */}
        {canWrite && (
          <TabsContent value="parser">
            <TenderParserTab />
          </TabsContent>
        )}
        {/* MASTER TASK v4, Phase 5 — GeM Chrome Extension */}
        {canWrite && (
          <TabsContent value="gem-leads">
            <GemLeadsTab />
          </TabsContent>
        )}
        {canWrite && (
          <TabsContent value="gem-keywords">
            <GemKeywordsTab />
          </TabsContent>
        )}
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
