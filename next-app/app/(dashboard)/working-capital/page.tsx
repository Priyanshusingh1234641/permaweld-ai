"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SourceBadge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { ACCOUNTS_ROLES } from "@/lib/domain/roles";
import { useWorkingCapital } from "@/hooks/use-accounts";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";

// Port of web/src/pages/Accounts.tsx's WorkingCapitalTab — the last
// remaining item from the original Accounts domain, deferred at Batch 3
// and explicitly scheduled since (NEXTAPP_MIGRATION_BACKLOG.md). Backend
// gate: requireRole("md","desk3") on server/src/routes/accounts.routes.ts
// (ACCOUNTS_ROLES reused).
function WorkingCapitalContent() {
  usePageHeader("Working Capital", "Stock value, receivables, OD usage, and cash conversion cycle");
  const { data, isLoading, isError, refetch } = useWorkingCapital();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <CardSkeleton key={i} variant="shimmer" />
        ))}
      </div>
    );
  }
  if (isError || !data) return <ErrorState description="Could not load working capital data." onRetry={() => refetch()} />;

  return (
    // UI-match pass (app-wide sweep, batch 10) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the warning-tone data-authority banner keeps its own semantic
    // colors (not meant to follow the AI-identity/data-accent swap).
    <div className="ai-workspace space-y-4 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="flex items-start gap-2 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft p-3">
        <SourceBadge kind="REAL" />
        <p className="text-xs text-foreground/80">
          &quot;Receivables&quot;/&quot;OD Used&quot; below come from the billing register&apos;s own outstanding
          column — real, but a <b>different figure</b> from the authoritative Accounts &gt; Outstanding total
          (₹1,75,34,732.53). Never merged.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Reveal index={0}>
          <MetricCard label="Stock Value" value={data.stock_value} numericValue={data.stock_value} formatValue={formatCompactInr} tone="success" />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Receivables" value={data.receivables} numericValue={data.receivables} formatValue={formatCompactInr} />
        </Reveal>
        <Reveal index={2}>
          <MetricCard label="Net Working Capital" value={data.net_working_capital} numericValue={data.net_working_capital} formatValue={formatCompactInr} tone="success" />
        </Reveal>
        <Reveal index={3}>
          <MetricCard
            label="OD Used"
            value={data.od_used}
            numericValue={data.od_used}
            formatValue={formatCompactInr}
            tone={data.od_limit > 0 && data.od_used > data.od_limit ? "danger" : "warning"}
          />
        </Reveal>
        <Reveal index={4}>
          <MetricCard label="OD Free" value={data.od_free} numericValue={data.od_free} formatValue={formatCompactInr} />
        </Reveal>
        <Reveal index={5}>
          <MetricCard label="Cash Conversion Cycle" value={`${formatNumber(Math.round(data.cash_conversion_cycle))} days`} />
        </Reveal>
        <Reveal index={6}>
          <MetricCard label="DSO (Days Sales Outstanding)" value={`${formatNumber(Math.round(data.dso_days))} days`} />
        </Reveal>
        <Reveal index={7}>
          <MetricCard label="Inventory Turnover" value={data.inventory_turnover.toFixed(2)} />
        </Reveal>
        <Reveal index={8}>
          <MetricCard label="Import Capital (USD)" value={`$${formatNumber(Math.round(data.import_capital_usd))}`} tone="success" />
        </Reveal>
      </div>
    </div>
  );
}

export default function WorkingCapitalPage() {
  return (
    <RequireRole allow={ACCOUNTS_ROLES}>
      <WorkingCapitalContent />
    </RequireRole>
  );
}
