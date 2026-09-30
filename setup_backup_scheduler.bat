@echo off
:: Permaweld Auto Backup — Task Scheduler Setup
:: Run as Administrator!

echo ================================================
echo   PERMAWELD AUTO BACKUP — Task Scheduler Setup
echo ================================================
echo.

set TASK_NAME=PermaweldDailyBackup
set SCRIPT_PATH=C:\Users\rajpu\Desktop\permaweld_ai\backup_system.py
set RUN_TIME=23:00

python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found!
    pause
    exit /b 1
)

schtasks /delete /tn "%TASK_NAME%" /f >nul 2>&1

schtasks /create ^
  /tn "%TASK_NAME%" ^
  /tr "python %SCRIPT_PATH%" ^
  /sc daily ^
  /st %RUN_TIME% ^
  /ru SYSTEM ^
  /rl HIGHEST ^
  /f

if errorlevel 1 (
    echo ERROR: Run as Administrator!
    pause
    exit /b 1
)

echo.
echo ================================================
echo   SUCCESS! Backup scheduled daily at 11:00 PM
echo ================================================
echo.
echo Backups saved to: C:\Users\rajpu\Desktop\permaweld_ai\backups\
echo Keeps last 30 days backups automatically
echo.
pause