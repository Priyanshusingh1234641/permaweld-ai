# Production Finalization Plan §4.4, Phase B — Permanent Windows Service
# supervision via NSSM.
#
# STATUS: PREPARED, NOT EXECUTED. Requires (1) administrator credentials
# — confirmed NOT available to the current session
# (IsInRole(Administrator) = False; `rajpu` is not a member of the local
# Administrators group), and (2) NSSM itself installed — confirmed NOT
# present anywhere on this machine. Neither gate was bypassed; this
# script exists so that whoever has admin access can run it directly,
# without having to re-derive the correct configuration.
#
# Mirrors the already-registered, already-live-tested Scheduled Tasks
# (task_launch_*.bat / task_*.xml, see PRODUCTION_RECOVERY_TEST_REPORT.md)
# as closely as possible — same working directories, same commands, same
# "NODE_ENV=production NOT set for Express yet" decision (gated on the
# still-unapproved TLS cutover; see PRODUCTION_FINALIZATION_PLAN.md §3).
#
# Deliberately bypasses the task_launch_*.bat wrapper files for THIS
# mechanism specifically: NSSM is designed to directly supervise a target
# executable (with its own AppStdout/AppStderr/AppExit/AppRestartDelay
# handling) — wrapping it in another cmd.exe/.bat layer here would add a
# fourth process-tree level for FastAPI (NSSM -> cmd -> venv stub -> real
# interpreter) for no benefit, when NSSM's own direct-launch + native
# logging already does everything the .bat was doing.
#
# Run this AS ADMINISTRATOR, after installing NSSM (download from
# https://nssm.cc/ — a direct download requires its own separate
# approval; not done by this script or by the agent that wrote it).

$nssm = "nssm.exe"   # adjust to the full path NSSM was actually installed to

# ── PermaweldFastAPI ─────────────────────────────────────────────────
& $nssm install PermaweldFastAPI "C:\Users\rajpu\Desktop\permaweld_ai\.venv\Scripts\python.exe" "-m uvicorn main:app --host 127.0.0.1 --port 8000"
& $nssm set PermaweldFastAPI AppDirectory "C:\Users\rajpu\Desktop\permaweld_ai\fastapi_service"
& $nssm set PermaweldFastAPI AppStdout "C:\Users\rajpu\Desktop\permaweld_ai\logs\fastapi_service_nssm.log"
& $nssm set PermaweldFastAPI AppStderr "C:\Users\rajpu\Desktop\permaweld_ai\logs\fastapi_service_nssm.log"
& $nssm set PermaweldFastAPI AppRotateFiles 1
& $nssm set PermaweldFastAPI AppRotateOnline 1
& $nssm set PermaweldFastAPI AppRotateBytes 10485760
& $nssm set PermaweldFastAPI AppExit Default Restart
& $nssm set PermaweldFastAPI AppRestartDelay 2000
& $nssm set PermaweldFastAPI Start SERVICE_AUTO_START
& $nssm set PermaweldFastAPI DisplayName "Permaweld FastAPI Service"
& $nssm set PermaweldFastAPI Description "Permaweld AI FastAPI backend (agent_core). Auto-restart on crash, auto-start on boot. Loopback-only (127.0.0.1:8000), unchanged from today's live config."

# ── PermaweldExpress ──────────────────────────────────────────────────
# NODE_ENV=production is deliberately NOT set here (AppEnvironmentExtra
# omitted) — matches today's live config exactly. Setting it is gated on
# the TLS cutover (PRODUCTION_FINALIZATION_PLAN.md §3.4 Phase 3), which
# has not been approved. Add it here only as part of that same approved
# change, not before.
& $nssm install PermaweldExpress "C:\Program Files\nodejs\node.exe" "dist\index.js"
& $nssm set PermaweldExpress AppDirectory "C:\Users\rajpu\Desktop\permaweld_ai\server"
& $nssm set PermaweldExpress AppStdout "C:\Users\rajpu\Desktop\permaweld_ai\logs\express_nssm.log"
& $nssm set PermaweldExpress AppStderr "C:\Users\rajpu\Desktop\permaweld_ai\logs\express_nssm.log"
& $nssm set PermaweldExpress AppRotateFiles 1
& $nssm set PermaweldExpress AppRotateOnline 1
& $nssm set PermaweldExpress AppRotateBytes 10485760
& $nssm set PermaweldExpress AppExit Default Restart
& $nssm set PermaweldExpress AppRestartDelay 2000
& $nssm set PermaweldExpress Start SERVICE_AUTO_START
& $nssm set PermaweldExpress DisplayName "Permaweld Express API"
& $nssm set PermaweldExpress Description "Permaweld AI Express API gateway. Auto-restart on crash, auto-start on boot. NODE_ENV=production intentionally not set - gated on the TLS cutover, not yet approved."

# ── PermaweldNextApp ──────────────────────────────────────────────────
# Still "next start" (plain HTTP on :3000) — NOT server.js/HTTPS. Update
# this Application line to server.js (with PORT/HTTPS_PORT/NODE_ENV set
# via AppEnvironmentExtra) only as part of the approved TLS cutover.
& $nssm install PermaweldNextApp "C:\Program Files\nodejs\node.exe" "node_modules\next\dist\bin\next start"
& $nssm set PermaweldNextApp AppDirectory "C:\Users\rajpu\Desktop\permaweld_ai\next-app"
& $nssm set PermaweldNextApp AppStdout "C:\Users\rajpu\Desktop\permaweld_ai\logs\nextapp_nssm.log"
& $nssm set PermaweldNextApp AppStderr "C:\Users\rajpu\Desktop\permaweld_ai\logs\nextapp_nssm.log"
& $nssm set PermaweldNextApp AppRotateFiles 1
& $nssm set PermaweldNextApp AppRotateOnline 1
& $nssm set PermaweldNextApp AppRotateBytes 10485760
& $nssm set PermaweldNextApp AppExit Default Restart
& $nssm set PermaweldNextApp AppRestartDelay 2000
& $nssm set PermaweldNextApp Start SERVICE_AUTO_START
& $nssm set PermaweldNextApp DisplayName "Permaweld Next.js Frontend"
& $nssm set PermaweldNextApp Description "Permaweld AI Next.js frontend (next start, plain HTTP :3000). Auto-restart on crash, auto-start on boot. Still HTTP - TLS cutover not yet approved."

Write-Host ""
Write-Host "All three NSSM services configured. Verify with:"
Write-Host "  Get-Service Permaweld*"
Write-Host "  nssm status PermaweldFastAPI / PermaweldExpress / PermaweldNextApp"
Write-Host ""
Write-Host "Do NOT start these services yet if the equivalent Scheduled Task"
Write-Host "is already running the same process (port conflict). Stop the"
Write-Host "Scheduled-Task-launched instance first (with approval, during a"
Write-Host "maintenance window), THEN 'nssm start <ServiceName>', THEN verify"
Write-Host "health before removing the Scheduled Task (PRODUCTION_FINALIZATION_PLAN.md"
Write-Host "safety requirement: do not remove Scheduled Tasks until the"
Write-Host "replacement Windows Services are verified)."
