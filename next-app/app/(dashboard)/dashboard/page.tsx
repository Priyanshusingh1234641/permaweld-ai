"use client";
import Link from "next/link";
import { IndianRupee, Users, PackageX, Receipt, Landmark, ArrowRight, ShieldCheck, Activity } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useOverview, useOverviewHistory, useOverviewYears } from "@/hooks/use-overview";
import { useAutomationStatus } from "@/hooks/use-automation-status";
import { useApprovals } from "@/hooks/use-approvals";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { RevenueTrendChart } from "@/components/charts/revenue-trend-chart";
import { HealthBadge, RiskBadge } from "@/components/ui/badge";
import { formatCompactInr, formatNumber, formatRelativeTime } from "@/lib/utils/format";
import { FailureList } from "@/components/automation/failure-list";
import { DailyBusinessIntelligenceCard } from "@/components/dashboard/daily-business-intelligence";
import { Button } from "@/components/ui/button";

function DashboardContent() {
  usePageHeader("Dashboard", "Business overview and automation posture — real APIs only");

  const years = useOverviewYears();
  const latestYear = years.data?.years[years.data.years.length - 1];
  const overview = useOverview(latestYear);
  const history = useOverviewHistory(years.data?.years ?? []);
  const automation = useAutomationStatus();
  const approvals = useApprovals("pending");

  if (years.isLoading || overview.isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 8 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }

  if (overview.isError || !overview.data) {
    return <ErrorState description="Could not load business overview from the backend." onRetry={() => overview.refetch()} />;
  }

  const kpi = overview.data;
  const criticalAndHigh = (approvals.data?.approvals ?? []).filter(
    (a) => a.context.risk_level === "critical" || a.context.risk_level === "high"
  );

  return (
    // UI-match pass (app-wide rollout, batch 1) — the SAME `.ai-workspace`
    // color-token scope Command Deck already uses (app/globals.css).
    // Card/Badge/Button are shared components already using the same
    // --radius-card/--shadow-card tokens app-wide — only the color
    // palette differs by scope, so this is purely a token-cascade change,
    // zero new component styling, zero layout changes. Nothing below this
    // line was restructured — every existing card, metric, and section
    // stays exactly where and what it was.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="space-y-8">
        <div>
          <p className="text-sm text-muted-foreground">
            Fiscal year <span className="font-medium text-foreground">{kpi.year}</span> — welcome back.
          </p>
        </div>

      {/* Financial KPI Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Total Revenue" value={formatCompactInr(kpi.total_revenue)} icon={IndianRupee} />
        <MetricCard label="Total Outstanding" value={formatCompactInr(kpi.total_outstanding)} icon={Landmark} tone="warning" />
        <MetricCard label="Total Clients" value={formatNumber(kpi.total_clients)} icon={Users} />
        <MetricCard label="Pending Invoices" value={formatNumber(kpi.pending_invoices)} icon={Receipt} />
      </div>

      {/* Business Health Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard
          label="Out of Stock"
          value={formatNumber(kpi.out_of_stock)}
          icon={PackageX}
          tone={kpi.out_of_stock > 0 ? "danger" : "success"}
        />
        <MetricCard label="Low Stock" value={formatNumber(kpi.low_stock)} tone={kpi.low_stock > 0 ? "warning" : "success"} />
        <MetricCard label="Tenders" value={formatNumber(kpi.total_tenders)} hint={`${kpi.po_received} PO received`} />
        <MetricCard label="Tender Value" value={formatCompactInr(kpi.tender_value)} />
      </div>

      {/* Daily Business Intelligence — Smart Features Phase 1 */}
      <DailyBusinessIntelligenceCard />

      {/* Chart */}
      <Card>
        <CardHeader>
          <CardTitle>Revenue by Fiscal Year</CardTitle>
          <CardDescription>Real per-year totals from the Overview API — not a fabricated trend.</CardDescription>
        </CardHeader>
        <CardContent>
          <RevenueTrendChart
            data={(years.data?.years ?? []).map((year, i) => ({ year, overview: history[i]?.data ?? null }))}
          />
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

      {/* Critical AI Insights */}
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
          <p className="font-display tabular-nums text-3xl font-semibold text-foreground">
            {approvals.data?.approvals.length ?? "—"}
          </p>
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
