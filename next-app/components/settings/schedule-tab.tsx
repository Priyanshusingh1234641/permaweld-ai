"use client";
import { Button } from "@/components/ui/button";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useRunSchedulerJobMutation, useSchedulerStatus } from "@/hooks/use-settings";

const JOB_LABELS: Record<string, string> = {
  dailyAlertCheck: "Daily Alert Check (9:00 AM)",
  eveningSummary: "Evening Summary (6:00 PM)",
  autoStockReport: "Auto Stock Report (Monday 8:00 AM)",
};

// Port of web/src/pages/Settings.tsx's ScheduleTab — "Run Now" triggers
// the REAL scheduled job immediately (e.g. autoStockReport really sends a
// report) — never called during this migration's own verification.
export function ScheduleTab() {
  const { data, isLoading, isError, refetch } = useSchedulerStatus();
  const runJob = useRunSchedulerJobMutation();

  if (isLoading) return <SectionSkeleton rows={3} />;
  if (isError || !data) return <ErrorState description="Could not load scheduler status." onRetry={() => refetch()} />;

  return (
    <div className="space-y-3">
      {Object.entries(JOB_LABELS).map(([job, label]) => {
        const s = data.status[job];
        return (
          <div key={job} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border p-3 text-sm">
            <div>
              <b className="text-foreground">{label}</b>
              <p className="text-xs text-muted-foreground">
                Last run: {s?.lastRun ? new Date(s.lastRun).toLocaleString("en-IN") : "Never"}
                {s?.lastResult && ` — ${s.lastResult}`}
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => runJob.mutate(job)}
              disabled={runJob.isPending && runJob.variables === job}
            >
              {runJob.isPending && runJob.variables === job ? "Running…" : "Run Now"}
            </Button>
          </div>
        );
      })}
    </div>
  );
}
