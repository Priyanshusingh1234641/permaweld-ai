"use client";
import { Activity, GaugeCircle, Gauge, ListChecks } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useAutomationStatus } from "@/hooks/use-automation-status";
import { useAllSchedulerStatus, useAutomationConfig, useSchedules } from "@/hooks/use-settings";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Reveal } from "@/components/motion/stagger";
import { KillSwitchPanel } from "@/components/automation/kill-switch-panel";
import { ComponentHealthGrid } from "@/components/automation/component-health-grid";
import { CircuitBreakerList } from "@/components/automation/circuit-breaker-list";
import { FailureList } from "@/components/automation/failure-list";
import { ScheduledJobsList } from "@/components/automation/scheduled-jobs-list";
import { HealthBadge } from "@/components/ui/badge";
import { formatRelativeTime } from "@/lib/utils/format";

function AutomationCenterContent() {
  usePageHeader("Automation Center", "Live health, kill switch, and reliability controls for the automation layer");
  const { data, isLoading, isError, refetch } = useAutomationStatus();
  // Phase 63 — a separate, independent query: this section's data comes
  // from the Express-side scheduler registry, not the FastAPI operations
  // aggregation the rest of this page reads, so a failure here must never
  // block the primary health view above from rendering.
  const schedulerJobs = useAllSchedulerStatus();
  // Phase 64 — a third, independent query for the same reason: a failure
  // here must never block the jobs list itself from rendering. The list
  // falls back to its own fail-open default (enabled) when this hasn't
  // loaded yet, matching automation_config.py's own fail-open philosophy.
  const automationConfig = useAutomationConfig();
  // MASTER TASK v4, Phase 8 — centralized schedule-time config, same
  // "independent query, never blocks the rest of the page" treatment as
  // schedulerJobs/automationConfig above.
  const schedules = useSchedules();

  if (isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <CardSkeleton key={i} variant="shimmer" />
        ))}
      </div>
    );
  }

  if (isError || !data) {
    return <ErrorState description="Could not load automation status from the backend." onRetry={() => refetch()} />;
  }

  return (
    // UI-match pass (app-wide rollout, batch 4) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change — the Kill Switch panel and every other safety-critical
    // control below is untouched, same component, same props, same
    // logic, only its surrounding color tokens repaint.
    <div className="ai-workspace space-y-6">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Reveal index={0}>
          <Card>
            <CardContent className="flex items-center justify-between p-5">
              <div>
                <p className="text-xs font-medium tracking-wide text-muted-foreground">System Status</p>
                <div className="mt-2">
                  <HealthBadge status={data.system_status} />
                </div>
              </div>
              <GaugeCircle className="size-5 text-muted-foreground" />
            </CardContent>
          </Card>
        </Reveal>
        <Reveal index={1}>
          <MetricCard label="Active Workflows" value={data.active_workflows} numericValue={data.active_workflows} icon={Activity} />
        </Reveal>
        <Reveal index={2}>
          <MetricCard
            label="Failed Workflows"
            value={data.failed_workflows}
            numericValue={data.failed_workflows}
            icon={ListChecks}
            tone={data.failed_workflows > 0 ? "warning" : "neutral"}
          />
        </Reveal>
        <Reveal index={3}>
          <MetricCard
            label="Last Activity"
            value={data.last_activity ? formatRelativeTime(data.last_activity) : "No activity yet"}
            icon={Gauge}
          />
        </Reveal>
      </div>

      {/* Master task Part 4 — Reveal here is a purely visual entrance
          wrapper (no prop/behavior change) around the SAME, untouched
          KillSwitchPanel — this safety-critical control's own component,
          props, and logic are not modified in any way. */}
      <Reveal index={4}>
        <KillSwitchPanel status={data.kill_switch} />
      </Reveal>

      <Reveal index={5}>
        <Card>
          <CardHeader>
            <CardTitle>Component Health</CardTitle>
            <CardDescription>Real checks against each automation component — never a hardcoded status.</CardDescription>
          </CardHeader>
          <CardContent>
            <ComponentHealthGrid components={data.component_health} />
          </CardContent>
        </Card>
      </Reveal>

      <Reveal index={6}>
        <Card>
          <CardHeader>
            <CardTitle>Scheduled Jobs</CardTitle>
            <CardDescription>
              Every registered cron job — status, last run, and last result. No &quot;next run&quot; is shown for a job that
              does not compute one; that is left honestly blank rather than estimated.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {schedulerJobs.isLoading ? (
              <CardSkeleton variant="shimmer" />
            ) : schedulerJobs.isError || !schedulerJobs.data ? (
              <ErrorState description="Could not load scheduled job status." onRetry={() => schedulerJobs.refetch()} />
            ) : (
              <ScheduledJobsList jobs={schedulerJobs.data.jobs} config={automationConfig.data?.jobs} schedules={schedules.data?.schedules} />
            )}
          </CardContent>
        </Card>
      </Reveal>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Reveal index={7}>
          <Card>
            <CardHeader>
              <CardTitle>Circuit Breakers</CardTitle>
              <CardDescription>One breaker per agent — opens after repeated dispatch failures.</CardDescription>
            </CardHeader>
            <CardContent>
              <CircuitBreakerList breakers={data.circuit_breakers} />
            </CardContent>
          </Card>
        </Reveal>

        <Reveal index={8}>
          <Card>
            <CardHeader>
              <CardTitle>Rate Limiting</CardTitle>
              <CardDescription>In-process limits on automation-triggering actions.</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="space-y-2">
                {Object.entries(data.event_rate_limits).map(([name, info]) => (
                  <div key={name} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
                    <span className="capitalize text-foreground">{name.replace(/_/g, " ")}</span>
                    <span className="tabular-nums text-muted-foreground">
                      {info.limit} / {info.window_seconds}s
                    </span>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        </Reveal>
      </div>

      <Reveal index={9}>
        <Card>
          <CardHeader>
            <CardTitle>Recent Failures</CardTitle>
            <CardDescription>
              {data.failure_summary.total_failures} tracked this process — {data.failure_summary.recoverable_count} retried,{" "}
              {data.failure_summary.non_recoverable_count} not retryable.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <FailureList failures={data.recent_failures} />
          </CardContent>
        </Card>
      </Reveal>

      {Object.keys(data.data_quality_summary).length > 0 && (
        <Reveal index={10}>
          <Card>
            <CardHeader>
              <CardTitle>Data Quality Summary (recent workflow runs)</CardTitle>
            </CardHeader>
            <CardContent className="flex gap-3">
              {Object.entries(data.data_quality_summary).map(([quality, count]) => (
                <div key={quality} className="rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
                  <span className="font-medium text-foreground">{count}</span>{" "}
                  <span className="text-muted-foreground">{quality}</span>
                </div>
              ))}
            </CardContent>
          </Card>
        </Reveal>
      )}
    </div>
  );
}

export default function AutomationCenterPage() {
  return (
    <RequireRole allow={["md"]}>
      <AutomationCenterContent />
    </RequireRole>
  );
}
