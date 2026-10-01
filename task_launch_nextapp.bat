@echo off
REM Production Finalization Plan Phase A — Scheduled Task action target
REM for PermaweldNextApp. Invokes node.exe directly on next's real CLI
REM entry point (the same final command the live "npm start" -> "next
REM start" chain already resolves to), bypassing npm's own wrapper layer
REM for the same reason given in task_launch_express.bat.
cd /d C:\Users\rajpu\Desktop\permaweld_ai\next-app
"C:\Program Files\nodejs\node.exe" node_modules\next\dist\bin\next start >> "C:\Users\rajpu\Desktop\permaweld_ai\logs\nextapp_task.log" 2>&1
