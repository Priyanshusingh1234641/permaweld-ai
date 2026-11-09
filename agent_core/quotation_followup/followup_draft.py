"""Tender & Quotation Agent — quotation follow-up message drafts,
MASTER TASK v3, Part 8.

Pure functions only — no I/O, no send. Reuses the exact same "pending,
no recorded follow-up within the configured window" detection
`quotation_followup_service.py`'s own `sweep_now()` already uses — never
a new staleness rule. This module only turns an already-identified
stale quotation into a plain-language draft follow-up message.

DRAFT MODE ONLY: nothing here sends anything. Queuing a draft (see
followup_draft_service.py) only ever writes to the local TEST MODE
outbox (agent_core/notifications/test_mode_outbox.py). The "to" field
is the customer's real name, not a real email/phone — this app tracks
no customer contact info anywhere.
"""
from __future__ import annotations

from datetime import date
from typing import Any


def build_quotation_followup_draft(quote_no: str, client_name: str, quote_date: date | None = None) -> dict[str, str]:
    """One plain-language follow-up draft for a quotation that has had
    no recorded response. `quote_no`/`client_name`/`quote_date` are
    already-real fields from the quotation record — this function only
    renders text."""
    subject = f"Following up on Quotation {quote_no}"
    date_clause = f" dated {quote_date.isoformat()}" if quote_date else ""
    body = (
        f"Dear {client_name},\n\n"
        f"We wanted to follow up on our quotation {quote_no}{date_clause}. Please let us know if you "
        "need any clarification, or if you would like to proceed.\n\n"
        "We are happy to answer any questions.\n\n"
        "Thank you,\nPermaweld"
    )
    return {"subject": subject, "body": body}


def build_quotation_followup_drafts(
    quotations: list[dict[str, Any]],
    parse_date_fn,
    today: date,
    min_days_since_sent: int,
    is_pending_fn,
) -> list[dict[str, Any]]:
    """`quotations` is `quotation_source.load_quotations()` verbatim.
    `is_pending_fn(quote_no) -> bool` and `parse_date_fn(str) -> date |
    None` are injected (not imported directly) so this stays a pure
    function, independently testable without the real quotation_status_
    store or quotation_source module — the caller
    (followup_draft_service.py) wires the real ones."""
    drafts: list[dict[str, Any]] = []
    for q in quotations:
        quote_no = q.get("quote_no")
        if not quote_no or not is_pending_fn(quote_no):
            continue
        quote_date = parse_date_fn(q.get("date"))
        if quote_date is None or (today - quote_date).days < min_days_since_sent:
            continue
        client_name = q.get("client_name") or q.get("client") or ""
        if not client_name:
            continue
        draft = build_quotation_followup_draft(quote_no, client_name, quote_date)
        drafts.append({"quote_no": quote_no, "client_name": client_name, "quote_date": quote_date.isoformat(), **draft})
    return drafts
