"use client";
import * as React from "react";
import { IndianRupee, Users, Receipt } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { nativeSelectClass } from "@/components/shared/form-field";
import { SALES_ROLES } from "@/lib/domain/roles";
import { useSalesOverview, useSalesYears } from "@/hooks/use-sales";
import { SalesCharts } from "@/components/sales/sales-charts";
import { DeskPageHeader } from "@/components/dashboard/desk-page-header";
import { MetricCard } from "@/components/dashboard/metric-card";
import { HeroStackCard } from "@/components/dashboard/hero-stack-card";
import { Reveal } from "@/components/motion/stagger";
import { Card, CardContent } from "@/components/ui/card";
import { AiOrb } from "@/components/voice/ai-orb";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/Sales.tsx — Desk1's primary domain page. Backend
// gate is requireRole("md","desk1") (server/src/routes/sales.routes.ts).
function SalesContent() {
  usePageHeader("Sales", "Revenue, clients, and product performance");
  const years = useSalesYears();
  // null = user hasn't picked a year yet — defaults to the latest year
  // once it arrives, without a setState-in-effect just to seed it once.
  const [yearOverride, setYearOverride] = React.useState<string | null>(null);
  const year = yearOverride ?? years.data?.years[years.data.years.length - 1] ?? "";

  const overview = useSalesOverview(year);
  const data = overview.data;
  const topClient = data?.top_clients?.[0];
  // Real, computed-from-already-fetched-data concentration figure — never
  // a fabricated insight. Null when there isn't enough real data to say
  // anything (no top client, or zero total revenue).
  const topClientSharePct = data && topClient && data.total_revenue > 0 ? (topClient.revenue / data.total_revenue) * 100 : null;

  return (
    // Master task Part 2 — same reusable header/KPI/hero-stack/AI-insight
    // pattern app/(dashboard)/dashboard/page.tsx established, additive
    // above the existing year selector + SalesCharts (both untouched
    // below — same hooks, same role gate, same `.ai-workspace` token
    // scope).
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="space-y-8">
        <DeskPageHeader title="Sales" subtitle="Revenue, clients, and product performance" />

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
                    title={topClient?.client ?? null}
                    value={topClient ? formatCompactInr(topClient.revenue) : undefined}
                    moreLabel={data.top_clients.length > 1 ? `+${data.top_clients.length - 1} more in Top Clients` : null}
                    href="/sales-intelligence"
                    hrefLabel="Open Sales Intelligence"
                    emptyTitle="No client revenue yet"
                    emptyDescription="Real sales data for this year has no client-level revenue to show."
                  />
                </CardContent>
              </Card>
            </Reveal>
          </>
        )}

        <div className="flex justify-end">
          {years.data && years.data.years.length > 0 && (
            <select className={`${nativeSelectClass} w-fit`} value={year} onChange={(e) => setYearOverride(e.target.value)}>
              {years.data.years.map((y) => (
                <option key={y} value={y}>
                  {y}
                </option>
              ))}
            </select>
          )}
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

            <Reveal index={4}>
              <Card>
                <CardContent className="flex flex-wrap items-center gap-4 p-5">
                  <AiOrb state="stopped" size="sm" />
                  <div className="min-w-[220px] flex-1">
                    <p className="text-sm font-semibold text-foreground">AI insight</p>
                    <p className="mt-0.5 text-sm text-muted-foreground">
                      {topClientSharePct === null
                        ? "Not enough client-level revenue data yet to compute a concentration insight."
                        : topClientSharePct >= 30
                          ? `${topClient!.client} accounts for ${topClientSharePct.toFixed(0)}% of this year's revenue — a concentrated client base worth monitoring.`
                          : `No single client dominates this year's revenue — the largest, ${topClient!.client}, accounts for ${topClientSharePct.toFixed(0)}%.`}
                    </p>
                  </div>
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
