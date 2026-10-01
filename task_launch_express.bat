@echo off
REM Production Finalization Plan Phase A — Scheduled Task action target
REM for PermaweldExpress. Invokes node.exe directly on the built entry
REM point, bypassing "npm start" (which spawns the real process as a
REM child of npm-cli.js) — the same category of extra wrapper layer the
REM FastAPI investigation flagged as worth avoiding where it's simple and
REM safe to do so. Deliberately does NOT set NODE_ENV=production — that
REM activation is gated on the TLS cutover (PRODUCTION_FINALIZATION_PLAN.md
REM §3.4 Phase 3), not yet approved. This matches today's actual live
REM command exactly.
cd /d C:\Users\rajpu\Desktop\permaweld_ai\server
"C:\Program Files\nodejs\node.exe" dist\index.js >> "C:\Users\rajpu\Desktop\permaweld_ai\logs\express_task.log" 2>&1
