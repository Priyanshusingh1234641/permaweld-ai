"use client";
import * as React from "react";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useTallyAnalytics } from "@/hooks/use-tally";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Tally.tsx's AnalyticsTab. Batch 2 (2026-12-02) —
// working_capital now comes from the real, Tally-synced store (null
// fields render as "Not available"). No real (non-Excel) FX rate or
// slow-mover data source was found this phase, so the FX simulator and
// slow-movers section are honestly marked unavailable rather than
// replaced with a guess — tracked in docs/AUDIT_SUMMARY.md.
export function TallyAnalyticsTab() {
  const [currentRate, setCurrentRate] = React.useState(84);
  const [newRate, setNewRate] = React.useState(89);
  const { data, isLoading, isError, refetch } = useTallyAnalytics(currentRate, newRate);

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load Tally analytics." onRetry={() => refetch()} />;

  const wc = data.working_capital;

  return (
    <div>
      <h3 className="font-display mb-3 text-sm font-semibold text-foreground">Working Capital Analysis</h3>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Revenue" value={wc.revenue != null ? formatCompactInr(wc.revenue) : null} tone="success" />
        <MetricCard label="Purchases" value={wc.purchases != null ? formatCompactInr(wc.purchases) : null} />
        <MetricCard label="Gross Margin" value={wc.gross_margin_est != null ? `${wc.gross_margin_est.toFixed(1)}%` : null} tone="warning" />
        <MetricCard label="Net Working Capital" value={wc.net_working_capital != null ? formatCompactInr(wc.net_working_capital) : null} tone="success" />
      </div>

      <h3 className="font-display mb-3 mt-6 text-sm font-semibold text-foreground">FX Impact Simulator</h3>
      <div className="flex gap-4">
        <Field label="Current USD/INR">
          <Input type="number" className="w-28" value={currentRate} onChange={(e) => setCurrentRate(Number(e.target.value))} disabled />
        </Field>
        <Field label="Simulated USD/INR">
          <Input type="number" className="w-28" value={newRate} onChange={(e) => setNewRate(Number(e.target.value))} disabled />
        </Field>
      </div>
      <p className="mt-3 text-sm text-muted-foreground">
        Not available — no real, live USD/INR rate source is synced into this app yet.
      </p>

      {data.slow_movers && data.slow_movers.length > 0 && (
        <>
          <h3 className="font-display mb-1 mt-6 text-sm font-semibold text-foreground">Slow-Moving Stock</h3>
          <p className="text-xs text-muted-foreground">{data.slow_movers.length} high-value items flagged for review.</p>
        </>
      )}
    </div>
  );
}
