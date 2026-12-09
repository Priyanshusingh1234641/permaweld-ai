"use client";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { HeadlineMetric } from "@/components/accounts/headline-metric";
import { Badge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";
import { usePl } from "@/hooks/use-accounts";
import { sortedMonthEntries } from "@/lib/domain/accounts";
import { formatCompactInr, formatInr, formatNumber, formatPct } from "@/lib/utils/format";

// Port of web/src/pages/Accounts.tsx's PLTab — same 4 headline metrics
// (Revenue, Gross Profit, EBITDA, Net Profit + margins), plus the real
// revenue/collection/opex breakdown and monthly revenue trend the legacy
// tab's own API response already returns but never rendered. No
// calculation here is new — every figure comes straight from
// GET /api/accounts/pl (smart_accounts.py::calculate_pl()).
export function PnlContent() {
  usePageHeader("P&L", "Revenue, margins, and expense breakdown");
  const { data, isLoading, isError, refetch } = usePl();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <CardSkeleton key={i} variant="shimmer" />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load P&L data." onRetry={() => refetch()} />;

  const monthly = sortedMonthEntries(data.monthly_revenue);

  return (
    // UI-match pass (app-wide rollout, batch 4) — same `.ai-workspace`
    // token scope as the other named pages. The monthly revenue bar's
    // fill is switched from the hardcoded CHART_PRIMARY hex to
    // var(--accent) — the same fix already verified working on
    // components/charts/revenue-trend-chart.tsx (Dashboard, batch 1) —
    // so the chart re-themes under this scope instead of staying the
    // old brown accent. No other logic changes.
    //
    // Master task Part 4 — motion rollout: Reveal/stagger on each section
    // (KPI grid items individually, then one Reveal per Card below),
    // CountUp on every KPI number (numericValue/formatValue), shimmer
    // skeleton while loading. Card's own hoverLift already defaults to
    // "lift" (components/ui/card.tsx) — no per-card change needed here.
    <div className="ai-workspace space-y-6">
      <HeadlineMetric
        label="Net Profit"
        value={formatCompactInr(data.net_profit)}
        tone={data.net_profit >= 0 ? "success" : "danger"}
        caption={`${formatPct(data.np_margin)} net margin, on ${formatCompactInr(data.total_revenue)} total revenue`}
        badge={
          data.status === "ACCOUNTANT_CONFIRMED" ? (
            <Badge variant="quality-high" title={data.pnl_confirmation?.confirmed_by ? `Confirmed by ${data.pnl_confirmation.confirmed_by} on ${data.pnl_confirmation.confirmed_on ?? "an unrecorded date"}` : undefined}>
              Final — accountant confirmed
            </Badge>
          ) : data.status === "PROVISIONAL" ? (
            <Badge variant="quality-medium" title="Tally's own real figures for this period, not yet reviewed by the accountant">
              Provisional
            </Badge>
          ) : null
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Reveal index={0}>
          <MetricCard label="Total Revenue" value={data.total_revenue} numericValue={data.total_revenue} formatValue={formatCompactInr} />
        </Reveal>
        <Reveal index={1}>
          <MetricCard
            label="Gross Profit"
            value={data.gross_profit}
            numericValue={data.gross_profit}
            formatValue={formatCompactInr}
            hint={`${formatPct(data.gp_margin)} GP margin`}
            tone="success"
          />
        </Reveal>
        <Reveal index={2}>
          <MetricCard
            label="EBITDA"
            value={data.ebitda}
            numericValue={data.ebitda}
            formatValue={formatCompactInr}
            hint={`${formatPct(data.ebitda_margin)} EBITDA margin`}
            tone="warning"
          />
        </Reveal>
        <Reveal index={3}>
          <MetricCard
            label="Net Profit"
            value={data.net_profit}
            numericValue={data.net_profit}
            formatValue={formatCompactInr}
            hint={`${formatPct(data.np_margin)} net margin`}
            tone={data.net_profit >= 0 ? "success" : "danger"}
          />
        </Reveal>
      </div>

      <Reveal index={4}>
        <Card>
          <CardHeader>
            <CardTitle>Revenue &amp; Collections</CardTitle>
            <CardDescription>Billing vs. sales-register revenue, and how much of it has actually been collected.</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Metric label="Billing Revenue" value={formatInr(data.billing_revenue)} />
            <Metric label="Sales Revenue" value={formatInr(data.sales_revenue)} />
            <Metric label="Total Invoices" value={formatNumber(data.total_invoices)} />
            <Metric label="Collected" value={formatInr(data.total_collected)} />
            <Metric label="Outstanding" value={formatInr(data.total_outstanding)} />
            {/*
              Tally-only mode returns collection_pct as null — Tally has no
              equivalent, and smart_accounts.py sets it to None rather than
              guessing. Calling .toFixed() on that crashed the entire P&L
              page ("Cannot read properties of null") on 2026-12-09. Show
              the honest "Not available" instead of a fabricated 0.0%.
            */}
            <Metric label="Collection Rate" value={formatPct(data.collection_pct)} />
          </CardContent>
        </Card>
      </Reveal>

      <Reveal index={5}>
        <Card>
          <CardHeader>
            <CardTitle>Expense Breakdown</CardTitle>
            <CardDescription>Estimated operating expenses feeding into EBITDA and net profit.</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Metric label="COGS" value={formatInr(data.cogs)} />
            <Metric label="Salaries (est.)" value={formatInr(data.salaries_est)} />
            <Metric label="Rent (est.)" value={formatInr(data.rent_est)} />
            <Metric label="Admin (est.)" value={formatInr(data.admin_est)} />
            <Metric label="Travel Expenses" value={formatInr(data.travel_expenses)} />
            <Metric label="Total Opex" value={formatInr(data.total_opex)} />
            <Metric label="Tax (est.)" value={formatInr(data.tax_est)} />
            <Metric label="Employees" value={formatNumber(data.emp_count)} />
            <Metric label="Revenue / Employee" value={formatInr(data.rev_per_emp)} />
          </CardContent>
        </Card>
      </Reveal>

      {monthly.length > 0 && (
        <Reveal index={6}>
          <Card>
            <CardHeader>
              <CardTitle>Monthly Revenue</CardTitle>
              <CardDescription>Real per-month totals from the same P&amp;L response, charted for trend visibility.</CardDescription>
            </CardHeader>
            <CardContent>
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={monthly}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                  <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                  <Bar dataKey="value" fill="var(--accent)" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </Reveal>
      )}
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="tabular-nums text-sm font-semibold text-foreground">{value}</p>
    </div>
  );
}

export default function PnlPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <PnlContent />
    </RequireRole>
  );
}
