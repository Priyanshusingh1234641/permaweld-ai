"use client";
import Link from "next/link";
import { IndianRupee, Landmark, Percent, ClipboardList, ArrowRight, Boxes } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useOverview, useOverviewHistory, useOverviewYears } from "@/hooks/use-overview";
import { useAutomationStatus } from "@/hooks/use-automation-status";
import { useApprovals } from "@/hooks/use-approvals";
import { useSavedTenders } from "@/hooks/use-tender";
import { useOutstandingIntelligence } from "@/hooks/use-outstanding-intelligence";
import { useStockIntelligence } from "@/hooks/use-stock-intelligence";
import { useStockSummary } from "@/hooks/use-stock";
import { useSnapshotHistory } from "@/hooks/use-daily-snapshot";
import { usePl } from "@/hooks/use-accounts";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { MiniSparkline } from "@/components/dashboard/mini-sparkline";
import { MiniBars, MiniRing } from "@/components/dashboard/kpi-mini-charts";
import { RevenueTrendChart } from "@/components/charts/revenue-trend-chart";
import { Badge, StockFreshnessBadge } from "@/components/ui/badge";
import { formatCompactInr, formatLongDate, daysSince } from "@/lib/utils/format";
import { Reveal } from "@/components/motion/stagger";
import { TenderStackCard } from "@/components/dashboard/tender-stack-card";
import { AttentionList, sortByUrgency, type AttentionItem } from "@/components/dashboard/attention-list";
import { fullNameTitleCase } from "@/components/dashboard/desk-page-header";
import { TallyDataAsOfBadge } from "@/components/shared/tally-data-as-of-badge";
import { PeriodSelector } from "@/components/shared/period-selector";
import { DataFreshnessBadge } from "@/components/shared/data-freshness-badge";
import { usePeriodSelection } from "@/stores/period-store";
import { SarvamCreditBanner } from "@/components/dashboard/sarvam-credit-banner";

export function DashboardContent() {
  const years = useOverviewYears();
  // Added 2026-12-04 (global period selector) — the KPI tiles below now
  // follow the shared period store's fiscal year (default "This FY" =
  // the current FY, same as the old "latest year" default), instead of
  // always pinning to whichever year happened to sync most recently.
  // getOverview(year) only ever had FY granularity to begin with (no
  // month-level breakdown exists in this API) — a month/custom quick
  // pick here still resolves to its own containing FY via
  // getSelection().fiscalYear, so the tiles always show SOME real,
  // period-selector-driven year rather than silently ignoring the
  // control.
  const period = usePeriodSelection();
  const selectedYear = years.data?.years.includes(period.fiscalYear)
    ? period.fiscalYear
    : years.data?.years[years.data.years.length - 1];
  // MASTER TASK v2, Part A.3/B — TopBar (components/layout/topbar.tsx) now
  // renders the real "{greeting}, {firstName}" + role + "FY <year>" header
  // row itself (greeting=true), including the AI search + bell + avatar —
  // this page no longer renders its own duplicate copy of that row below.
  usePageHeader("Dashboard", selectedYear ? `FY ${selectedYear}` : undefined, true);
  const overview = useOverview(selectedYear);
  const history = useOverviewHistory(years.data?.years ?? []);
  const automation = useAutomationStatus();
  const approvals = useApprovals("pending");
  const tenders = useSavedTenders();
  const outstandingIntel = useOutstandingIntelligence();
  const stockIntel = useStockIntelligence();
  // MASTER TASK v3, Stock Manager Excel ingestion STEP 2 — just the
  // freshness badge for the Low Stock card below; shares its cache with
  // /stock's own useStockSummary() call (same queryKey), so this adds no
  // extra network traffic when both are mounted.
  const stockSummary = useStockSummary();
  const snapshotHistory = useSnapshotHistory();
  // MASTER TASK v3, Item 7 (2026-11-10) — net profit appears on the MD
  // dashboard ONLY once the current period's P&L is accountant-confirmed
  // (reference/pnl_confirmation.json) — never while provisional. The
  // /pnl page itself always shows it, labeled Provisional or Final.
  const pl = usePl();
  const confirmedNetProfit = pl.data?.status === "ACCOUNTANT_CONFIRMED" ? pl.data : null;

  if (years.isLoading || overview.isLoading) {
    return (
      <div className="dashboard-canvas ai-workspace">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <CardSkeleton key={i} variant="shimmer" />
          ))}
        </div>
      </div>
    );
  }

  if (overview.isError || !overview.data) {
    return (
      <div className="dashboard-canvas ai-workspace">
        <ErrorState description="Could not load business overview from the backend." onRetry={() => overview.refetch()} />
      </div>
    );
  }

  const kpi = overview.data;
  const criticalAndHigh = (approvals.data?.approvals ?? []).filter(
    (a) => a.context.risk_level === "critical" || a.context.risk_level === "high"
  );
  const collectionRate =
    kpi.total_billed > 0 && kpi.total_collected > 0 ? Math.min(100, (kpi.total_collected / kpi.total_billed) * 100) : null;
  const topOutstandingCustomers = [...(outstandingIntel.data?.customers ?? [])]
    .sort((a, b) => b.total_outstanding - a.total_outstanding)
    .slice(0, 5);
  const overdueCustomers = (outstandingIntel.data?.customers ?? []).filter((c) => c.is_overdue && (c.overdue_days ?? 0) >= 30);
  const lowStockProducts = (stockIntel.data?.products ?? [])
    .filter((p) => p.stock_status === "LOW STOCK" || p.stock_status === "CRITICAL STOCK")
    .slice(0, 5);

  // MASTER TASK v2, Part B — real per-year revenue, chronological, for the
  // Revenue tile's trend line (same data source RevenueTrendChart below
  // already uses — never a second, divergent figure).
  const revenueSeries = (years.data?.years ?? []).map((_, i) => history[i]?.data?.total_revenue).filter((v): v is number => typeof v === "number");

  // Real per-captured-day outstanding totals (historical-intelligence
  // snapshots) — only real-quality points, oldest first; omitted entirely
  // (MiniSparkline itself no-ops below 2 points) rather than ever
  // fabricating a trend.
  const outstandingSeries = (snapshotHistory.data?.snapshots ?? [])
    .filter((s) => s.outstanding.data_quality === "real" && typeof s.outstanding.total_outstanding === "number")
    .map((s) => s.outstanding.total_outstanding as number);

  // Real distribution of the top pending-tender values (not a time series —
  // rendered as bars, not a connected line, so it never implies a trend
  // that doesn't exist).
  const tenderValueSeries = [...(tenders.data?.rows ?? [])]
    .map((t) => t.tender_value)
    .filter((v): v is number => typeof v === "number" && v > 0)
    .sort((a, b) => b - a)
    .slice(0, 6)
    .reverse();

  // MASTER TASK v2, Part B — "Sales data last updated <date>" note: real
  // field from the most recent real daily snapshot, never a guess. Only
  // shown when that real date is >30 days old.
  const latestRealSalesSnapshot = (snapshotHistory.data?.snapshots ?? [])
    .filter((s) => s.sales.data_quality === "real" && s.sales.most_recent_recorded_date)
    .sort((a, b) => (a.sales.most_recent_recorded_date! < b.sales.most_recent_recorded_date! ? 1 : -1))[0];
  const staleSalesDate = latestRealSalesSnapshot?.sales.most_recent_recorded_date;
  const staleSalesDays = daysSince(staleSalesDate);
  const showStaleSalesNote = staleSalesDays !== null && staleSalesDays > 30;

  // MASTER TASK v2, Part B — "Needs attention today": merges alerts,
  // pending approvals, and automation failures into ONE real, ranked list
  // (max 5 — AttentionList itself also caps, this trims the candidate
  // pool first so sortByUrgency has a reasonable set to rank). Every item
  // sources from data this page already fetches — nothing is invented,
  // and nothing here duplicates a figure the KPI tiles above already show
  // on its own (this is action-shaped, not a second copy of a number).
  const attentionItems: AttentionItem[] = [
    ...criticalAndHigh.slice(0, 3).map((a) => ({
      id: `approval-${a.approval_id}`,
      severity: a.context.risk_level as AttentionItem["severity"],
      text: a.context.recommended_action,
      actionLabel: "Review",
      href: `/approvals/${a.approval_id}`,
    })),
    ...(overdueCustomers.length > 0
      ? [
          {
            id: "overdue-30",
            severity: "high" as const,
            text: `${overdueCustomers.length} invoice${overdueCustomers.length === 1 ? "" : "s"} overdue 30+ days`,
            detail: `${formatCompactInr(overdueCustomers.reduce((sum, c) => sum + c.total_outstanding, 0))} · ${overdueCustomers
              .slice(0, 2)
              .map((c) => c.client)
              .join(", ")}${overdueCustomers.length > 2 ? ` +${overdueCustomers.length - 2}` : ""}`,
            actionLabel: "Open",
            href: "/outstanding",
          },
        ]
      : []),
    ...(automation.data && automation.data.recent_failures.length > 0
      ? [
          {
            id: "automation-failures",
            severity: "medium" as const,
            text: `${automation.data.recent_failures.length} recent automation failure${automation.data.recent_failures.length === 1 ? "" : "s"}`,
            actionLabel: "Fix",
            href: "/automation",
          },
        ]
      : []),
    ...(lowStockProducts.length > 0
      ? [
          {
            id: "low-stock",
            severity: lowStockProducts.some((p) => p.stock_status === "CRITICAL STOCK") ? ("high" as const) : ("medium" as const),
            text: `${lowStockProducts.length} product${lowStockProducts.length === 1 ? "" : "s"} low or critical on stock`,
            actionLabel: "Review",
            href: "/stock-intelligence",
          },
        ]
      : []),
    ...(showStaleSalesNote
      ? [
          {
            id: "stale-sales",
            severity: "low" as const,
            text: `Sales data is ${staleSalesDays} days old`,
            detail: "Update the sales workbook to keep figures current.",
            actionLabel: "Fix",
            href: "/data-entry",
          },
        ]
      : []),
  ];

  return (
    // MASTER TASK v2, Part B — the docked JARVIS panel's own gutter is now
    // reserved by the shared layout's <main> itself (see
    // components/layout/dashboard-main.tsx), not this page — so every
    // route gets the same correct reflow, not just this one.
    <div className="dashboard-canvas ai-workspace">
      <div className="space-y-6">
        {/* Owner request, 2026-12-14 — above everything else, because a
            dead voice engine is an operational fact the owner acts on,
            not a figure to read. Renders nothing unless credits are low
            or gone. */}
        <SarvamCreditBanner />
        {/* Added 2026-12-04 — global period selector + freshness badge.
            Below the TopBar's own greeting row, above the KPI tiles. */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <PeriodSelector />
          <DataFreshnessBadge />
        </div>

        {/* Row 2 — exactly 4 KPI tiles, each with a real mini-chart where
            real history exists. */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Reveal index={0}>
            <MetricCard
              label="Revenue"
              value={kpi.total_revenue}
              numericValue={kpi.total_revenue}
              formatValue={formatCompactInr}
              highlight
              hint={showStaleSalesNote ? `Sales data last updated ${formatLongDate(staleSalesDate!)}` : `Fiscal year ${kpi.year}`}
              chart={revenueSeries.length >= 2 ? <MiniSparkline data={revenueSeries} color="#fff" /> : <IndianRupee className="size-4 text-white/75" />}
            />
          </Reveal>
          <Reveal index={1}>
            <MetricCard
              label="Outstanding"
              value={kpi.total_outstanding}
              numericValue={kpi.total_outstanding}
              formatValue={formatCompactInr}
              tone="warning"
              hint={overdueCustomers.length > 0 ? `${overdueCustomers.length} overdue 30+ days` : "No overdue 30+ day invoices"}
              chart={outstandingSeries.length >= 2 ? <MiniBars values={outstandingSeries} /> : <Landmark className="size-4 text-muted-foreground" />}
            />
          </Reveal>
          <Reveal index={2}>
            <MetricCard
              label="Collection rate"
              value={collectionRate === null ? null : `${collectionRate.toFixed(0)}%`}
              hint={collectionRate === null ? "Not enough billing data yet" : `${formatCompactInr(kpi.total_collected)} of ${formatCompactInr(kpi.total_billed)} billed`}
              chart={collectionRate === null ? <Percent className="size-4 text-muted-foreground" /> : <MiniRing pct={collectionRate} />}
            />
          </Reveal>
          <Reveal index={3}>
            <MetricCard
              label="Pending tender value"
              value={kpi.tender_value}
              numericValue={kpi.tender_value}
              formatValue={formatCompactInr}
              hint={`${kpi.total_tenders} pending · ${kpi.po_received} PO received`}
              chart={tenderValueSeries.length >= 2 ? <MiniBars values={tenderValueSeries} /> : <ClipboardList className="size-4 text-muted-foreground" />}
            />
          </Reveal>
          {confirmedNetProfit && (
            <Reveal index={4}>
              <MetricCard
                label="Net Profit"
                value={confirmedNetProfit.net_profit}
                numericValue={confirmedNetProfit.net_profit}
                formatValue={formatCompactInr}
                tone={confirmedNetProfit.net_profit >= 0 ? "success" : "danger"}
                hint={`${confirmedNetProfit.np_margin.toFixed(1)}% net margin · ${confirmedNetProfit.period} accountant-confirmed`}
              />
            </Reveal>
          )}
        </div>

        {/* Row 3 — Revenue trend (2/3) + Needs attention today (1/3). */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Reveal index={4} className="lg:col-span-2">
            <Card className="h-full">
              <CardHeader>
                <CardTitle>Revenue trend</CardTitle>
                {/* Live-review fix — was "Real per-year totals from the
                    Overview API — not a fabricated trend" (developer-
                    facing data-provenance wording); the plain business
                    meaning instead. */}
                <CardDescription>Year-over-year revenue.</CardDescription>
              </CardHeader>
              <CardContent>
                <RevenueTrendChart data={(years.data?.years ?? []).map((year, i) => ({ year, overview: history[i]?.data ?? null }))} />
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={5}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle className="text-sm">Needs attention today</CardTitle>
                {/* Live-review fix — was "Merged alerts, approvals, and
                    automation — real, ranked by urgency" (developer-
                    facing wording); a plain, concrete count says the
                    same thing honestly. */}
                <CardDescription>
                  {attentionItems.length === 0
                    ? "Nothing needs attention right now"
                    : `${attentionItems.length} item${attentionItems.length === 1 ? "" : "s"}, ranked by urgency`}
                </CardDescription>
              </CardHeader>
              <CardContent>
                <AttentionList items={sortByUrgency(attentionItems)} />
              </CardContent>
            </Card>
          </Reveal>
        </div>

        {/* Row 4 — 3D Tender stack | Top 5 outstanding | Low stock, each
            with a real "View all ->" link. */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Reveal index={6}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle className="text-sm">Top pending tender</CardTitle>
                {/* Live-review fix — was "From the real saved-tenders
                    store" (developer-facing wording). */}
                <CardDescription>Highest-value tender still pending.</CardDescription>
              </CardHeader>
              <CardContent>
                {tenders.isLoading && <CardSkeleton variant="shimmer" />}
                {tenders.isError && <ErrorState description="Could not load tenders." onRetry={() => tenders.refetch()} />}
                {tenders.data && <TenderStackCard tenders={tenders.data.rows} />}
                <Link href="/tender" className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  View all tenders <ArrowRight className="size-3" />
                </Link>
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={7}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle className="text-sm">Top outstanding customers</CardTitle>
                {/* Live-review fix — was "By real collection-priority
                    value" (developer-facing wording). */}
                <CardDescription>Highest collection priority.</CardDescription>
                {/* MASTER TASK v3 — multi-company fix. Only renders once
                    outstanding is genuinely Tally-sourced (tally_data_as_of
                    is null otherwise) — never shown for the Excel path. */}
                {outstandingIntel.data?.tally_data_as_of && (
                  <TallyDataAsOfBadge asOf={outstandingIntel.data.tally_data_as_of} className="mt-1 block text-xs text-muted-foreground" />
                )}
              </CardHeader>
              <CardContent>
                {outstandingIntel.isLoading && <CardSkeleton variant="shimmer" />}
                {outstandingIntel.isError && (
                  <p className="text-sm italic text-muted-foreground">Outstanding intelligence not available for this role.</p>
                )}
                {outstandingIntel.data && topOutstandingCustomers.length === 0 && (
                  <p className="text-sm text-muted-foreground">No outstanding customers right now.</p>
                )}
                {/* Live-review fix — real customer names (title-cased,
                    not the raw ALL CAPS Tally record) wrap to 2 lines
                    instead of being cut off mid-word by `truncate`. */}
                <ul className="space-y-2.5">
                  {topOutstandingCustomers.map((c) => (
                    <li key={c.client} className="flex items-start justify-between gap-2 text-sm">
                      <span className="line-clamp-2 min-w-0 flex-1 text-foreground">{fullNameTitleCase(c.client)}</span>
                      <span className="shrink-0 font-medium tabular-nums text-foreground">{formatCompactInr(c.total_outstanding)}</span>
                    </li>
                  ))}
                </ul>
                <Link href="/outstanding" className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  View all <ArrowRight className="size-3" />
                </Link>
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={8}>
            <Card className="h-full">
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-sm">Low stock</CardTitle>
                  {stockSummary.data?.quantity_freshness && (
                    <StockFreshnessBadge
                      status={stockSummary.data.quantity_freshness.status}
                      label={stockSummary.data.quantity_freshness.label}
                    />
                  )}
                </div>
                {/* Live-review fix — was "Real product-level stock
                    status" (developer-facing wording). */}
                <CardDescription>Products running low or critical.</CardDescription>
              </CardHeader>
              <CardContent>
                {stockIntel.isLoading && <CardSkeleton variant="shimmer" />}
                {stockIntel.isError && <p className="text-sm italic text-muted-foreground">Stock intelligence not available for this role.</p>}
                {stockIntel.data && lowStockProducts.length === 0 && (
                  <p className="text-sm text-muted-foreground">No products are low or critical right now.</p>
                )}
                <ul className="space-y-2.5">
                  {/* Live-review fix — the same product name can
                      legitimately repeat here (distinct pack-size SKUs
                      both low/critical at once — see
                      product-stock-table.tsx's own comment for the
                      confirmed real root cause); keying by product name
                      alone risked React's duplicate-key warning, and
                      without the pack size shown, two "Magna 405" rows
                      would also be indistinguishable to the user. */}
                  {lowStockProducts.map((p, i) => (
                    <li key={`${p.product}-${p.category ?? ""}-${p.unit ?? ""}-${i}`} className="flex items-center justify-between gap-2 text-sm">
                      <span className="flex min-w-0 items-center gap-1.5 truncate text-foreground">
                        <Boxes className="size-3.5 shrink-0 text-muted-foreground" />
                        {p.product}
                        {p.unit && <span className="shrink-0 text-xs text-muted-foreground">({p.unit})</span>}
                      </span>
                      <Badge variant={p.stock_status === "CRITICAL STOCK" ? "danger" : "warning"}>{p.stock_status}</Badge>
                    </li>
                  ))}
                </ul>
                <Link href="/stock-intelligence" className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  View all <ArrowRight className="size-3" />
                </Link>
              </CardContent>
            </Card>
          </Reveal>
        </div>
      </div>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <RequireRole allow={["md"]}>
      <DashboardContent />
    </RequireRole>
  );
}
