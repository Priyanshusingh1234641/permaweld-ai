"""MD Morning Briefing — MASTER TASK v3, Part 6.

Pure function only — no I/O here. `build_spoken_morning_briefing()`
condenses the SAME deterministic `build_daily_briefing()` sections dict
(`fastapi_service/services/daily_summary.py`, already composed from four
real dispatched agents — sales/outstanding/stock/risks) into one short,
speakable paragraph, the same "counts + top items, never the full text"
brevity rule `next-app/lib/domain/alert-center.ts::buildAlertCenterSpokenSummary`
already uses for the Alert Center's own voice summary. Nothing here
recomputes or invents a figure — every sentence is copied verbatim (or a
short prefix of it) from `briefing["sections"]`, which itself only ever
contains fields already present in the four agents' own results.
"""
from __future__ import annotations

from typing import Any


def build_spoken_morning_briefing(briefing: dict[str, Any]) -> str:
    """`briefing` is `build_daily_briefing()`'s own return value. Returns
    a short paragraph, never the full multi-line text — a caller wanting
    the full detail already has `briefing["sections"]` itself (also
    returned alongside this by the service layer, never dropped)."""
    sections = briefing.get("sections") or {}
    parts: list[str] = ["Good morning. Here is your business briefing."]

    sales_lines = sections.get("sales") or []
    if sales_lines:
        parts.append(sales_lines[0])

    outstanding_lines = sections.get("outstanding") or []
    if outstanding_lines:
        parts.append(outstanding_lines[0])

    stock_lines = [l for l in (sections.get("stock") or []) if not l.startswith("Low-stock threshold")]
    if stock_lines:
        parts.append(stock_lines[0])

    risk_lines = sections.get("risks") or []
    if risk_lines and risk_lines[0] != "No high-severity findings today.":
        parts.append(f"Top risk: {risk_lines[0]}")

    action_lines = sections.get("actions") or []
    if action_lines and action_lines[0] != "No specific actions recommended today.":
        parts.append(f"Top recommended action: {action_lines[0]}")

    return " ".join(parts)
