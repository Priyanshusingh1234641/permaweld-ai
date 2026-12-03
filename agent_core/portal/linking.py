"""Quotation <-> Awarded <-> Sales: the chain Mani's email asks for.

Gap #2 from the status file. Today `save_awarded_entry()` writes
`status: "Won"` into `tenders.json` and never touches `quote_log.json`, so
a quotation never shows "Awarded" in Past Quotations — the thing Mani
actually wants to see. There is also nothing that joins the three stores
for display.

Two offer sources on purpose: `quote_log.json` (real quotations, with
PDFs, numbered Q-…) and `tenders.json` (the tender tracker, numbered
PWL/OFF/…). They are different things with different histories and
merging them is an unrequested data migration, so the Awarded module
links to BOTH by number — see docs/PORTAL_UPGRADATION_STATUS.md.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import DEFAULT_PATHS, PortalPaths, normalise_status
from .money import money2

SOURCE_QUOTATION = "quotation"
SOURCE_TENDER = "tender"


def _read_list(path: Path) -> list[dict[str, Any]]:
    if not Path(path).exists():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _client_of(record: dict) -> str:
    return str(record.get("client_name") or record.get("client") or "").strip()


def offer_options(paths: PortalPaths = DEFAULT_PATHS) -> list[dict[str, Any]]:
    """The searchable Offer No. dropdown for the Awarded screen: number,
    client, date and value, which is exactly what Mani's email asks the
    dropdown to show. Newest first.

    Ownership/visibility filtering is the caller's job — this is a pure
    read of both stores.
    """
    options: list[dict[str, Any]] = []

    for q in _read_list(paths.quote_log):
        number = str(q.get("quote_no") or "").strip()
        if not number:
            continue
        options.append({
            "offer_no": number,
            "source": SOURCE_QUOTATION,
            "client_name": _client_of(q),
            "address": str(q.get("client_addr") or "").strip(),
            "city": str(q.get("client_city") or "").strip(),
            "state": str(q.get("client_state") or q.get("state") or "").strip(),
            "gstin": str(q.get("client_gstin") or "").strip(),
            "date": str(q.get("date") or "").strip(),
            "value": money2(q.get("grand_total") or 0),
            "category": str(q.get("category") or "Product").strip() or "Product",
            "status": normalise_status(q.get("status")),
            "owner_role": str(q.get("saved_by") or "").strip(),
        })

    for t in _read_list(paths.tenders):
        number = str(t.get("offer_no") or "").strip()
        if not number:
            continue
        options.append({
            "offer_no": number,
            "source": SOURCE_TENDER,
            "client_name": _client_of(t),
            "address": str(t.get("address") or "").strip(),
            "city": str(t.get("city") or "").strip(),
            "state": str(t.get("state") or "").strip(),
            "gstin": str(t.get("client_gstin") or "").strip(),
            "date": str(t.get("date") or "").strip(),
            "value": money2(t.get("grand_total") or t.get("tender_value") or 0),
            "category": str(t.get("category") or "Product").strip() or "Product",
            "status": normalise_status(t.get("status")),
            "owner_role": str(t.get("created_by_role") or "").strip(),
        })

    options.sort(key=lambda o: (o.get("date") or "", o.get("offer_no") or ""), reverse=True)
    return options


def find_offer(offer_no: str, paths: PortalPaths = DEFAULT_PATHS) -> dict[str, Any] | None:
    """The record the Awarded form auto-fills from. A quotation wins over
    a tender on a number collision — a real quotation with a PDF is the
    more authoritative document."""
    wanted = (offer_no or "").strip()
    if not wanted:
        return None
    matches = [o for o in offer_options(paths) if o["offer_no"] == wanted]
    if not matches:
        return None
    return next((m for m in matches if m["source"] == SOURCE_QUOTATION), matches[0])


def all_awarded(paths: PortalPaths = DEFAULT_PATHS) -> list[dict[str, Any]]:
    """Every awarded entry, unfiltered. Callers apply their own permission
    and visibility rules."""
    return _read_list(paths.awarded)


def awarded_for_offer(offer_no: str, paths: PortalPaths = DEFAULT_PATHS) -> dict[str, Any] | None:
    wanted = (offer_no or "").strip()
    return next((a for a in _read_list(paths.awarded) if str(a.get("offer_no") or "").strip() == wanted), None)


def invoices_for_offer(offer_no: str, paths: PortalPaths = DEFAULT_PATHS) -> list[dict[str, Any]]:
    wanted = (offer_no or "").strip()
    return [i for i in _read_list(paths.sales_invoices) if str(i.get("offer_no") or "").strip() == wanted]


def offer_nos_owned_by(role: str, paths: PortalPaths = DEFAULT_PATHS) -> set[str]:
    """Which offer numbers a desk owns — used to scope desk2's read-only
    view of Sales Invoices to the ones chaining back to their own
    quotations."""
    return {o["offer_no"] for o in offer_options(paths) if o.get("owner_role") == role}


def record_chain(offer_no: str, paths: PortalPaths = DEFAULT_PATHS) -> dict[str, Any]:
    """The linked-records panel: Quotation -> Awarded -> Sales for one
    offer number, with everything the UI needs to render clickable links.
    Always returns the full shape so the panel never has to guess."""
    offer = find_offer(offer_no, paths)
    awarded = awarded_for_offer(offer_no, paths)
    invoices = invoices_for_offer(offer_no, paths)

    return {
        "offer_no": (offer_no or "").strip(),
        "quotation": offer,
        "awarded": awarded,
        "invoices": invoices,
        "invoice_total": money2(sum(money2(i.get("grand_total") or 0) for i in invoices)),
        "is_awarded": awarded is not None,
        "invoice_count": len(invoices),
    }


def set_quotation_status(
    offer_no: str,
    status: str,
    *,
    actor: str,
    paths: PortalPaths = DEFAULT_PATHS,
    status_date: str | None = None,
) -> list[str]:
    """Push a status onto the linked quotation AND/OR tender, whichever
    holds that number. This is the missing half of "saving an Awarded
    entry sets the linked quotation's status to Awarded".

    Returns which stores were touched, so the caller can report honestly
    instead of claiming a link that did not exist. Audited per store.
    """
    from agent_core.integrations.audit_log import record_decision

    wanted = (offer_no or "").strip()
    touched: list[str] = []
    if not wanted:
        return touched

    for source, path, key in (
        (SOURCE_QUOTATION, paths.quote_log, "quote_no"),
        (SOURCE_TENDER, paths.tenders, "offer_no"),
    ):
        records = _read_list(path)
        changed = False
        for record in records:
            if str(record.get(key) or "").strip() != wanted:
                continue
            if normalise_status(record.get("status")) == status:
                continue  # already there — no write, no audit noise
            old = normalise_status(record.get("status"))
            record["status"] = status
            if status_date:
                record["status_date"] = status_date
            changed = True
            record_decision(
                source, wanted, "status_changed", actor or "unknown",
                extra={"changed_fields": ["status"], "old_status": old, "new_status": status,
                       "reason": "linked awarded entry"},
            )
        if changed:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=2, default=str)
            touched.append(source)

    return touched
