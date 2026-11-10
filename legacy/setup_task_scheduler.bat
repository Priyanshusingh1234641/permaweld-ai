@echo off
:: Permaweld Auto Alert — Windows Task Scheduler Setup
:: Run as Administrator!
:: Double-click karo ya PowerShell mein run karo as Admin
::
:: MASTER TASK v3, Item 8e (2026-11-10) — moved to legacy/, dead/unregistered:
:: a live schtasks query confirmed no "PermaweldDailyAlert" task has ever
:: actually been created on this machine (only PermaweldDailyBackup/Express/
:: FastAPI/HealthCheck/NextApp exist) — this setup script was apparently
:: never run, or was run then superseded by the newer task suite. SCRIPT_PATH
:: below updated to match the file's new legacy/ location. LIVE_SEND_ENABLED
:: still gates every real send (default off) even if this is ever run.

echo ================================================
echo   PERMAWELD AUTO ALERT — Task Scheduler Setup
echo ================================================
echo.

:: Task details
set TASK_NAME=PermaweldDailyAlert
set SCRIPT_PATH=C:\Users\rajpu\Desktop\permaweld_ai\legacy\run_daily_alerts.py
set PYTHON_PATH=python
set RUN_TIME=10:05

:: Check if Python exists
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found! Install Python first.
    pause
    exit /b 1
)

:: Delete old task if exists
schtasks /delete /tn "%TASK_NAME%" /f >nul 2>&1

:: Create new task
schtasks /create ^
  /tn "%TASK_NAME%" ^
  /tr "python %SCRIPT_PATH%" ^
  /sc daily ^
  /st %RUN_TIME% ^
  /ru SYSTEM ^
  /rl HIGHEST ^
  /f

if errorlevel 1 (
    echo.
    echo ERROR: Task creation failed!
    echo Please run this script as Administrator.
    echo Right-click the .bat file and select "Run as administrator"
    pause
    exit /b 1
)

echo.
echo ================================================
echo   SUCCESS! Task Scheduler setup complete.
echo ================================================
echo.
echo Task Name  : %TASK_NAME%
echo Schedule   : Daily at %RUN_TIME% AM
echo Script     : %SCRIPT_PATH%
echo.
echo The system will automatically send alert emails
echo every day at 10:05 AM to MD email.
echo.
echo To verify: Open Task Scheduler ^> Task Scheduler Library
echo Look for: %TASK_NAME%
echo.
pause