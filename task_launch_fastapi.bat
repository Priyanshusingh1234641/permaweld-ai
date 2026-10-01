@echo off
REM Production Finalization Plan Phase A — Scheduled Task action target
REM for PermaweldFastAPI. Invokes the venv's launcher stub exactly as
REM today's live process does (see FASTAPI_PROCESS_INVESTIGATION.md —
REM this stub spawns a child interpreter as its own child process; both
REM are required, and Task Scheduler's own stop/restart action on this
REM .bat's process tree is the only supported way to manage it, never a
REM manually-identified inner PID).
cd /d C:\Users\rajpu\Desktop\permaweld_ai\fastapi_service
"C:\Users\rajpu\Desktop\permaweld_ai\.venv\Scripts\python.exe" -m uvicorn main:app --host 127.0.0.1 --port 8000 >> "C:\Users\rajpu\Desktop\permaweld_ai\logs\fastapi_task.log" 2>&1
