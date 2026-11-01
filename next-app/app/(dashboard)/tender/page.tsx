"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { TENDER_ROLES } from "@/lib/domain/roles";
import { TenderOverviewTab } from "@/components/tender/tender-overview-tab";
import { TenderDataTab } from "@/components/tender/tender-data-tab";
import { NewTenderTab } from "@/components/tender/new-tender-tab";
import { SavedTendersTab } from "@/components/tender/saved-tenders-tab";
import { AwardedTab } from "@/components/tender/awarded-tab";
import { useTenderOverview } from "@/hooks/use-tender";
import { DeskPageHeader } from "@/components/dashboard/desk-page-header";
import { MetricCard } from "@/components/dashboard/metric-card";
import { HeroStackCard } from "@/components/dashboard/hero-stack-card";
import { Reveal } from "@/components/motion/stagger";
import { AiOrb } from "@/components/voice/ai-orb";
import { Target, TrendingUp, FileCheck } from "lucide-react";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/Tender.tsx — Desk2's primary domain page. Backend
// gate is requireRole("md","desk2") on every /api/tender/* route
// (server/src/routes/tender.routes.ts); TENDER_ROLES here matches it
// exactly (see lib/domain/roles.ts / tests/role-permissions.test.ts).
function TenderContent() {
  // Visual review pass — `minimal` (3rd arg, true): this page already
  // renders DeskPageHeader below, so TopBar's own title/subtitle/search/
  // bell would be a duplicate.
  usePageHeader("Tender", "Tender pipeline, PO status, and value breakdown", true);
  // Same queryKey/cache TenderOverviewTab's own useTenderOverview() call
  // already uses (hooks/use-tender.ts) — TanStack Query dedupes this to
  // one real request, never a second fetch, so the new header section
  // below and the existing Overview tab always show the identical figures.
  const overview = useTenderOverview();
  const topTenderClient = overview.data?.top_clients?.[0];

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
        <DeskPageHeader title="Tender" subtitle="Tender pipeline, PO status, and value breakdown" />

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
                    title={topTenderClient?.client ?? overview.data.top_client ?? null}
                    value={topTenderClient ? formatCompactInr(topTenderClient.value) : undefined}
                    moreLabel={overview.data.top_clients.length > 1 ? `+${overview.data.top_clients.length - 1} more in Top Clients` : null}
                    href="/tender"
                    hrefLabel="Open full tender pipeline"
                    emptyTitle="No tender client value yet"
                    emptyDescription="Real tender data has no client-level value to show."
                  />
                </CardContent>
              </Card>
            </Reveal>

            <Reveal index={4}>
              <Card>
                <CardContent className="flex flex-wrap items-center gap-4 p-5">
                  <AiOrb state="stopped" size="sm" />
                  <div className="min-w-[220px] flex-1">
                    <p className="text-sm font-semibold text-foreground">AI insight</p>
                    <p className="mt-0.5 text-sm text-muted-foreground">
                      {(() => {
                        const pending = Math.max(0, overview.data.total_tenders - overview.data.po_received);
                        return `${overview.data.po_received} of ${formatNumber(overview.data.total_tenders)} real tenders have converted to a received PO (${overview.data.win_rate}%), with ${formatNumber(pending)} still pending/undecided.`;
                      })()}
                    </p>
                  </div>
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
