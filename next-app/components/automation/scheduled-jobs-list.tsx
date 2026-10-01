"use client";
import * as React from "react";
import { CalendarClock, ChevronDown, ChevronRight, Play } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose } from "@/components/ui/dialog";
import { EmptyState } from "@/components/shared/state-views";
import { useRunScheduledJobByKeyMutation, useSetAutomationConfigMutation } from "@/hooks/use-settings";
import { formatDateTime, formatRelativeTime } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";
import type { AutomationJobConfig, SchedulerJobEntry } from "@/types/settings";

// Phase 63 — the Automation Center's "Scheduled Jobs" section. Originally
// purely a read-only display over GET /api/scheduler/status/all (8 real,
// already-running cron schedulers, 5 of which had no status surface
// anywhere before this phase). No "next run" column: none of the
// underlying schedulers compute one today, and showing a guessed time
// would contradict this app's own "never fabricate data" rule — the
// schedule (cron expression) is shown instead, honestly.
//
// Phase 64 — adds real, backend-connected controls: a pause/resume toggle
// (agent_core/operations/automation_config.py via
// /api/agent-core/operations/automation-config/set) and a manual "Run Now"
// button (/api/scheduler/run-job/:key) for every one of the 10 job keys —
// both already enforced server-side (md-only, overlap-guarded, and a
// disabled job already refuses to run via any route, including this one).
// Both are consequential actions and both require an explicit confirm
// dialog, the same pattern this page's own Kill Switch panel already uses
// — never a bare click-and-done toggle or button.
function resultVariant(lastResult: unknown): "success" | "danger" | "warning" | "neutral" {
  if (lastResult === "success" || lastResult === "completed") return "success";
  if (lastResult === "error") return "danger";
  if (lastResult === "skipped" || lastResult === "partial_error") return "warning";
  return "neutral";
}

interface HistoryEntry {
  startedAt?: string;
  result?: string;
  reason?: string;
  error?: string;
  [key: string]: unknown;
}

function JobHistory({ history }: { history: HistoryEntry[] }) {
  const [open, setOpen] = React.useState(false);
  if (!history.length) return null;
  return (
    <div className="mt-1">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        {open ? <ChevronDown className="size-3" /> : <ChevronRight className="size-3" />}
        Run history ({history.length})
      </button>
      {open && (
        <ul className="mt-1 space-y-1 border-l border-border pl-3">
          {history.map((entry, i) => (
            <li key={i} className="text-xs text-muted-foreground">
              <span className="font-mono">{entry.startedAt ? formatDateTime(entry.startedAt) : "—"}</span>{" "}
              <Badge variant={resultVariant(entry.result)} className="ml-1">
                {String(entry.result ?? "unknown")}
              </Badge>
              {(entry.reason || entry.error) && <span className="ml-1">— {entry.reason ?? entry.error}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function JobRow({ job, config }: { job: SchedulerJobEntry; config?: AutomationJobConfig }) {
  const setConfig = useSetAutomationConfigMutation();
  const runNow = useRunScheduledJobByKeyMutation();
  const [toggleDialogOpen, setToggleDialogOpen] = React.useState(false);
  const [runDialogOpen, setRunDialogOpen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const enabled = config?.enabled ?? true; // fail-open, matching the backend's own default
  const history = Array.isArray(job.status.history) ? (job.status.history as HistoryEntry[]) : [];

  async function handleToggleConfirm() {
    setError(null);
    try {
      await setConfig.mutateAsync({ jobKey: job.key, enabled: !enabled });
      setToggleDialogOpen(false);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  async function handleRunConfirm() {
    setError(null);
    try {
      await runNow.mutateAsync(job.key);
      setRunDialogOpen(false);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <div className="flex flex-col gap-2 px-4 py-3">
      <div className="flex items-center justify-between gap-4">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <p className="text-sm font-medium text-foreground">{job.label}</p>
            {!enabled && (
              <Badge variant="warning">Paused</Badge>
            )}
          </div>
          <p className="truncate text-xs text-muted-foreground">
            Schedule: <span className="font-mono">{job.schedule}</span>
            {job.status.lastRun && <> · Last run {formatRelativeTime(job.status.lastRun)}</>}
            {job.status.lastError && <> · {job.status.lastError}</>}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <Badge variant={job.status.lastRun ? resultVariant(job.status.lastResult) : "neutral"}>
            {job.status.lastResult ? String(job.status.lastResult) : job.status.lastRun ? "ran" : "not yet run"}
          </Badge>

          <Dialog open={runDialogOpen} onOpenChange={setRunDialogOpen}>
            <Button
              variant="outline"
              size="sm"
              disabled={!enabled}
              title={enabled ? "Run this automation now" : "Enable this automation first"}
              onClick={() => {
                setError(null);
                setRunDialogOpen(true);
              }}
            >
              <Play className="size-3" />
              Run now
            </Button>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Run &quot;{job.label}&quot; now?</DialogTitle>
                <DialogDescription>
                  This triggers a real, immediate run of this automation, outside its normal schedule. It uses the
                  same overlap and Kill Switch protection as the scheduled run.
                </DialogDescription>
              </DialogHeader>
              {error && <p className="mt-2 text-sm text-danger">{error}</p>}
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline">Cancel</Button>
                </DialogClose>
                <Button onClick={handleRunConfirm} disabled={runNow.isPending}>
                  {runNow.isPending ? "Running…" : "Confirm run now"}
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>

          <Dialog open={toggleDialogOpen} onOpenChange={setToggleDialogOpen}>
            <div
              className="flex items-center gap-1.5"
              title={enabled ? "Pause this automation" : "Resume this automation"}
            >
              <Switch
                checked={enabled}
                onClick={(e) => {
                  e.preventDefault();
                  setError(null);
                  setToggleDialogOpen(true);
                }}
              />
            </div>
            <DialogContent>
              <DialogHeader>
                <DialogTitle>{enabled ? "Pause" : "Resume"} &quot;{job.label}&quot;?</DialogTitle>
                <DialogDescription>
                  {enabled
                    ? "This automation will no longer run on its schedule, and manual \"Run now\" will be blocked, until it is resumed."
                    : "This automation will resume running on its normal schedule, and manual \"Run now\" will be allowed again."}
                </DialogDescription>
              </DialogHeader>
              {error && <p className="mt-2 text-sm text-danger">{error}</p>}
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline">Cancel</Button>
                </DialogClose>
                <Button
                  variant={enabled ? "destructive" : "default"}
                  onClick={handleToggleConfirm}
                  disabled={setConfig.isPending}
                >
                  {setConfig.isPending ? "Applying…" : enabled ? "Confirm pause" : "Confirm resume"}
                </Button>
              </DialogFooter>
            </DialogContent>
          </Dialog>
        </div>
      </div>
      <JobHistory history={history} />
    </div>
  );
}

export function ScheduledJobsList({
  jobs,
  config,
}: {
  jobs: SchedulerJobEntry[];
  config?: Record<string, AutomationJobConfig>;
}) {
  if (jobs.length === 0) {
    return <EmptyState icon={CalendarClock} title="No scheduled jobs reported" description="The scheduler status endpoint returned no jobs." />;
  }
  return (
    <div className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
      {jobs.map((job) => (
        <JobRow key={job.key} job={job} config={config?.[job.key]} />
      ))}
    </div>
  );
}
