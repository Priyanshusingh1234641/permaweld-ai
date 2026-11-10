@echo off
:: MASTER TASK v3, Item 8e (2026-11-10) — moved to legacy/, dead/unregistered
:: (confirmed via a live schtasks query: no "PermaweldDailyAlert" task exists;
:: see PRODUCTION_READINESS_AUDIT.md). The python.exe path below was broken —
:: it pointed at a different machine/user ("LENOVO") than this one ("rajpu") —
:: fixed to this repo's real venv so the script is still genuinely runnable
:: for reference, not deleted. LIVE_SEND_ENABLED still gates every real send
:: (default off) regardless of whether this is ever run again.
cd /d C:\Users\rajpu\Desktop\permaweld_ai
set PYTHONPATH=C:\Users\rajpu\Desktop\permaweld_ai
"C:\Users\rajpu\Desktop\permaweld_ai\.venv\Scripts\python.exe" C:\Users\rajpu\Desktop\permaweld_ai\legacy\run_daily_alerts.py >> C:\Users\rajpu\Desktop\permaweld_ai\logs\alert_run.log 2>&1
