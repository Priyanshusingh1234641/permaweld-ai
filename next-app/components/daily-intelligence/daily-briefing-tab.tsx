"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { MetricCard } from "@/components/dashboard/metric-card";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { Reveal } from "@/components/motion/stagger";
import { formatNumber } from "@/lib/utils/format";
import { useDailyBriefing, useForceRefreshDailyBriefing } from "@/hooks/use-daily-intelligence";

// Port of web/src/pages/CommandCenter.tsx's DailyBriefingTab — same
// critical/high alert counts, free-text AI summary, top actions, and
// force-refresh button. Backs onto agents/orchestrator.py's
// MasterOrchestrator (5 agents + a Claude summary call), cached 30 min
// server-side.
export function DailyBriefingTab() {
  const { data, isLoading, isError, refetch } = useDailyBriefing();
  const forceRefresh = useForceRefreshDailyBriefing();
  const [refreshing, setRefreshing] = React.useState(false);

  async function handleRefresh() {
    setRefreshing(true);
    try {
      await forceRefresh();
    } finally {
      setRefreshing(false);
    }
  }

  if (isLoading) return <SectionSkeleton rows={4} variant="shimmer" />;
  if (isError || !data) return <ErrorState description="Could not generate today's briefing." onRetry={() => refetch()} />;

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <div className="grid flex-1 grid-cols-2 gap-3">
          <Reveal index={0}>
            <MetricCard
              label="Critical Alerts"
              value={data.critical_count}
              numericValue={data.critical_count}
              formatValue={formatNumber}
              tone={data.critical_count > 0 ? "danger" : "success"}
            />
          </Reveal>
          <Reveal index={1}>
            <MetricCard
              label="High Priority"
              value={data.high_count}
              numericValue={data.high_count}
              formatValue={formatNumber}
              tone={data.high_count > 0 ? "warning" : "success"}
            />
          </Reveal>
        </div>
        <Button variant="outline" size="sm" onClick={handleRefresh} disabled={refreshing} className="ml-4">
          {refreshing ? "Refreshing…" : "Refresh"}
        </Button>
      </div>

      <Reveal index={2}>
        <div className="whitespace-pre-wrap rounded-[var(--radius-card)] border border-border bg-surface p-5 text-sm leading-relaxed text-foreground">
          {data.ai_summary}
        </div>
      </Reveal>

      {data.top_actions && data.top_actions.length > 0 && (
        <Reveal index={3}>
          <div className="mt-4">
            <h3 className="font-display mb-2 text-sm font-semibold text-foreground">Top Actions</h3>
            <div className="space-y-2">
              {data.top_actions.map((a, i) => (
                <div key={i} className="rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-4 py-2 text-sm text-foreground/80">
                  <span className="mr-2 rounded-full bg-surface px-2 py-0.5 text-xs font-semibold text-foreground">{a.priority}</span>
                  {a.action}
                </div>
              ))}
            </div>
          </div>
        </Reveal>
      )}
    </div>
  );
}
