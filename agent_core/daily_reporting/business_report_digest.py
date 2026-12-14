"""Daily Business Report digest — MASTER TASK v3, Part 6.

Pure functions only — no I/O. Extends the SAME deterministic
`build_daily_briefing()` sections dict (sales/outstanding/stock/risks/
actions, already composed from four real dispatched agents) with five
more sections the task explicitly asks for: collections, dispatch (with
location), tenders, approvals, and "Kal ke 3 kaam" (tomorrow's top 3
tasks). Every section reuses an already-computed, already-real source —
nothing here dispatches a new agent or invents a figure.

One section is honestly scoped by a real data limitation, stated inline
rather than silently worked around:
- **Dispatch location ("WHERE")**: MASTER TASK v3, Stock Manager Excel
  ingestion STEP 2 — this used to be a sales-by-state proxy (this app had
  no real dispatch-location field anywhere: `data/dispatch_log.json`, the
  only real dispatch register, has exactly 3 rows and no location column
  at all). The stock manager's own daily Billing & Dispatch report has a
  real "Place of Delivery" column (`agent_core.stock_manager_reports.
  dispatch_store.DispatchStore`'s own `destination` field) — this section
  now reports real dispatch COUNTS per destination for the most recent
  real `inv_date` on file, never a summed quantity (the Qty column is
  free text in mixed units — KG, Nos, Ltrs — summing those together would
  be a fabricated number, not a real total).
- **Tenders**: `po_status` values are real but inconsistently entered
  ("Not Procssed"/"Not Processed" — two different typos for the same
  status, confirmed live) — counts below normalize case/whitespace only,
  never guess at a status that isn't one of the real observed strings.
"""
from __future__ import annotations

from typing import Any


def _fmt_inr(value: float) -> str:
    """Real bug fix, 2026-11-20 — now reuses the SAME shared Indian-
    grouping helper every other Indian-currency consumer in this app
    uses, instead of plain Western 3-digit comma grouping."""
    from agent_core.llm.system_prompt import apply_indian_number_grouping

    return apply_indian_number_grouping(f"Rs {value:,.0f}")


def build_collections_section(outstanding_data: dict[str, Any]) -> list[str]:
    """Reuses OutstandingAgent's own already-dispatched COLLECTION_PRIORITY
    capability (the exact same field build_daily_briefing() already reads
    for its one-line summary) — a fuller list here, not a new ranking."""
    collection_priority = (outstanding_data or {}).get("collection_priority") or {}
    top = collection_priority.get("top_priority") or []
    if not top:
        return ["Collections: DATA NOT AVAILABLE."]
    lines = [f"{len(top)} client(s) on the collection priority list:"]
    for c in top[:5]:
        client = c.get("client", "Unknown")
        pending = c.get("total_pending")
        risk = c.get("risk", "")
        pending_text = _fmt_inr(pending) if isinstance(pending, (int, float)) else "DATA NOT AVAILABLE"
        lines.append(f"- {client}: {pending_text} pending, {risk} risk".rstrip(", "))
    return lines


_TENDER_WON_WORDS = ("received", "order", "won", "awarded")
_TENDER_NOT_PROCESSED_WORDS = ("not process",)  # matches both "Not Procssed" and "Not Processed" typos


def build_tenders_section(tender_summary: dict[str, Any]) -> list[str]:
    """Reuses utils.tender_loader.get_tender_summary() verbatim — the
    same real total/value/po_received/top_client figures the existing
    /tender page already shows. No new tender logic."""
    if not tender_summary or tender_summary.get("total_tenders", 0) == 0:
        return ["Tenders: DATA NOT AVAILABLE."]
    total = tender_summary["total_tenders"]
    po_received = tender_summary.get("po_received", 0)
    value = tender_summary.get("total_value", 0)
    top_client = tender_summary.get("top_client", "N/A")
    win_rate = tender_summary.get("win_rate", 0)
    return [
        f"{total} tender(s) tracked, total value {_fmt_inr(value)}. "
        f"{po_received} order(s) received so far (win rate {win_rate}%). Most frequent client: {top_client}."
    ]


def build_approvals_section(pending_approval_reasons: list[str]) -> list[str]:
    """`pending_approval_reasons` is a plain list of real
    ApprovalRecord.context.reason strings for records whose state is
    PENDING — the exact same field the Alert Center's own
    discrepancyAlertsToUnified() reads, filtered here by the caller
    (fastapi_service layer) since agent_core must not import the
    FastAPI-facing approval store directly from this pure module."""
    if not pending_approval_reasons:
        return ["No pending approvals."]
    lines = [f"{len(pending_approval_reasons)} approval(s) pending review:"]
    lines.extend(f"- {r}" for r in pending_approval_reasons[:5])
    return lines


def build_dispatch_where_section(dispatch_rows: list[dict[str, Any]], as_of_date: str | None) -> list[str]:
    """`dispatch_rows` is `DispatchStore.list_all()`'s own real rows (the
    stock manager's daily Billing & Dispatch report, each carrying a real
    `destination` — see module docstring). Reports real dispatch COUNTS
    per destination for `as_of_date` (the most recent real `inv_date` on
    file), never a summed quantity."""
    if as_of_date is None:
        return ["Dispatch by location: DATA NOT AVAILABLE (no dispatch data received yet)."]
    todays_rows = [r for r in dispatch_rows if r.get("inv_date") == as_of_date]
    if not todays_rows:
        return [f"Dispatch by location: no dispatch recorded for {as_of_date}."]
    counts: dict[str, int] = {}
    for row in todays_rows:
        dest = row.get("destination") or "Unknown"
        counts[dest] = counts.get(dest, 0) + 1
    lines = [f"Dispatch by location on {as_of_date} ({len(todays_rows)} dispatch(es)):"]
    for dest, count in sorted(counts.items(), key=lambda kv: -kv[1])[:5]:
        lines.append(f"- {dest}: {count} dispatch(es)")
    return lines


def build_top_3_tasks_section(recommendation_feed: list[dict[str, Any]]) -> list[str]:
    """Reuses build_recommendation_feed()'s own deterministic, cross-agent
    recommendation list verbatim (already sorted by severity — see that
    function) — simply the top 3, not a new prioritization."""
    if not recommendation_feed:
        return ["No specific tasks recommended for tomorrow."]
    lines = []
    for item in recommendation_feed[:3]:
        rec = item.get("recommendation", "")
        why = item.get("why", "")
        lines.append(f"{rec} — {why}" if why else rec)
    return lines


def build_extended_daily_report(
    briefing: dict[str, Any],
    outstanding_data: dict[str, Any],
    tender_summary: dict[str, Any],
    pending_approval_reasons: list[str],
    dispatch_rows: list[dict[str, Any]],
    dispatch_as_of_date: str | None,
    recommendation_feed: list[dict[str, Any]],
    team_activity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combines build_daily_briefing()'s own sections dict with the five
    new ones into one shape, same "dict[str, list[str]]" convention.

    `team_activity` (the MD's brief, 2026-12-14) is OPTIONAL and defaults
    to absent, so every existing caller keeps the exact report it already
    produces. Pass the dict from
    agent_core.daily_reporting.team_activity.build_team_activity() to add
    the section; see that module for why it is derived only from records
    the app already writes.
    """
    sections = dict(briefing.get("sections") or {})
    sections["collections"] = build_collections_section(outstanding_data)
    sections["dispatch_where"] = build_dispatch_where_section(dispatch_rows, dispatch_as_of_date)
    sections["tenders"] = build_tenders_section(tender_summary)
    sections["approvals"] = build_approvals_section(pending_approval_reasons)
    sections["kal_ke_3_kaam"] = build_top_3_tasks_section(recommendation_feed)
    if team_activity is not None:
        from agent_core.daily_reporting.team_activity import build_team_activity_section

        sections["team_activity"] = build_team_activity_section(team_activity)
    return {"generated_by": briefing.get("generated_by", "deterministic template composition"), "sections": sections}


_SECTION_TITLES = {
    "sales": "SALES",
    "outstanding": "OUTSTANDING",
    "collections": "COLLECTIONS",
    "stock": "STOCK",
    "dispatch_where": "DISPATCH",
    "tenders": "TENDERS",
    "approvals": "APPROVALS",
    "team_activity": "TEAM ACTIVITY TODAY (MD ONLY)",
    "risks": "TOP RISKS",
    "actions": "RECOMMENDED ACTIONS",
    "kal_ke_3_kaam": "KAL KE 3 KAAM (TOMORROW'S TOP 3 TASKS)",
}


def format_extended_daily_report_email(report: dict[str, Any], generated_at: str, report_date_label: str) -> tuple[str, str]:
    """Mirrors services.daily_summary.format_daily_briefing_email()'s own
    rendering shape, extended with the five new sections above. A
    separate function, not an edit to that existing one — that function
    has a real caller (fastapi_service/routers/notifications.py's
    /send-daily-briefing, a REAL-send endpoint) which must not change
    shape underneath it."""
    sections = report.get("sections", {})
    lines = [f"Permaweld Daily Business Report — {report_date_label}", ""]
    for key, title in _SECTION_TITLES.items():
        section_lines = sections.get(key) or []
        if not section_lines:
            continue
        lines.append(title)
        lines.extend(f"- {line}" for line in section_lines)
        lines.append("")
    lines.append(f"Generated at {generated_at}.")
    lines.append(f"({report.get('generated_by', 'deterministic template composition')})")
    return f"Permaweld Daily Business Report — {report_date_label}", "\n".join(lines)
