"use client";
import { IndianRupee, Users, Receipt } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { SALES_ROLES } from "@/lib/domain/roles";
import { useSalesOverview, useSalesYears } from "@/hooks/use-sales";
import { SalesCharts } from "@/components/sales/sales-charts";
import { MetricCard } from "@/components/dashboard/metric-card";
import { HeroStackCard } from "@/components/dashboard/hero-stack-card";
import { Reveal } from "@/components/motion/stagger";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { AttentionList, sortByUrgency, type AttentionItem } from "@/components/dashboard/attention-list";
import { MiniSparkline } from "@/components/dashboard/mini-sparkline";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { fullNameTitleCase } from "@/components/dashboard/desk-page-header";
import { PeriodSelector } from "@/components/shared/period-selector";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";
import { usePeriodSelection } from "@/stores/period-store";

// Port of web/src/pages/Sales.tsx — Desk1's primary domain page. Backend
// gate is requireRole("md","desk1") (server/src/routes/sales.routes.ts).
function SalesContent() {
  // MASTER TASK v2, Part A.3 — TopBar now renders the real greeting +
  // role + AI search + bell + avatar header row itself (greeting=true);
  // this page no longer renders its own duplicate DeskPageHeader.
  usePageHeader("Sales", "Revenue, clients, and product performance", true);
  const years = useSalesYears();
  // Added 2026-12-04 (global period selector) — replaces the old local
  // yearOverride useState with the shared period store's fiscal year, so
  // this page's choice is remembered and consistent with every other
  // Tally-data page. getSalesOverview(year) only ever had FY granularity
  // (no month-level endpoint exists here) — a month/custom quick pick
  // still resolves to its own containing FY, same documented limitation
  // as the dashboard's own KPI tiles.
  const period = usePeriodSelection();
  const year = years.data?.years.includes(period.fiscalYear)
    ? period.fiscalYear
    : (years.data?.years[years.data.years.length - 1] ?? "");

  const overview = useSalesOverview(year);
  const data = overview.data;
  const topClient = data?.top_clients?.[0];
  // Real, computed-from-already-fetched-data concentration figure — never
  // a fabricated insight. Null when there isn't enough real data to say
  // anything (no top client, or zero total revenue).
  const topClientSharePct = data && topClient && data.total_revenue > 0 ? (topClient.revenue / data.total_revenue) * 100 : null;
  // MASTER TASK v2, Part C — real monthly revenue (already fetched, no
  // extra request) for the Total Revenue tile's mini-chart.
  const monthlyRevenue = (data?.monthly ?? []).map((m) => m.revenue);

  const attentionItems: AttentionItem[] = data
    ? [
        {
          id: "client-concentration",
          severity: topClientSharePct !== null && topClientSharePct >= 30 ? "medium" : "low",
          text:
            topClientSharePct === null
              ? "Not enough client-level revenue data yet to compute a concentration insight."
              : topClientSharePct >= 30
                ? `${fullNameTitleCase(topClient!.client)} accounts for ${topClientSharePct.toFixed(0)}% of this year's revenue — a concentrated client base worth monitoring.`
                : `No single client dominates this year's revenue — the largest, ${fullNameTitleCase(topClient!.client)}, accounts for ${topClientSharePct.toFixed(0)}%.`,
          actionLabel: "Review",
          href: "/sales-intelligence",
        },
      ]
    : [];

  return (
    // Master task Part 2 — same reusable header/KPI/hero-stack/AI-insight
    // pattern app/(dashboard)/dashboard/page.tsx established, additive
    // above the existing year selector + SalesCharts (both untouched
    // below — same hooks, same role gate, same `.ai-workspace` token
    // scope). Visual review pass — `dashboard-canvas` (app/globals.css),
    // not `bg-background`: .ai-workspace's own --background is a lavender
    // left over from an older, different scope (Command Deck's chat
    // panel) — the reference's actual page canvas is a warm off-white,
    // exposed as this separate opt-in token precisely so fixing it here
    // doesn't silently re-tint the other ~45 routes still on the old
    // scope. No padding/rounding on this div itself either — <main>
    // (app/(dashboard)/layout.tsx) already provides the page's real
    // padding; wrapping that in a second, rounded, padded "panel" read as
    // a card nested inside a bigger card, which the reference never has.
    <div className="ai-workspace dashboard-canvas">
      <div className="space-y-8">
        {data && (
          <>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <Reveal index={0}>
                <MetricCard
                  label="Total Revenue"
                  value={data.total_revenue}
                  numericValue={data.total_revenue}
                  formatValue={formatCompactInr}
                  icon={IndianRupee}
                  highlight
                  chart={monthlyRevenue.length >= 2 ? <MiniSparkline data={monthlyRevenue} color="#fff" /> : undefined}
                />
              </Reveal>
              <Reveal index={1}>
                <MetricCard label="Total Clients" value={data.total_clients} numericValue={data.total_clients} formatValue={formatNumber} icon={Users} />
              </Reveal>
              <Reveal index={2}>
                <MetricCard
                  label="Transactions"
                  value={data.total_transactions}
                  numericValue={data.total_transactions}
                  formatValue={formatNumber}
                  icon={Receipt}
                  tone="warning"
                />
              </Reveal>
            </div>

            <Reveal index={3}>
              <Card>
                <CardContent className="p-5">
                  <HeroStackCard
                    eyebrow="Top customer by revenue"
                    title={topClient ? fullNameTitleCase(topClient.client) : null}
                    value={topClient ? formatCompactInr(topClient.revenue) : undefined}
                    moreLabel={data.top_clients.length > 1 ? `+${data.top_clients.length - 1} more in Top Clients` : null}
                    href="/sales-intelligence"
                    hrefLabel="Open Sales Intelligence"
                    emptyTitle="No client revenue yet"
                    emptyDescription="Sales data for this year has no client-level revenue to show."
                  />
                </CardContent>
              </Card>
            </Reveal>
          </>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <PeriodSelector />
          <DataFreshnessBadge />
        </div>

        {(years.isLoading || overview.isLoading) && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <CardSkeleton key={i} />
            ))}
          </div>
        )}
        {(years.isError || overview.isError) && (
          <ErrorState description="Could not load the sales overview." onRetry={() => (years.isError ? years.refetch() : overview.refetch())} />
        )}
        {data && (
          <>
            <SalesCharts data={data} />

            {/* MASTER TASK v2, Part C — same real "needs attention" visual
                language as /dashboard, built from this page's own
                already-computed concentration insight (unchanged logic,
                just reshaped into an AttentionItem). */}
            <Reveal index={4}>
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Needs attention</CardTitle>
                  {/* Live-review fix — was "Real, computed from this
                      year's sales data" (developer-facing wording); a
                      plain, concrete number says the same thing honestly. */}
                  <CardDescription>
                    {topClientSharePct !== null
                      ? `${fullNameTitleCase(topClient!.client)} is ${topClientSharePct.toFixed(0)}% of this year's revenue`
                      : "No client-level revenue yet this year"}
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
    </div>
  );
}

export default function SalesPage() {
  return (
    <RequireRole allow={SALES_ROLES}>
      <SalesContent />
    </RequireRole>
  );
}
