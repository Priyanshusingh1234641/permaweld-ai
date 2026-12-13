"""Quotation Follow-up — dashboard computation, Phase 58 Section 2/5.

Combines the real quotation source (quotation_source.py), the status
overlay (quotation_status_store.py), and the task store
(followup_task_store.py) into the buckets Section 2 asks for. This is the
single place "effective status" is computed — the ONLY place PENDING vs.
EXPIRED is decided for *display* purposes; the status store's own stored
value is never silently overridden here, only combined with the real,
computable date logic for what the user sees.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from agent_core.quotation_followup import quotation_source
from agent_core.quotation_followup.followup_config_store import FollowUpConfig
from agent_core.quotation_followup.followup_task_store import FollowUpTaskStore
from agent_core.quotation_followup.quotation_status_store import (
    ACCEPTED,
    CONVERTED,
    EXPIRED,
    PENDING,
    REJECTED,
    QuotationStatusStore,
)


def _effective_status(quote_no: str, stored_status: str | None, validity_date: date | None, today: date) -> str:
    if stored_status is not None and stored_status != PENDING:
        return stored_status  # a real human (or a prior real expiry sweep) decision — never overridden
    if validity_date is not None and validity_date < today:
        return EXPIRED  # computed for display; the store itself is only updated by the real sweep
    return PENDING


def _quotation_summary(
    q: dict[str, Any], status_record, today: date, validity_days: int,
) -> dict[str, Any]:
    validity_date = quotation_source.implied_validity_date(q, validity_days)
    stored_status = status_record.status if status_record else None
    effective_status = _effective_status(q.get("quote_no", ""), stored_status, validity_date, today)
    days_to_expiry = (validity_date - today).days if validity_date else None
    return {
        "quote_no": q.get("quote_no"),
        "client_name": q.get("client_name", q.get("client", "")),
        "date": q.get("date"),
        "grand_total": q.get("grand_total"),
        "category": q.get("category"),
        "validity_date": validity_date.isoformat() if validity_date else None,
        "days_to_expiry": days_to_expiry,
        "status": effective_status,
        "stored_status": stored_status,
        "order_reference": status_record.order_reference if status_record else None,
        "notes": status_record.notes if status_record else "",
    }


def closed_quote_nos(quotations: list[dict[str, Any]] | None = None) -> set[str]:
    """Quotations the business has already CLOSED — awarded, lost or
    cancelled — and which therefore are not awaiting anyone's follow-up.

    Added 2026-12-13, owner report: the daily report announced "98
    quotations awaiting follow-up" out of 111 ever written, led by a
    Rs 1.02 Cr CPCL quotation from 15 July. This module's docstring used
    to say a cancelled quotation "has no real signal in this data model
    beyond deletion" — that was true when it was written and is not any
    more. Two real signals exist now:

      * `status` on the quote_log record itself (the Portal's own
        Draft/Final/Awarded/Lost/Cancelled vocabulary — 98 of the 111
        live records carry one), read through the Portal's own
        normalise_status() so an alias like "won" maps the same way here
        as it does on the Portal page.
      * `data/awarded.json`, whose `offer_no` IS the quote_no of the
        quotation that won the order — the real award register the
        Awarded page writes.

    Both are checked. Either one is proof the quotation is closed; the
    follow-up overlay's own ACCEPTED/REJECTED/CONVERTED states remain a
    third, independent signal handled by _effective_status()."""
    from agent_core.portal.config import (
        STATUS_AWARDED,
        STATUS_CANCELLED,
        STATUS_LOST,
        normalise_status,
    )

    quotations = quotations if quotations is not None else quotation_source.load_quotations()
    closed_statuses = {STATUS_AWARDED, STATUS_LOST, STATUS_CANCELLED}
    closed: set[str] = set()
    for q in quotations:
        quote_no = q.get("quote_no")
        if not quote_no:
            continue
        # A record with NO status at all is NOT assumed closed — an
        # absent field is absence of evidence, and 13 live records have
        # none. normalise_status() maps that to Draft, which is correct.
        if normalise_status(q.get("status")) in closed_statuses:
            closed.add(quote_no)

    # The award register, read read-only and never required to exist.
    try:
        import json

        from agent_core.portal.config import DEFAULT_PATHS

        if DEFAULT_PATHS.awarded.exists():
            with open(DEFAULT_PATHS.awarded, encoding="utf-8") as f:
                awarded = json.load(f)
            if isinstance(awarded, list):
                for row in awarded:
                    offer_no = str((row or {}).get("offer_no", "")).strip()
                    if offer_no:
                        closed.add(offer_no)
    except (OSError, ValueError):  # a missing/corrupt register must never break the dashboard
        pass

    return closed


def build_followup_dashboard(
    config: FollowUpConfig,
    today: date,
    status_store: QuotationStatusStore,
    task_store: FollowUpTaskStore,
) -> dict[str, Any]:
    all_quotations = quotation_source.load_quotations()
    excluded_duplicates = quotation_source.duplicate_quote_nos(all_quotations)
    # Section 1: exclude duplicates (keep the earliest of each group) and,
    # since 2026-12-13, quotations already awarded / lost / cancelled —
    # see closed_quote_nos() for the two real signals that exist for that
    # now. Both exclusions are COUNTED and returned below rather than
    # silently applied.
    excluded_closed = closed_quote_nos(all_quotations)
    active = [
        q for q in all_quotations
        if q.get("quote_no") not in excluded_duplicates and q.get("quote_no") not in excluded_closed
    ]

    statuses = {r.quote_no: r for r in status_store.list_all()}
    summaries = [_quotation_summary(q, statuses.get(q.get("quote_no", "")), today, config.default_validity_days) for q in active]
    by_quote_no = {s["quote_no"]: s for s in summaries}

    pending = [s for s in summaries if s["status"] == PENDING]
    nearing_expiry = [
        s for s in pending
        if s["days_to_expiry"] is not None and 0 <= s["days_to_expiry"] <= config.expiry_warning_days
    ]
    expired_unresolved = [s for s in summaries if s["status"] == EXPIRED]
    accepted_awaiting_conversion = [s for s in summaries if s["status"] == ACCEPTED]

    no_followup_recorded = [
        s for s in pending
        if s["quote_no"] and not task_store.list_for_quote(s["quote_no"])
    ]

    return {
        "generated_for_date": today.isoformat(),
        "total_active_quotations": len(active),
        "excluded_duplicate_count": len(excluded_duplicates),
        "excluded_closed_count": len([q for q in all_quotations if q.get("quote_no") in excluded_closed]),
        "pending": pending,
        "nearing_expiry": nearing_expiry,
        "expired_unresolved": expired_unresolved,
        "accepted_awaiting_conversion": accepted_awaiting_conversion,
        "no_followup_recorded": no_followup_recorded,
        "by_quote_no": by_quote_no,
    }


def sweep_expire_stale_quotations(config: FollowUpConfig, today: date, status_store: QuotationStatusStore) -> list[str]:
    """The one automatic status transition (Section 1/2): a quotation
    still PENDING past its implied validity date is marked EXPIRED,
    attributed to 'system:expiry_sweep' — never a human decision, never
    overwriting an existing human decision (mark_expired_by_system() is a
    no-op for any quotation that already has a non-PENDING stored
    status). Idempotent: running this twice the same day (or any day) for
    an already-expired quotation is a real no-op, never a duplicate
    history entry with a different timestamp each time — enforced by the
    store's own no-op-if-already-non-PENDING guard."""
    all_quotations = quotation_source.load_quotations()
    excluded = quotation_source.duplicate_quote_nos(all_quotations)
    # 2026-12-13: never stamp EXPIRED on a quotation that was AWARDED —
    # the sweep would be recording a false outcome on a won order.
    excluded |= closed_quote_nos(all_quotations)
    newly_expired: list[str] = []
    for q in all_quotations:
        quote_no = q.get("quote_no")
        if not quote_no or quote_no in excluded:
            continue
        existing = status_store.get(quote_no)
        if existing is not None and existing.status != PENDING:
            continue
        validity_date = quotation_source.implied_validity_date(q, config.default_validity_days)
        if validity_date is not None and validity_date < today:
            status_store.mark_expired_by_system(quote_no)
            newly_expired.append(quote_no)
    return newly_expired
