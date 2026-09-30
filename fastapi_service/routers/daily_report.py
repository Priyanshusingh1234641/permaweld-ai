"""Daily Business Reporting API — Phase 57.

Thin router. All real logic lives in services.daily_report_service
(orchestration) and agent_core.daily_reporting.* (calculation and
persistence) — see those modules' own docstrings. MD-only throughout
(Section 9: "Respect existing RBAC, MD-only configuration... Do not grant
new permissions to unrelated roles"), matching the exact role-check
convention every other MD-only router in this service already uses.
"""
from __future__ import annotations

from datetime import date as date_cls
from typing import Any

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel

router = APIRouter()


def _require_md(role: str) -> None:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized for daily business reporting (md only)")


def _parse_date(value: str | None) -> date_cls:
    from agent_core.daily_reporting.report_store import today_ist

    if not value:
        return today_ist()
    try:
        return date_cls.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid date: {value!r} (expected YYYY-MM-DD)") from exc


# ---------------------------------------------------------------------------
# Opening balances (Section 2)
# ---------------------------------------------------------------------------


@router.get("/opening-balances")
def get_opening_balances(role: str = "md") -> dict[str, Any]:
    _require_md(role)
    from agent_core.daily_reporting.opening_balances import get_opening_balance_store

    record = get_opening_balance_store().get()
    return record.to_dict() if record else {"exists": False}


class SetOpeningBalancesRequest(BaseModel):
    role: str
    username: str
    effective_date: str
    outstanding_total: float
    outstanding_by_customer: dict[str, float] = {}
    stock_by_product: dict[str, float] = {}
    source: str
    verified: bool = False
    notes: str = ""
    confirm_overwrite: bool = False


@router.post("/opening-balances")
def set_opening_balances(body: SetOpeningBalancesRequest) -> dict[str, Any]:
    from agent_core.daily_reporting.opening_balances import (
        OpeningBalanceOverwriteRequiresConfirmationError,
        UnauthorizedOpeningBalanceChangeError,
        get_opening_balance_store,
    )

    try:
        record = get_opening_balance_store().set_opening_balances(
            effective_date=body.effective_date,
            outstanding_total=body.outstanding_total,
            outstanding_by_customer=body.outstanding_by_customer,
            stock_by_product=body.stock_by_product,
            source=body.source,
            verified=body.verified,
            username=body.username,
            role=body.role,
            notes=body.notes,
            confirm_overwrite=body.confirm_overwrite,
        )
    except UnauthorizedOpeningBalanceChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except OpeningBalanceOverwriteRequiresConfirmationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record.to_dict()


# ---------------------------------------------------------------------------
# Config (Section 7/9)
# ---------------------------------------------------------------------------


@router.get("/config")
def get_config(role: str = "md") -> dict[str, Any]:
    _require_md(role)
    from agent_core.daily_reporting.config_store import get_daily_report_config_store

    return get_daily_report_config_store().get().to_dict()


class UpdateConfigRequest(BaseModel):
    role: str
    username: str
    enabled: bool | None = None
    send_time: str | None = None
    timezone: str | None = None
    recipient_emails: list[str] | None = None
    whatsapp_recipient: str | None = None
    whatsapp_enabled: bool | None = None
    low_stock_threshold: float | None = None


@router.post("/config")
def update_config(body: UpdateConfigRequest) -> dict[str, Any]:
    from agent_core.daily_reporting.config_store import UnauthorizedConfigChangeError, get_daily_report_config_store

    changes = body.model_dump(exclude={"role", "username"}, exclude_none=False)
    changes = {k: v for k, v in changes.items() if v is not None or k == "whatsapp_recipient"}
    try:
        config_record = get_daily_report_config_store().update(body.role, body.username, **changes)
    except UnauthorizedConfigChangeError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return config_record.to_dict()


# ---------------------------------------------------------------------------
# Report compute / preview / pdf (Sections 3-6)
# ---------------------------------------------------------------------------


@router.get("/status")
def status(role: str = "md") -> dict[str, Any]:
    from services.daily_report_service import get_daily_report_status

    try:
        return get_daily_report_status(role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/preview")
def preview(role: str = "md", date: str | None = None) -> dict[str, Any]:
    from services.daily_report_service import compute_and_persist_report

    try:
        return compute_and_persist_report(_parse_date(date), role)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/pdf")
def pdf(role: str = "md", date: str | None = None) -> Response:
    from services.daily_report_service import compute_and_persist_report, generate_pdf_for_report, _now_ist_display

    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized for daily business reporting (md only)")
    report_date = _parse_date(date)
    report = compute_and_persist_report(report_date, role)
    pdf_bytes = generate_pdf_for_report(report, _now_ist_display())
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="daily_report_{report_date.isoformat()}.pdf"'},
    )


# ---------------------------------------------------------------------------
# Send / test-send (Section 7/8/10)
# ---------------------------------------------------------------------------


class SendReportRequest(BaseModel):
    role: str
    username: str
    date: str | None = None
    recipients: list[str] | None = None
    channels: list[str] | None = None
    is_test: bool = False
    triggered_by: str = "manual"


@router.post("/send")
def send(body: SendReportRequest) -> dict[str, Any]:
    from services.daily_report_service import send_daily_report

    if body.role != "md":
        raise HTTPException(status_code=403, detail=f"role {body.role!r} is not authorized to send the daily business report (md only)")
    if body.is_test and not body.recipients:
        raise HTTPException(status_code=400, detail="A test send requires an explicit recipient list — never a configured default.")
    return send_daily_report(
        _parse_date(body.date),
        body.role,
        body.username,
        recipients=body.recipients,
        channels=body.channels,
        is_test=body.is_test,
        triggered_by=body.triggered_by,
    )


@router.get("/delivery-history")
def delivery_history(role: str = "md", limit: int = 50) -> dict[str, Any]:
    _require_md(role)
    from agent_core.daily_reporting.delivery_log import get_delivery_log_store

    return {"deliveries": [d.to_dict() for d in get_delivery_log_store().list_recent(limit)]}
