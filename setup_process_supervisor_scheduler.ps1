# Production Finalization Plan Phase A — registers the three
# auto-restart-on-crash Scheduled Tasks (PermaweldFastAPI, PermaweldExpress,
# PermaweldNextApp). Current-user context, no admin elevation required —
# same pattern already proven for PermaweldDailyBackup/PermaweldHealthCheck.
#
# AtLogOn is the ONLY trigger — registering this does not run anything;
# Windows does not retroactively fire an AtLogOn trigger for a session
# that is already logged in. Bringing the real, currently-running
# Express/FastAPI/next-app processes under this supervision is Stage 3 of
# PRODUCTION_FINALIZATION_PLAN.md §4 and requires separate approval — this
# script does not do that.
#
# -MultipleInstances IgnoreNew: if a trigger ever fires while the task is
# already believed running, Task Scheduler refuses to launch a second
# instance rather than relying on the app's own port-bind failure as the
# only safeguard (PRODUCTION_FINALIZATION_PLAN.md / FASTAPI_PROCESS_INVESTIGATION.md
# requirement: never let a second instance start on the same port).

$tasks = @(
  @{ Name = "PermaweldFastAPI"; Script = "C:\Users\rajpu\Desktop\permaweld_ai\task_launch_fastapi.bat" },
  @{ Name = "PermaweldExpress"; Script = "C:\Users\rajpu\Desktop\permaweld_ai\task_launch_express.bat" },
  @{ Name = "PermaweldNextApp"; Script = "C:\Users\rajpu\Desktop\permaweld_ai\task_launch_nextapp.bat" }
)

foreach ($t in $tasks) {
  $action   = New-ScheduledTaskAction -Execute $t.Script
  $trigger  = New-ScheduledTaskTrigger -AtLogOn
  $settings = New-ScheduledTaskSettingsSet `
    -RestartCount 3 `
    -RestartInterval (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit ([TimeSpan]::Zero)

  Register-ScheduledTask -TaskName $t.Name -Action $action -Trigger $trigger -Settings $settings `
    -Description "Production Finalization Plan Phase A - auto-restart-on-crash, current-user context, no admin required." `
    -Force
}
