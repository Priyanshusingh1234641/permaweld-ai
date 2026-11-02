"use client";
import * as React from "react";
import { History, RefreshCw } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { INTELLIGENCE_ROLES } from "@/lib/domain/roles";
import { useCaptureSnapshotMutation, useDailyComparison, useSnapshotHistory } from "@/hooks/use-daily-snapshot";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/shared/data-table";
import { EmptyState, ErrorState, SectionSkeleton } from "@/components/shared/state-views";
import { MetricComparisonTile } from "@/components/dashboard/metric-comparison-tile";
import { SourceBadge } from "@/components/ui/badge";
import { OutstandingHistoryChart } from "@/components/charts/outstanding-history-chart";
import { Reveal } from "@/components/motion/stagger";
import { formatCompactInr, formatLongDate, formatNumber } from "@/lib/utils/format";

// Smart Features Phase 2 — read-only Historical Intelligence view. Every
// figure here comes from an actually-stored DailySnapshot
// (agent_core/snapshots/) — nothing is interpolated, estimated, or
// back-filled for dates that were never captured. See
// HISTORICAL_INTELLIGENCE_REPORT.md.
export function HistoricalIntelligenceContent() {
  usePageHeader("Historical Intelligence", "Daily business snapshots and genuine day-over-day change — real stored history only");

  const history = useSnapshotHistory();
  const comparison = useDailyComparison();
  const capture = useCaptureSnapshotMutation();

  if (history.isLoading) return <SectionSkeleton rows={6} variant="shimmer" />;
  if (history.isError || !history.data) {
    return <ErrorState description="Could not load snapshot history from the backend." onRetry={() => history.refetch()} />;
  }

  const snapshots = history.data.snapshots;

  return (
    // UI-match pass (app-wide sweep, batch 13) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the snapshot-capture mutation below is untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">
          {snapshots.length} snapshot{snapshots.length === 1 ? "" : "s"} stored.
        </p>
        <Button size="sm" variant="outline" onClick={() => capture.mutate(undefined)} disabled={capture.isPending}>
          <RefreshCw className={capture.isPending ? "size-3.5 animate-spin" : "size-3.5"} />
          {capture.isPending ? "Capturing…" : "Capture Today's Snapshot"}
        </Button>
      </div>
      {capture.isError && <p className="text-xs text-danger">Snapshot capture failed — check role permission and backend availability.</p>}
      {capture.isSuccess && <p className="text-xs text-success">Snapshot captured for {capture.data.snapshot_date}.</p>}

      {snapshots.length === 0 && (
        <EmptyState
          icon={History}
          title="No snapshots yet"
          description="Historical trend will become available after more daily snapshots."
        />
      )}

      {snapshots.length > 0 && (
        <>
          <Reveal index={0}>
            <Card>
              <CardHeader>
                <CardTitle>Change Since Previous Snapshot</CardTitle>
                <CardDescription>
                  {comparison.data?.status === "AVAILABLE"
                    ? `Compared with: ${formatLongDate(comparison.data.previous_snapshot_date)}`
                    : "Compares the two most recently captured snapshots — never a calendar assumption."}
                </CardDescription>
              </CardHeader>
              <CardContent>
                {comparison.isLoading && <SectionSkeleton rows={2} variant="shimmer" />}
                {comparison.data?.status === "DATA_NOT_AVAILABLE" && (
                  <p className="text-sm italic text-muted-foreground">
                    {comparison.data.reason ?? "Historical trend will become available after more daily snapshots."}
                  </p>
                )}
                {comparison.data?.status === "AVAILABLE" && (
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <MetricComparisonTile
                      label="Outstanding Change"
                      comparison={comparison.data.comparisons.outstanding}
                      formatValue={(v) => formatCompactInr(v)}
                      higherIsBetter={false}
                    />
                    <MetricComparisonTile
                      label="Sales Change"
                      comparison={comparison.data.comparisons.sales}
                      formatValue={(v) => formatCompactInr(v)}
                      higherIsBetter
                    />
                    <MetricComparisonTile
                      label="Low Stock Change"
                      comparison={comparison.data.comparisons.low_stock}
                      formatValue={(v) => formatNumber(v)}
                      higherIsBetter={false}
                    />
                    <MetricComparisonTile
                      label="Out of Stock Change"
                      comparison={comparison.data.comparisons.out_of_stock}
                      formatValue={(v) => formatNumber(v)}
                      higherIsBetter={false}
                    />
                  </div>
                )}
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={1}>
            <Card>
              <CardHeader>
                <CardTitle>Outstanding History</CardTitle>
                <CardDescription>Real captured values only — a chart point exists only for a date a snapshot was actually taken.</CardDescription>
              </CardHeader>
              <CardContent>
                <OutstandingHistoryChart snapshots={snapshots} />
              </CardContent>
            </Card>
          </Reveal>

          <Reveal index={2}>
            <Card>
              <CardHeader className="flex flex-row items-center justify-between space-y-0">
                <div>
                  <CardTitle>Snapshot Log</CardTitle>
                  <CardDescription>Every daily snapshot captured, oldest first.</CardDescription>
                </div>
                <SourceBadge kind="REAL" />
              </CardHeader>
              <CardContent>
                <DataTable
                  rows={snapshots.map((s) => ({
                    Date: s.snapshot_date,
                    Outstanding: s.outstanding.data_quality === "real" ? formatCompactInr(s.outstanding.total_outstanding) : "Data Not Available",
                    "Most Recent Sales Day": s.sales.data_quality === "real" ? s.sales.most_recent_recorded_date : "Data Not Available",
                    "Sales Revenue": s.sales.data_quality === "real" ? formatCompactInr(s.sales.most_recent_recorded_revenue) : "Data Not Available",
                    "Low Stock": s.inventory.data_quality === "real" ? s.inventory.low_stock : "Data Not Available",
                    "Out of Stock": s.inventory.data_quality === "real" ? s.inventory.out_of_stock : "Data Not Available",
                    Captured: s.captured_at,
                  }))}
                  columns={["Date", "Outstanding", "Most Recent Sales Day", "Sales Revenue", "Low Stock", "Out of Stock", "Captured"]}
                />
              </CardContent>
            </Card>
          </Reveal>
        </>
      )}
    </div>
  );
}

export default function HistoricalIntelligencePage() {
  return (
    <RequireRole allow={INTELLIGENCE_ROLES}>
      <HistoricalIntelligenceContent />
    </RequireRole>
  );
}
