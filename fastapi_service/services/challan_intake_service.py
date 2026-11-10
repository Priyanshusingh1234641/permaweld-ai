"""Challan Vision OCR — orchestration, MASTER TASK v4, Phase 3.

Lives in fastapi_service (not agent_core), same convention as
collection_intelligence_service.py / payment_chaser_service.py: RBAC,
composition, and the Data Entry audit-trail handoff happen here.
agent_core.document_intake.* itself stays free of any fastapi_service
import.

Same roles as the Data Entry module generally (DATA_ENTRY_ROLES =
md/desk1/desk2/desk3/desk4) — a challan is a dispatch-shaped document,
and logging a dispatch (POST /data-entry/stock-dispatch) itself has no
stricter gate than being authenticated at all; this module doesn't
broaden that.
"""
from __future__ import annotations

from typing import Any

ALLOWED_ROLES = frozenset({"md", "desk1", "desk2", "desk3", "desk4"})


def _require_allowed(role: str, action: str) -> None:
    if role not in ALLOWED_ROLES:
        raise PermissionError(f"role {role!r} is not authorized to {action}")


def extract_challan(file_bytes: bytes, ext: str, role: str, username: str, source_filename: str) -> dict[str, Any]:
    """Runs the real Claude Vision/PDF challan extractor, matches the
    result against the real dispatch report + Tally invoice (read-only,
    never written to), and saves it all as one review-pending draft —
    nothing is saved into the real Stock Register until a human reviews
    and approves it (see approve_draft below)."""
    _require_allowed(role, "extract a challan")

    from document_reader import extract_challan_from_image, extract_challan_from_pdf

    image_types = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}
    if ext == "pdf":
        extraction = extract_challan_from_pdf(file_bytes)
    elif ext in image_types:
        extraction = extract_challan_from_image(file_bytes, image_types[ext])
    else:
        raise ValueError("Unsupported file type — use PDF, PNG, JPG, or WEBP")

    from agent_core.document_intake.challan_draft_store import get_challan_draft_store
    from agent_core.document_intake.challan_matcher import build_challan_match_report

    match_report = build_challan_match_report(extraction)
    return get_challan_draft_store().save_draft(extraction, match_report, source_filename, created_by=username)


def list_drafts(role: str, status: str | None = None) -> dict[str, Any]:
    _require_allowed(role, "view challan drafts")
    from agent_core.document_intake.challan_draft_store import get_challan_draft_store

    return {"drafts": get_challan_draft_store().list_all(status)}


def get_draft(draft_id: str, role: str) -> dict[str, Any]:
    _require_allowed(role, "view challan drafts")
    from agent_core.document_intake.challan_draft_store import get_challan_draft_store

    record = get_challan_draft_store().get(draft_id)
    if record is None:
        raise KeyError(f"no challan draft with id {draft_id!r}")
    return record


def approve_draft(draft_id: str, role: str, username: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """Human-reviewed, human-edited entries (one per item the human
    actually wants saved — a false-positive item can simply be left out)
    are saved via the EXISTING Data Entry stock-dispatch endpoint
    function, called directly — the exact same file-append, cache-
    invalidation, and audit-log logic every other manual dispatch entry
    already goes through, never a second, duplicate write path."""
    _require_allowed(role, "approve a challan draft")
    if not entries:
        raise ValueError("at least one entry is required to approve a challan draft")

    from routers.data_entry import StockDispatchEntry
    from routers.data_entry import stock_dispatch as _stock_dispatch

    from agent_core.document_intake.challan_draft_store import get_challan_draft_store

    store = get_challan_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no challan draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")

    saved_entries: list[dict[str, Any]] = []
    for entry in entries:
        body = StockDispatchEntry(
            date=entry["date"],
            category=entry.get("category", ""),
            product=entry["product"],
            client_name=entry["client_name"],
            place=entry.get("place", ""),
            qty_dispatched=entry["qty_dispatched"],
            invoice_no=entry.get("invoice_no", ""),
            courier=entry.get("courier", ""),
            docket_no=entry.get("docket_no", ""),
            remarks=entry.get("remarks", ""),
            username=username,
        )
        _stock_dispatch(body)
        saved_entries.append(body.model_dump(mode="json"))

    decided = store.decide(draft_id, "approved", decided_by=username, saved_entries=saved_entries)

    from agent_core.integrations.audit_log import record_decision

    record_decision("challan", draft_id, "approved", username, extra={"entries_saved": len(saved_entries)})
    return decided


def reject_draft(draft_id: str, role: str, username: str, reason: str | None = None) -> dict[str, Any]:
    _require_allowed(role, "reject a challan draft")
    from agent_core.document_intake.challan_draft_store import get_challan_draft_store

    store = get_challan_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise KeyError(f"no challan draft with id {draft_id!r}")
    if record["status"] != "draft":
        raise ValueError(f"draft {draft_id!r} was already decided ({record['status']!r})")
    decided = store.decide(draft_id, "rejected", decided_by=username)

    from agent_core.integrations.audit_log import record_decision

    record_decision("challan", draft_id, "rejected", username, reason=reason)
    return decided
