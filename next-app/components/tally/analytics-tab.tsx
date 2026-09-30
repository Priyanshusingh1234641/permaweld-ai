"use client";
import * as React from "react";
import { Field } from "@/components/shared/form-field";
import { Input } from "@/components/ui/input";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { useTallyAnalytics } from "@/hooks/use-tally";
import { formatCompactInr } from "@/lib/utils/format";

// Port of web/src/pages/Tally.tsx's AnalyticsTab — same working-capital
// summary + FX impact simulator with editable current/simulated USD rate
// (a real backend calculation, GET /api/tally/analytics?current_rate=&new_rate=,
// re-queried live as the user edits either input — no effect needed,
// TanStack Query keys directly on the two rate values).
export function TallyAnalyticsTab() {
  const [currentRate, setCurrentRate] = React.useState(84);
  const [newRate, setNewRate] = React.useState(89);
  const { data, isLoading, isError, refetch } = useTallyAnalytics(currentRate, newRate);

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load Tally analytics." onRetry={() => refetch()} />;

  const wc = data.working_capital;
  const fx = data.fx_simulation;

  return (
    <div>
      <h3 className="font-display mb-3 text-sm font-semibold text-foreground">Working Capital Analysis</h3>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Revenue" value={formatCompactInr(wc.revenue)} tone="success" />
        <MetricCard label="Purchases" value={formatCompactInr(wc.purchases)} />
        <MetricCard label="Gross Margin" value={`${wc.gross_margin_est?.toFixed(1)}%`} tone="warning" />
        <MetricCard label="Net Working Capital" value={formatCompactInr(wc.net_working_capital)} tone="success" />
      </div>

      <h3 className="font-display mb-3 mt-6 text-sm font-semibold text-foreground">FX Impact Simulator</h3>
      <div className="flex gap-4">
        <Field label="Current USD/INR">
          <Input type="number" className="w-28" value={currentRate} onChange={(e) => setCurrentRate(Number(e.target.value))} />
        </Field>
        <Field label="Simulated USD/INR">
          <Input type="number" className="w-28" value={newRate} onChange={(e) => setNewRate(Number(e.target.value))} />
        </Field>
      </div>
      {fx.error ? (
        <p className="mt-3 text-sm text-muted-foreground">{fx.error}</p>
      ) : (
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <MetricCard label="Cost Increase" value={formatCompactInr(fx.cost_increase_inr ?? 0)} tone="warning" />
          <MetricCard label="Margin Squeeze" value={`${(fx.margin_squeeze_pct ?? 0).toFixed(2)}%`} tone="danger" />
          <MetricCard label="Recommendation" value={fx.recommendation ?? ""} />
        </div>
      )}

      {data.slow_movers.length > 0 && (
        <>
          <h3 className="font-display mb-1 mt-6 text-sm font-semibold text-foreground">Slow-Moving Stock</h3>
          <p className="text-xs text-muted-foreground">{data.slow_movers.length} high-value items flagged for review.</p>
        </>
      )}
    </div>
  );
}
