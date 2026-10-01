import { CalendarClock } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/shared/state-views";
import { formatRelativeTime } from "@/lib/utils/format";
import type { SchedulerJobEntry } from "@/types/settings";

// Phase 63 — the Automation Center's "Scheduled Jobs" section. Purely a
// read-only display over GET /api/scheduler/status/all (8 real,
// already-running cron schedulers, 5 of which had no status surface
// anywhere before this phase — see that route's own comment). No "next
// run" column: none of the underlying schedulers compute one today, and
// showing a guessed time would contradict this app's own "never fabricate
// data" rule — the schedule (cron expression) is shown instead, honestly.
function resultVariant(lastResult: unknown): "success" | "danger" | "warning" | "neutral" {
  if (lastResult === "success" || lastResult === "completed") return "success";
  if (lastResult === "error") return "danger";
  if (lastResult === "skipped" || lastResult === "partial_error") return "warning";
  return "neutral";
}

export function ScheduledJobsList({ jobs }: { jobs: SchedulerJobEntry[] }) {
  if (jobs.length === 0) {
    return <EmptyState icon={CalendarClock} title="No scheduled jobs reported" description="The scheduler status endpoint returned no jobs." />;
  }
  return (
    <div className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
      {jobs.map((job) => (
        <div key={job.key} className="flex items-center justify-between gap-4 px-4 py-3">
          <div className="min-w-0">
            <p className="text-sm font-medium text-foreground">{job.label}</p>
            <p className="truncate text-xs text-muted-foreground">
              Schedule: <span className="font-mono">{job.schedule}</span>
              {job.status.lastRun && <> · Last run {formatRelativeTime(job.status.lastRun)}</>}
              {job.status.lastError && <> · {job.status.lastError}</>}
            </p>
          </div>
          <Badge variant={job.status.lastRun ? resultVariant(job.status.lastResult) : "neutral"}>
            {job.status.lastResult ? String(job.status.lastResult) : job.status.lastRun ? "ran" : "not yet run"}
          </Badge>
        </div>
      ))}
    </div>
  );
}
