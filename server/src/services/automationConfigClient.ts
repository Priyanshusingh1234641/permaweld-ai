import { pyClient } from "./pyClient";

// Phase 64 — thin client every scheduler (server/src/services/*Scheduler.ts)
// uses to check its own enabled/disabled flag before doing real work. The
// actual store lives in Python (agent_core/operations/automation_config.py)
// — see that file's own docstring for why — reached here through the
// SAME role="md"/username="scheduler" trusted-internal-caller convention
// every scheduler already uses for its real FastAPI calls (e.g.
// alertObservationScheduler.ts's own observeAlerts()), not a new auth path.
//
// Fails OPEN (treated as enabled) on any error — a transient network
// hiccup checking this flag must never silently disable an automation
// nobody asked to disable, the same fail-open philosophy
// schedulerLock.ts's own acquireSchedulerLock() and the Kill Switch's
// existing callers already use elsewhere in this codebase.
export async function isJobEnabled(jobKey: string): Promise<boolean> {
  try {
    const data = await pyClient.post<{ jobs: Record<string, { enabled: boolean }> }>("/agent-core/operations/automation-config", {
      role: "md",
    });
    const config = data.jobs?.[jobKey];
    return config ? config.enabled !== false : true;
  } catch (err: any) {
    console.warn(`[automationConfigClient] Could not check enabled state for '${jobKey}' (${err.message}) — proceeding as enabled.`);
    return true;
  }
}
