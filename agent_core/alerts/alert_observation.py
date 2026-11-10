"""Alert Observation — Smart Features Phase 9 Part A.

Computes the CURRENT set of alerts across the 5 approved categories
(outstanding, stock, quotation, sales, automation) for the scheduled
Alert Observation job. `data_quality` (Approval Engine discrepancy flags)
is deliberately excluded — Phase 9 Decision 2: the Approval Engine is
in-memory only, so its alerts are not persisted into lifecycle history.
See ALERT_LIFECYCLE_ARCHITECTURE.md.

Reuses the SAME real, already-authoritative agent_core functions the live
UI's own endpoints already call — never a second financial calculation:

  outstanding -> agent_core.outstanding_intelligence.outstanding_intelligence_service
  stock       -> agent_core.stock_intelligence.stock_intelligence_service
  sales       -> agent_core.agents._shared_sales_data + a direct
                 sales_intelligence_agent dispatch (the same dispatch
                 fastapi_service/routers/agent_core_test.py's daily-summary
                 already performs)
  automation  -> agent_core.operations.automation_status

Quotation is the one deliberate, minimal exception: its real logic
(fastapi_service/routers/quotation.py::intelligence_summary()) lives in
the FastAPI router layer, not agent_core, and Phase 9 is explicitly
forbidden from modifying quotation calculations or refactoring that file.
The grouping rule duplicated below is structural bookkeeping only (which
quote numbers share a client+date) — never a financial calculation (no
grand_total/discount/tax math is read or computed here) — and is
documented as a deliberate exception, not an oversight.

Every id mirrors next-app/lib/domain/alert-center.ts's exact identity
formula (`${category}:${type}:${source}`, lowercased/slugified) so a
lifecycle record observed here and an alert rendered live in the browser
always refer to the same real condition. See ALERT_LIFECYCLE_ARCHITECTURE.md
for how the two are kept honestly in sync.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Absolute path, matching fastapi_service/routers/quotation.py's own
# QUOTE_LOG constant exactly (a relative path would resolve differently
# depending on the process's cwd — this service is normally launched with
# cwd=fastapi_service/ per package.json's "dev:py" script, which would
# silently point a relative path at the wrong, nonexistent location and
# make this observer always see zero quotations — verified against the
# real cwd during this phase's own testing, see PHASE9_KNOWN_LIMITATIONS.md).
QUOTE_LOG_PATH = Path(r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations\quote_log.json")

APPROVED_LIFECYCLE_CATEGORIES = ("outstanding", "stock", "smart_stock", "quotation", "sales", "automation", "data_accuracy")


def _slug(value: str) -> str:
    return re.sub(r"\s+", "-", str(value).strip().lower())


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _observe_outstanding() -> list[dict[str, Any]]:
    from agent_core.outstanding_intelligence.outstanding_intelligence_service import get_current_outstanding_intelligence

    data = get_current_outstanding_intelligence(role="md")
    observed: list[dict[str, Any]] = []
    for a in data.get("alerts") or []:
        observed.append({
            "id": f"outstanding:{_slug(a['type'])}:{_slug(a['source'])}",
            "category": "outstanding",
            "type": a["type"],
            "source": a["source"],
            "severity": a["severity"],
            "explanation": a["explanation"],
        })
    return observed


def _observe_stock() -> list[dict[str, Any]]:
    from agent_core.stock_intelligence.stock_intelligence_service import get_current_stock_intelligence

    data = get_current_stock_intelligence(role="md")
    observed: list[dict[str, Any]] = []
    for a in data.get("alerts") or []:
        observed.append({
            "id": f"stock:{_slug(a['type'])}:{_slug(a['source'])}",
            "category": "stock",
            "type": a["type"],
            "source": a["source"],
            "severity": a["severity"],
            "explanation": a["explanation"],
        })
    return observed


def _observe_quotation() -> list[dict[str, Any]]:
    path = QUOTE_LOG_PATH
    if not path.exists():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            log = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []

    groups: dict[tuple[str, str], list[str]] = {}
    for q in log:
        key = (str(q.get("client_name", q.get("client", ""))).strip().lower(), str(q.get("date", "")))
        groups.setdefault(key, []).append(q.get("quote_no", "?"))

    observed: list[dict[str, Any]] = []
    for (client, date), quote_nos in groups.items():
        if len(quote_nos) > 1 and client:
            observed.append({
                "id": f"quotation:possible_duplicate:{_slug(client)}:{_slug(date)}",
                "category": "quotation",
                "type": "possible_duplicate",
                "source": client,
                "severity": "MEDIUM",
                "explanation": f"{len(quote_nos)} quotations for {client} on {date} ({', '.join(quote_nos)}) — possible duplicate.",
            })
    return observed


def _dispatch_sales_findings() -> list[dict[str, Any]]:
    from agent_core.base.agent_context import AgentContext
    from agent_core.integrations.registration import register_phase2_agents
    from agent_core.orchestration.agent_dispatcher import AgentDispatcher
    from agent_core.registry.agent_registry import get_registry

    registry = register_phase2_agents(get_registry())
    dispatcher = AgentDispatcher(registry)
    context = AgentContext(
        trigger="alert_observation",
        user_role="md",
        input_data={"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]},
    )
    result = dispatcher.dispatch_one("sales_intelligence_agent", context)
    return result.to_dict().get("findings") or []


def _observe_sales() -> list[dict[str, Any]]:
    from agent_core.agents._shared_sales_data import most_recent_recorded_day

    observed: list[dict[str, Any]] = []

    try:
        findings = _dispatch_sales_findings()
    except Exception:
        findings = []
    for f in findings:
        severity = str(f.get("severity", "")).upper()
        if severity not in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            severity = "MEDIUM"
        finding_type = f.get("type", "finding")
        observed.append({
            "id": f"sales:{_slug(finding_type)}:salesintelligenceagent.findings",
            "category": "sales",
            "type": finding_type,
            "source": "SalesIntelligenceAgent.findings",
            "severity": severity,
            "explanation": f.get("message") or f"{finding_type} detected.",
        })

    try:
        day = most_recent_recorded_day()
        warning = day.get("freshness_warning") if isinstance(day, dict) else None
    except Exception:
        warning = None
    if warning:
        observed.append({
            "id": "sales:sales_data_freshness:salesintelligenceagent.most_recent_day",
            "category": "sales",
            "type": "sales_data_freshness",
            "source": "SalesIntelligenceAgent.most_recent_day",
            "severity": "MEDIUM",
            "explanation": warning,
        })
    return observed


def _observe_automation() -> list[dict[str, Any]]:
    from agent_core.operations.automation_status import get_automation_status

    status = get_automation_status()
    observed: list[dict[str, Any]] = []

    for f in status.get("recent_failures") or []:
        severity = "CRITICAL" if not f.get("recoverable", True) else "HIGH"
        source = f.get("agent") or f.get("component") or ""
        error_type = f.get("error_type", "")
        observed.append({
            "id": f"automation:{_slug(error_type)}:{_slug(source)}",
            "category": "automation",
            "type": error_type,
            "source": source,
            "severity": severity,
            "explanation": f.get("error_message", ""),
        })

    for cb in (status.get("circuit_breakers") or {}).values():
        state = cb.get("state")
        if state == "closed":
            continue
        severity = "HIGH" if state == "open" else "MEDIUM"
        name = cb.get("name", "")
        observed.append({
            "id": f"automation:circuit_{state}:{_slug(name)}",
            "category": "automation",
            "type": f"circuit_{state}",
            "source": name,
            "severity": severity,
            "explanation": f"Circuit breaker \"{name}\" is {str(state).upper()} ({cb.get('consecutive_failures')}/{cb.get('failure_threshold')} consecutive failures).",
        })
    return observed


def _observe_data_accuracy() -> list[dict[str, Any]]:
    """MASTER TASK v3, Part 2 — the Data Accuracy Agent's own findings
    (app-vs-Tally reconciliation: sales, outstanding, stock, the
    dispatch/invoice double-deduction risk), surfaced through the SAME
    lifecycle pipeline every other category already uses. Each finding's
    own `type` (e.g. "sales_month_mismatch") becomes this category's
    `type`; `source` is the finding's own id so two different findings of
    the same type (e.g. two different stale months) never collide."""
    from agent_core.data_accuracy.service import run_data_accuracy_check

    result = run_data_accuracy_check()
    observed: list[dict[str, Any]] = []
    for f in result.findings:
        severity = str(f.get("severity", "")).upper()
        if severity not in ("CRITICAL", "HIGH", "MEDIUM", "LOW"):
            severity = "MEDIUM"
        finding_type = f.get("type", "finding")
        source = f.get("id", finding_type)
        observed.append({
            "id": f"data_accuracy:{_slug(finding_type)}:{_slug(source)}",
            "category": "data_accuracy",
            "type": finding_type,
            "source": source,
            "severity": severity,
            "explanation": f.get("message") or f"{finding_type} detected.",
        })
    return observed


_SMART_STOCK_SEVERITY = {"OUT_OF_STOCK": "CRITICAL", "CRITICAL": "HIGH", "WATCH": "MEDIUM"}


def _observe_smart_stock() -> list[dict[str, Any]]:
    """MASTER TASK v3, Item 8b (2026-11-10) — Part 4's Smart Stock
    Calculator (the Tally-based days-of-cover/reorder engine,
    `agent_core.stock_intelligence.smart_stock_calculator`) was
    deliberately left out of this pipeline when it was built, over a
    real-SMTP risk (Part 4's own "Known gaps" #1): `_notify_new_critical_
    alerts()` above sends a REAL email via `AlertAgent.send_email()` on
    any newly-ACTIVE CRITICAL record. That risk no longer applies —
    `AlertAgent.send_email()` is now gated behind `LIVE_SEND_ENABLED`
    (default false, writes to the TEST MODE outbox instead; see
    `agent_core/notifications/live_send_gate.py`, added this same
    session) — so a CRITICAL record from this observer can never trigger
    a real send regardless of this pipeline's own notification logic.
    Distinct from the pre-existing "stock" category above, which is the
    OLDER, Excel-sourced `stock_intelligence_service` — this is the NEW,
    Tally-based calculator; both now feed the Alert Center independently,
    display only (no sender is called from this file, directly or
    otherwise)."""
    from agent_core.stock_intelligence.smart_stock_calculator import build_smart_stock_plan_from_store

    result = build_smart_stock_plan_from_store()
    if result.get("status") != "OK":
        return []

    observed: list[dict[str, Any]] = []
    for item in result.get("items") or []:
        status = item.get("status")
        severity = _SMART_STOCK_SEVERITY.get(status)
        if severity is None:
            continue  # OK — not a risk, never surfaced as an alert
        name = item["product_name"]
        days_of_cover = item.get("days_of_cover")
        cover_text = f"{days_of_cover:.1f} day(s) of cover left" if isinstance(days_of_cover, (int, float)) else "no recent movement to estimate cover from"
        observed.append({
            "id": f"smart_stock:{_slug(status)}:{_slug(name)}",
            "category": "smart_stock",
            "type": status.lower(),
            "source": name,
            "severity": severity,
            "explanation": f"{name}: {status.replace('_', ' ').title()} — {cover_text} (confidence: {item.get('confidence')}).",
        })
    return observed


def _observe_stock_manager_email_ingest() -> list[dict[str, Any]]:
    """MASTER TASK v4, Phase 0 — "if still missing after the 12:30 IST
    retry, alert desk4 + md". Reuses the SAME "stock" category/role gate
    _observe_stock() above already has (alert_categories.py:
    ALERT_CATEGORY_ROLES["stock"] = {"md", "desk4"}) — never a new
    category. The actual time/absence condition lives in ONE shared
    place, agent_core.stock_manager_reports.email_ingest.
    check_todays_report_missing_alert() — also called directly from the
    LIVE agent_core.stock_intelligence.stock_intelligence_service (what
    the Alert Center page shows), so the two surfaces never
    independently drift on when this condition holds. This observer
    only adds the lifecycle-pipeline's own id/category wrapping."""
    from agent_core.stock_manager_reports.email_ingest import check_todays_report_missing_alert

    alert = check_todays_report_missing_alert()
    if alert is None:
        return []
    return [{
        "id": f"stock:{_slug(alert['type'])}:{_slug(alert['date_iso'])}",
        "category": "stock",
        "type": alert["type"],
        "source": alert["source"],
        "severity": alert["severity"],
        "explanation": alert["explanation"],
    }]


_OBSERVERS = (
    _observe_outstanding,
    _observe_stock,
    _observe_stock_manager_email_ingest,
    _observe_smart_stock,
    _observe_quotation,
    _observe_sales,
    _observe_automation,
    _observe_data_accuracy,
)


def observe_current_alerts() -> list[dict[str, Any]]:
    """Returns the current unified alert set for the 5 approved categories.
    Each item: {id, category, type, source, severity, explanation}. A
    failure observing one category never blocks the others — a partial
    observation is still a genuine, honest observation of what succeeded,
    never fabricated for the categories that failed."""
    observed: list[dict[str, Any]] = []
    for observer in _OBSERVERS:
        try:
            observed.extend(observer())
        except Exception:
            continue
    return observed
