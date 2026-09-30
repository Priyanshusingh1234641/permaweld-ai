@echo off
:: Permaweld Auto Backup — Task Scheduler Setup
::
:: Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md E2):
:: the audit found this task was never actually registered on the real
:: machine — confirmed live via `schtasks /query`, despite this script
:: existing and every doc assuming it had been run. Two real bugs are
:: fixed here at the same time, not just "re-run the same script":
::   1. /tr used a bare "python ..." command. That resolves via PATH —
::      which is looked up differently for the SYSTEM account than for an
::      interactive user, and was never actually verified to resolve to a
::      working interpreter for SYSTEM on this machine. Now uses the
::      project's own venv interpreter by its full, unambiguous path.
::   2. /ru SYSTEM requires this script to be run elevated (as
::      Administrator) just to REGISTER the task, and this remediation
::      pass has no way to confirm that elevation is available/approved
::      here. Switched to registering the task for the CURRENT user (no
::      /ru), which does not require elevation and needs no stored
::      credential — the tradeoff (documented, not hidden) is that this
::      task only runs while that user has an active Windows session, not
::      if the machine is fully logged out. That is an acceptable,
::      explicit tradeoff for a small-business single-operator machine; if
::      true logged-out execution is ever required, re-add /ru SYSTEM
::      /rp <password> with an operator's explicit, in-person approval.

echo ================================================
echo   PERMAWELD AUTO BACKUP — Task Scheduler Setup
echo ================================================
echo.

set TASK_NAME=PermaweldDailyBackup
set VENV_PYTHON=C:\Users\rajpu\Desktop\permaweld_ai\.venv\Scripts\python.exe
set SCRIPT_PATH=C:\Users\rajpu\Desktop\permaweld_ai\backup_system.py
set RUN_TIME=23:00

if not exist "%VENV_PYTHON%" (
    echo ERROR: venv Python not found at %VENV_PYTHON%
    pause
    exit /b 1
)

schtasks /delete /tn "%TASK_NAME%" /f >nul 2>&1

schtasks /create ^
  /tn "%TASK_NAME%" ^
  /tr "\"%VENV_PYTHON%\" \"%SCRIPT_PATH%\"" ^
  /sc daily ^
  /st %RUN_TIME% ^
  /rl LIMITED ^
  /f

if errorlevel 1 (
    echo ERROR: Task registration failed. See the schtasks output above.
    pause
    exit /b 1
)

echo.
echo ================================================
echo   SUCCESS! Backup scheduled daily at 11:00 PM
echo ================================================
echo.
echo Registered for the current user — runs while this user has an active
echo Windows session (see the comment at the top of this file for why).
echo Verify with:  schtasks /query /tn "%TASK_NAME%" /v /fo LIST
echo.
echo Backups saved to:
echo   Primary:   C:\Users\rajpu\Desktop\permaweld_ai\backups\
echo   Secondary: D:\PermaweldBackups\  (a separate disk)
echo Retention: anything older than 30 CALENDAR days is removed from both.
echo.
pause