@echo off
REM Permaweld AI — Health Monitor Scheduler Setup
REM
REM Production Readiness Remediation — Step 5, HEALTH MONITORING.
REM Registers a Windows Scheduled Task that runs health_monitor.py every
REM 5 minutes. Mirrors setup_backup_scheduler.bat's own reasoning exactly:
REM
REM   - Uses the project's .venv interpreter explicitly (a bare `python`
REM     resolves to a different, dependency-incomplete global interpreter
REM     in this environment).
REM   - Registered for the CURRENT USER (no /ru SYSTEM), so no admin
REM     elevation or stored credential is required to create the task.
REM     Trade-off: this task only runs while the user has an active
REM     Windows session — same trade-off already accepted and documented
REM     for PermaweldDailyBackup. If truly-unattended (logged-out)
REM     execution is ever approved, re-register with:
REM       /ru SYSTEM /rp <password> /rl HIGHEST
REM
REM Safe to re-run — schtasks /create /f overwrites any existing task of
REM the same name rather than erroring.

set VENV_PYTHON=C:\Users\rajpu\Desktop\permaweld_ai\.venv\Scripts\python.exe
set SCRIPT_PATH=C:\Users\rajpu\Desktop\permaweld_ai\health_monitor.py

if not exist "%VENV_PYTHON%" (
    echo ERROR: venv Python not found at %VENV_PYTHON%
    echo Run this from a machine with the project's .venv already set up.
    exit /b 1
)

schtasks /create /tn "PermaweldHealthCheck" ^
  /tr "\"%VENV_PYTHON%\" \"%SCRIPT_PATH%\"" ^
  /sc minute /mo 5 ^
  /rl LIMITED ^
  /f

if %ERRORLEVEL% EQU 0 (
    echo.
    echo Health monitor scheduled task created successfully.
    echo   - Runs health_monitor.py every 5 minutes via: %VENV_PYTHON%
    echo   - Polls Express /health, FastAPI /health + /health/ready, next-app TCP:3000
    echo   - Alerts only on a state CHANGE (healthy-^>down, down-^>recovered) via
    echo     alerts/alert_agent.py's existing Gmail-SMTP AlertAgent — no new
    echo     alerting channel was built.
    echo   - Logs: logs\health_monitor_log.txt   State: logs\health_monitor_state.json
    echo.
    echo Verify with: schtasks /query /tn "PermaweldHealthCheck" /v /fo LIST
) else (
    echo.
    echo ERROR: Failed to create scheduled task. See output above.
)
