"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  IndianRupee,
  Users,
  PackageX,
  Receipt,
  Landmark,
  ArrowRight,
  ShieldCheck,
  Activity,
  Search,
  Bell,
  Boxes,
  Truck,
} from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useOverview, useOverviewHistory, useOverviewYears } from "@/hooks/use-overview";
import { useAutomationStatus } from "@/hooks/use-automation-status";
import { useApprovals } from "@/hooks/use-approvals";
import { useSavedTenders } from "@/hooks/use-tender";
import { useOutstandingIntelligence } from "@/hooks/use-outstanding-intelligence";
import { useStockIntelligence } from "@/hooks/use-stock-intelligence";
import { useDispatchLog } from "@/hooks/use-stock";
import { useAuthStore } from "@/stores/auth-store";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { RevenueTrendChart } from "@/components/charts/revenue-trend-chart";
import { HealthBadge, RiskBadge, Badge } from "@/components/ui/badge";
import { formatCompactInr, formatNumber, formatRelativeTime } from "@/lib/utils/format";
import { FailureList } from "@/components/automation/failure-list";
import { DailyBusinessIntelligenceCard } from "@/components/dashboard/daily-business-intelligence";
import { Button } from "@/components/ui/button";
import { Reveal } from "@/components/motion/stagger";
import { AnimatedGauge } from "@/components/motion/animated-gauge";
import { TenderStackCard } from "@/components/dashboard/tender-stack-card";
import { AiOrb } from "@/components/voice/ai-orb";
import { firstNameTitleCase, ROLE_LABEL } from "@/components/dashboard/desk-page-header";

function greeting(): string {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

// Dashboard 3D/motion redesign — reference: reference/tally-ai-dashboard.html's
// top search bar, which submits straight to the chat brain. Here it
// navigates to Command Deck (the real JARVIS hub) with the typed question
// as a query param; BusinessAiChatPanel's own existing initialQuestion
// prop (see that component) auto-asks it through the SAME real
// askBusinessAi() path a manually-typed question already uses — never a
// second AI entry point.
function AskSearchBar() {
  const router = useRouter();
  const [q, setQ] = useState("");
  return (
    <form
      className="flex h-11 w-full max-w-[320px] items-center gap-2 rounded-full border border-border bg-surface px-4 shadow-card"
      onSubmit={(e) => {
        e.preventDefault();
        const trimmed = q.trim();
        if (!trimmed) return;
        router.push(`/command-deck?ask=${encodeURIComponent(trimmed)}`);
      }}
    >
      <Search className="size-4 shrink-0 text-muted-foreground" />
      <input
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="Search or ask Permaweld AI…"
        aria-label="Ask Permaweld AI"
        className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
      />
    </form>
  );
}

function DashboardContent() {
  // Visual review pass — `minimal` (3rd arg, true) hides TopBar's own
  // title/subtitle/search/bell: this page already renders its own
  // equivalent greeting block + AI search + bell below, so TopBar's
  // copies would just be a second, duplicate set of the same chrome.
  usePageHeader("Dashboard", "Business overview and automation posture — real APIs only", true);
  const user = useAuthStore((s) => s.user);

  const years = useOverviewYears();
  const latestYear = years.data?.years[years.data.years.length - 1];
  const overview = useOverview(latestYear);
  const history = useOverviewHistory(years.data?.years ?? []);
  const automation = useAutomationStatus();
  const approvals = useApprovals("pending");
  const tenders = useSavedTenders();
  const outstandingIntel = useOutstandingIntelligence();
  const stockIntel = useStockIntelligence();
  const dispatchLog = useDispatchLog();

  if (years.isLoading || overview.isLoading) {
    return (
      <div className="dashboard-canvas ai-workspace">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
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
  const lowStockProducts = (stockIntel.data?.products ?? [])
    .filter((p) => p.stock_status === "LOW STOCK" || p.stock_status === "CRITICAL STOCK")
    .slice(0, 5);
  const recentDispatch = [...(dispatchLog.data?.rows ?? [])].slice(-5).reverse();

  const kpiTiles = [
    { label: "Total Revenue", numericValue: kpi.total_revenue, format: formatCompactInr, icon: IndianRupee, highlight: true },
    { label: "Total Outstanding", numericValue: kpi.total_outstanding, format: formatCompactInr, icon: Landmark, tone: "warning" as const },
    { label: "Total Clients", numericValue: kpi.total_clients, format: formatNumber, icon: Users },
    { label: "Pending Invoices", numericValue: kpi.pending_invoices, format: formatNumber, icon: Receipt },
    {
      label: "Out of Stock",
      numericValue: kpi.out_of_stock,
      format: formatNumber,
      icon: PackageX,
      tone: kpi.out_of_stock > 0 ? ("danger" as const) : ("success" as const),
    },
    { label: "Low Stock", numericValue: kpi.low_stock, format: formatNumber, tone: kpi.low_stock > 0 ? ("warning" as const) : ("success" as const) },
    { label: "Tenders", numericValue: kpi.total_tenders, format: formatNumber, hint: `${kpi.po_received} PO received` },
    { label: "Tender Value", numericValue: kpi.tender_value, format: formatCompactInr },
  ];

  return (
    <div className="dashboard-canvas ai-workspace">
      <div className="space-y-8">
        {/* Header — greeting + AI search + alerts bell */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
              {greeting()}, {user?.name ? firstNameTitleCase(user.name) : "there"}
            </h1>
            {user?.role && ROLE_LABEL[user.role] && <p className="mt-1 text-sm font-medium text-foreground">{ROLE_LABEL[user.role]}</p>}
            <p className="mt-0.5 text-xs text-muted-foreground">
              Fiscal year <span className="font-medium text-foreground">{kpi.year}</span> — here&rsquo;s what&rsquo;s happening with your
              business today.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <AskSearchBar />
            <Link
              href="/insights"
              aria-label={`Notifications — ${criticalAndHigh.length} critical or high-risk item(s)`}
              className="relative flex size-11 shrink-0 items-center justify-center rounded-full border border-border bg-surface shadow-card transition-[translate,box-shadow] duration-200 ease-out hover:-translate-y-0.5 hover:shadow-[var(--shadow-card-hover)]"
            >
              <Bell className="size-4 text-foreground" />
              {criticalAndHigh.length > 0 && (
                <span className="absolute -right-1 -top-1 flex size-4 items-center justify-center rounded-full bg-danger text-[9px] font-bold text-white">
                  {criticalAndHigh.length > 9 ? "9+" : criticalAndHigh.length}
                </span>
              )}
            </Link>
          </div>
        </div>

        {/* KPI row — 4 cols desktop, 2 tablet, 1 mobile; staggered reveal, count-up */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {kpiTiles.map((tile, i) => (
            <Reveal key={tile.label} index={i}>
              <MetricCard
                label={tile.label}
                value={tile.numericValue}
                numericValue={tile.numericValue}
                formatValue={tile.format}
                icon={tile.icon}
                tone={tile.tone}
                hint={tile.hint}
                highlight={tile.highlight}
              />
            </Reveal>
          ))}
        </div>

        <DailyBusinessIntelligenceCard />

        {/* Revenue trend + 3D Tender Stack hero */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Reveal index={8}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle>Revenue by Fiscal Year</CardTitle>
                <CardDescription>Real per-year totals from the Overview API — not a fabricated trend.</CardDescription>
              </CardHeader>
              <CardContent>
                <RevenueTrendChart data={(years.data?.years ?? []).map((year, i) => ({ year, overview: history[i]?.data ?? null }))} />
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={9}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle>Tender Pipeline</CardTitle>
                <CardDescription>From the real saved-tenders store — the same data /tender shows.</CardDescription>
              </CardHeader>
              <CardContent>
                {tenders.isLoading && <CardSkeleton variant="shimmer" />}
                {tenders.isError && <ErrorState description="Could not load tenders." onRetry={() => tenders.refetch()} />}
                {tenders.data && <TenderStackCard tenders={tenders.data.rows} />}
              </CardContent>
            </Card>
          </Reveal>
        </div>

        {/* Collection rate gauge + real-data lists */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Reveal index={10}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle>Collection Rate</CardTitle>
                <CardDescription>Collected vs. billed this fiscal year.</CardDescription>
              </CardHeader>
              <CardContent>
                {collectionRate === null ? (
                  <p className="text-sm italic text-muted-foreground">
                    Not enough real billing/collection data yet (total_collected or total_billed is 0).
                  </p>
                ) : (
                  <>
                    <AnimatedGauge value={collectionRate} label={<span className="font-display text-xl font-semibold text-foreground">{collectionRate.toFixed(0)}%</span>} />
                    <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                      <span>Collected {formatCompactInr(kpi.total_collected)}</span>
                      <span>Billed {formatCompactInr(kpi.total_billed)}</span>
                    </div>
                  </>
                )}
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={11}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle className="text-sm">Top Outstanding</CardTitle>
                <CardDescription>By real collection-priority value.</CardDescription>
              </CardHeader>
              <CardContent>
                {outstandingIntel.isLoading && <CardSkeleton variant="shimmer" />}
                {outstandingIntel.isError && (
                  <p className="text-sm italic text-muted-foreground">Outstanding intelligence not available for this role.</p>
                )}
                {outstandingIntel.data && topOutstandingCustomers.length === 0 && (
                  <p className="text-sm text-muted-foreground">No outstanding customers right now.</p>
                )}
                <ul className="space-y-2.5">
                  {topOutstandingCustomers.map((c) => (
                    <li key={c.client} className="flex items-center justify-between gap-2 text-sm">
                      <span className="truncate text-foreground">{c.client}</span>
                      <span className="shrink-0 font-medium tabular-nums text-foreground">{formatCompactInr(c.total_outstanding)}</span>
                    </li>
                  ))}
                </ul>
                <Link href="/outstanding" className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  Open Outstanding <ArrowRight className="size-3" />
                </Link>
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={12}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle className="text-sm">Low Stock Items</CardTitle>
                <CardDescription>Real product-level stock status.</CardDescription>
              </CardHeader>
              <CardContent>
                {stockIntel.isLoading && <CardSkeleton variant="shimmer" />}
                {stockIntel.isError && <p className="text-sm italic text-muted-foreground">Stock intelligence not available for this role.</p>}
                {stockIntel.data && lowStockProducts.length === 0 && (
                  <p className="text-sm text-muted-foreground">No products are low or critical right now.</p>
                )}
                <ul className="space-y-2.5">
                  {lowStockProducts.map((p) => (
                    <li key={p.product} className="flex items-center justify-between gap-2 text-sm">
                      <span className="flex min-w-0 items-center gap-1.5 truncate text-foreground">
                        <Boxes className="size-3.5 shrink-0 text-muted-foreground" />
                        {p.product}
                      </span>
                      <Badge variant={p.stock_status === "CRITICAL STOCK" ? "danger" : "warning"}>{p.stock_status}</Badge>
                    </li>
                  ))}
                </ul>
                <Link href="/stock-intelligence" className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  Open Stock Intelligence <ArrowRight className="size-3" />
                </Link>
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={13}>
            <Card className="h-full">
              <CardHeader>
                <CardTitle className="text-sm">Recent Dispatch</CardTitle>
                <CardDescription>Real delivery/dispatch events.</CardDescription>
              </CardHeader>
              <CardContent>
                {dispatchLog.isLoading && <CardSkeleton variant="shimmer" />}
                {dispatchLog.isError && <p className="text-sm italic text-muted-foreground">Dispatch log not available for this role.</p>}
                {dispatchLog.data && recentDispatch.length === 0 && <p className="text-sm text-muted-foreground">No dispatch events yet.</p>}
                <ul className="space-y-2.5">
                  {recentDispatch.map((d, i) => (
                    <li key={`${d.inv_no}-${i}`} className="flex items-center justify-between gap-2 text-sm">
                      <span className="flex min-w-0 items-center gap-1.5 truncate text-foreground">
                        <Truck className="size-3.5 shrink-0 text-muted-foreground" />
                        {d.customer}
                      </span>
                      <span className="shrink-0 text-xs text-muted-foreground">{d.inv_date ?? "—"}</span>
                    </li>
                  ))}
                </ul>
                <Link href="/stock-movement" className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                  Open Stock Movement <ArrowRight className="size-3" />
                </Link>
              </CardContent>
            </Card>
          </Reveal>
        </div>

        {/* AI insight strip */}
        <Reveal index={14}>
          <Card>
            <CardContent className="flex flex-wrap items-center gap-4 p-5">
              <AiOrb state="stopped" size="sm" />
              <div className="min-w-[220px] flex-1">
                <p className="text-sm font-semibold text-foreground">AI insight</p>
                <p className="mt-0.5 text-sm text-muted-foreground">
                  {criticalAndHigh.length > 0
                    ? `${criticalAndHigh.length} critical or high-risk item${criticalAndHigh.length === 1 ? "" : "s"} ${criticalAndHigh.length === 1 ? "is" : "are"} awaiting your review.`
                    : "No critical or high-risk items pending review right now."}
                </p>
              </div>
              {criticalAndHigh.length > 0 && (
                <Link href="/insights" className="shrink-0 text-xs font-semibold text-accent hover:underline">
                  Review now →
                </Link>
              )}
            </CardContent>
          </Card>
        </Reveal>

        {/* Critical AI Insights (detail list — preserved from the previous dashboard) */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Critical AI Insights</CardTitle>
              <CardDescription>HIGH/CRITICAL-risk approval candidates awaiting review.</CardDescription>
            </div>
            <Button asChild variant="outline" size="sm">
              <Link href="/insights">
                View Insights Center <ArrowRight className="size-3.5" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            {approvals.isLoading && <CardSkeleton />}
            {criticalAndHigh.length === 0 && !approvals.isLoading && (
              <p className="text-sm text-muted-foreground">No critical or high-risk items pending review.</p>
            )}
            <div className="space-y-2">
              {criticalAndHigh.slice(0, 4).map((a) => (
                <Link
                  key={a.approval_id}
                  href={`/approvals/${a.approval_id}`}
                  className="flex items-center justify-between gap-3 rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm transition-colors hover:bg-surface-muted"
                >
                  <span className="truncate text-foreground">{a.context.recommended_action}</span>
                  <RiskBadge level={a.context.risk_level} />
                </Link>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* Automation Status */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Automation Status</CardTitle>
              <CardDescription>Live snapshot from the Production Reliability layer.</CardDescription>
            </div>
            <Button asChild variant="outline" size="sm">
              <Link href="/automation">
                Open Automation Center <ArrowRight className="size-3.5" />
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            {automation.isLoading && <CardSkeleton />}
            {automation.isError && <ErrorState description="Could not load automation status." onRetry={() => automation.refetch()} />}
            {automation.data && (
              <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">System</p>
                  <div className="mt-1.5">
                    <HealthBadge status={automation.data.system_status} />
                  </div>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Kill Switch</p>
                  <p className={`mt-1.5 text-sm font-semibold ${automation.data.kill_switch.active ? "text-danger" : "text-success"}`}>
                    {automation.data.kill_switch.active ? "DISABLED" : "ENABLED"}
                  </p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Active Workflows</p>
                  <p className="mt-1.5 text-sm font-semibold tabular-nums text-foreground">{automation.data.active_workflows}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Last Activity</p>
                  <p className="mt-1.5 text-sm text-foreground">{formatRelativeTime(automation.data.last_activity) || "None yet"}</p>
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Approval Queue */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle>Approval Queue</CardTitle>
              <CardDescription>Pending human decisions.</CardDescription>
            </div>
            <Button asChild variant="outline" size="sm">
              <Link href="/approvals">
                <ShieldCheck className="size-3.5" /> Open Approval Center
              </Link>
            </Button>
          </CardHeader>
          <CardContent>
            <p className="font-display tabular-nums text-3xl font-semibold text-foreground">{approvals.data?.approvals.length ?? "—"}</p>
            <p className="text-xs text-muted-foreground">pending approval(s)</p>
          </CardContent>
        </Card>

        {/* Recent Activity */}
        <Card>
          <CardHeader>
            <CardTitle>Recent Activity</CardTitle>
            <CardDescription>Recent automation failures — from the Automation Status API.</CardDescription>
          </CardHeader>
          <CardContent>
            {automation.data ? (
              <FailureList failures={automation.data.recent_failures.slice(0, 5)} />
            ) : (
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <Activity className="size-4" /> Loading…
              </div>
            )}
          </CardContent>
        </Card>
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
