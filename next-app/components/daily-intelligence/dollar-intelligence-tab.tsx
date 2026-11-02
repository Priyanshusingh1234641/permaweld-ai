"use client";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { SourceBadge } from "@/components/ui/badge";
import { Reveal } from "@/components/motion/stagger";
import { useDollarIntelligence } from "@/hooks/use-daily-intelligence";
import { formatInr } from "@/lib/utils/format";

// Port of web/src/pages/CommandCenter.tsx's DollarIntelligenceTab — same
// 3 metric cards + rising/falling-dollar alert. `current_rate` is a real
// live quote from exchangerate-api.com (with a hardcoded fallback if that
// call fails) — this batch added `rate_status`/`rate_source` so that
// distinction is visible rather than silently assumed. The 1-year/
// 1-month comparison baselines (₹84.78, ₹92.30, etc.) are fixed constants
// in agents/orchestrator.py, not real historical rate lookups — labeled
// HEURISTIC here rather than presented as measured history.
export function DollarIntelligenceTab() {
  const { data, isLoading, isError, refetch } = useDollarIntelligence();

  if (isLoading) return <SectionSkeleton rows={3} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not load dollar intelligence." onRetry={() => refetch()} />;

  return (
    <div>
      <div className="mb-3 flex items-center gap-2">
        <SourceBadge kind={data.rate_status === "live" ? "REAL" : "STALE"} />
        <p className="text-xs text-muted-foreground">
          {data.rate_status === "live"
            ? `Live quote from ${data.rate_source}.`
            : "Live rate lookup failed this request — showing a fixed fallback value, not a current quote."}
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Reveal index={0}>
          <MetricCard label="USD/INR" value={formatInr(data.current_rate)} numericValue={data.current_rate} formatValue={formatInr} tone="success" />
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Change vs Last Year" value={data.change_1_year} tone={data.change_1_year.startsWith("+") ? "danger" : "success"} />
        </Reveal>
        <Reveal index={2}>
          <MetricCard label="Change vs Last Month" value={data.change_1_month} tone={data.change_1_month.startsWith("+") ? "warning" : "success"} />
        </Reveal>
      </div>
      <p className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
        <SourceBadge kind="HEURISTIC" /> The 1-year/1-month comparison points are fixed reference values in code, not looked-up historical rates.
      </p>

      {data.alert && (
        <div className="mt-4 rounded-[var(--radius-control)] border border-danger/40 bg-danger-soft px-4 py-3 text-sm text-foreground">
          <b>{data.trend === "UP" ? "Rising" : "Falling"} Dollar Alert:</b> {data.recommendation}
        </div>
      )}
      <p className="mt-4 text-xs text-muted-foreground">
        Impact per $10,000 order vs last year: {formatInr((data.current_rate - 84.78) * 10000)}
      </p>
    </div>
  );
}
