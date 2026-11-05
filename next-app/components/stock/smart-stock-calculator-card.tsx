"use client";
import { AlertTriangle } from "lucide-react";
import type { SmartStockPlan } from "@/types/smart-stock";
import { Button } from "@/components/ui/button";
import { RiskBadge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { TallyDataAsOfBadge } from "@/components/shared/tally-data-as-of-badge";
import { formatNumber } from "@/lib/utils/format";
import { useTriggerSmartStockAlertCheckMutation } from "@/hooks/use-smart-stock";

// MASTER TASK v3, Part 4 — Smart Stock Calculator. Tally-based (physical
// items only — service items already excluded by the backend). Every
// figure here is either a real computed number or an honest "DATA_NOT_
// AVAILABLE"/confidence label — never a fabricated estimate. "Run alert
// check now" only ever queues TEST MODE notifications (local outbox) —
// see agent_core/stock_intelligence/stock_alert_notifier.py.
const RISK_LEVEL: Record<string, "low" | "medium" | "high" | "critical"> = {
  OK: "low",
  WATCH: "medium",
  CRITICAL: "high",
  OUT_OF_STOCK: "critical",
};

export function SmartStockCalculatorCard({ plan }: { plan: SmartStockPlan }) {
  const checkMutation = useTriggerSmartStockAlertCheckMutation();

  if (plan.status !== "OK") {
    return (
      <EmptyState
        icon={AlertTriangle}
        title="Smart Stock Calculator unavailable"
        description={plan.reason ?? "No Tally data-as-of date available yet."}
      />
    );
  }

  const alertable = plan.items.filter((i) => i.status !== "OK").sort((a, b) => {
    const order = ["OUT_OF_STOCK", "CRITICAL", "WATCH"];
    return order.indexOf(a.status) - order.indexOf(b.status);
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <TallyDataAsOfBadge asOf={plan.data_as_of} />
        <Button size="sm" onClick={() => checkMutation.mutate()} disabled={checkMutation.isPending}>
          {checkMutation.isPending ? "Checking..." : "Run alert check now (TEST MODE)"}
        </Button>
      </div>

      {checkMutation.data && (
        <p className="text-xs text-muted-foreground">
          {checkMutation.data.status === "OK"
            ? `Queued ${checkMutation.data.queued?.length ?? 0} notification(s) to the local TEST MODE outbox (${checkMutation.data.skipped_duplicate?.length ?? 0} already sent today, skipped).`
            : checkMutation.data.reason}
        </p>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs text-muted-foreground">Watch (&le;7 days of cover)</p>
          <p className="text-2xl font-semibold tabular-nums text-foreground">{formatNumber(plan.watch_count)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs text-muted-foreground">Critical (&le;3 days)</p>
          <p className="text-2xl font-semibold tabular-nums text-danger">{formatNumber(plan.critical_count)}</p>
        </div>
        <div className="rounded-[var(--radius-control)] border border-border p-3">
          <p className="text-xs text-muted-foreground">Out of stock</p>
          <p className="text-2xl font-semibold tabular-nums text-danger">{formatNumber(plan.out_of_stock_count)}</p>
        </div>
      </div>

      <p className="text-xs text-muted-foreground">
        {plan.service_item_count_excluded} service item(s) excluded (not physical stock). Lead time defaults to 14
        days unless overridden per item (see reference/stock_lead_time_overrides.json). Pending purchase/sales
        orders are not tracked in Tally by this app and always show as data not available.
      </p>

      {alertable.length === 0 ? (
        <EmptyState icon={AlertTriangle} title="No stock risk right now" description="Every physical item has more than 7 days of estimated cover, or no reliable consumption estimate." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs tracking-wide text-muted-foreground">
                <th className="py-2 pr-3">Product</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 pr-3">Current stock</th>
                <th className="py-2 pr-3">Days of cover</th>
                <th className="py-2 pr-3">Confidence</th>
                <th className="py-2 pr-3">Reorder qty</th>
                <th className="py-2 pr-3">Seasonality</th>
              </tr>
            </thead>
            <tbody>
              {alertable.map((item) => (
                <tr key={item.product_name} className="border-b border-border/60 last:border-0">
                  <td className="py-2 pr-3 font-medium text-foreground">{item.product_name}</td>
                  <td className="py-2 pr-3"><RiskBadge level={RISK_LEVEL[item.status]} /></td>
                  <td className="py-2 pr-3 tabular-nums text-muted-foreground">{formatNumber(item.current_stock)}</td>
                  <td className="py-2 pr-3 tabular-nums text-muted-foreground">
                    {item.days_of_cover === null ? "No recent movement" : formatNumber(Math.round(item.days_of_cover * 10) / 10)}
                  </td>
                  <td className="py-2 pr-3 text-xs text-muted-foreground">{item.confidence.replace(/_/g, " ")}</td>
                  <td className="py-2 pr-3 tabular-nums text-muted-foreground">
                    {item.reorder_qty === null ? "—" : formatNumber(Math.round(item.reorder_qty))}
                  </td>
                  <td className="py-2 pr-3 text-xs text-muted-foreground">
                    {item.seasonality.status === "OBSERVED" && item.seasonality.ratio_vs_last_year !== null
                      ? `${item.seasonality.ratio_vs_last_year.toFixed(2)}x vs last year`
                      : "Not available"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
