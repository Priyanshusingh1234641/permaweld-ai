"""Quotation Follow-up — real quotation source access, Phase 58 Section 1.

Reads the SAME `data/quotations/quote_log.json` file
`fastapi_service/routers/quotation.py` already writes to, and the SAME
file `agent_core.customer_identity.population._quotation_names()` already
reads — anchored to this file's own location, mirroring that exact
precedent (never a bare relative `Path("data")/...`, the recurring defect
class Phase 45-47 fixed repeatedly). This module never writes to
quote_log.json — that remains quotation.py's own exclusive write path.

Real, verified finding (not assumed): quote_log.json has **no status
field and no stored validity/expiry date** — `fastapi_service/routers/
quotation.py::intelligence_summary()`'s own docstring already documents
that a quotation is only ever logged AFTER its PDF is generated (no
separate draft-save step), and every generated quotation's `terms` list
defaults to the same boilerplate including "Prices are valid for 30
days." There is no per-quotation stored expiry date to read. This module
therefore computes an IMPLIED validity date from `quote_date +
configured default_validity_days` — a real, disclosed, configurable
assumption (Section 2: "Make follow-up intervals configurable by
authorized users"), never a fabricated stored fact.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

QUOTE_LOG_PATH = Path(__file__).resolve().parents[2] / "data" / "quotations" / "quote_log.json"

DEFAULT_VALIDITY_DAYS = 30  # matches QUOTE_TERMS_DEFAULT's own "valid for 30 days" boilerplate


def load_quotations() -> list[dict[str, Any]]:
    """Read-only. Returns the real logged quotations, oldest first (the
    same order quote_log.json is stored in) — never mutated here."""
    if not QUOTE_LOG_PATH.exists():
        return []
    try:
        with open(QUOTE_LOG_PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def get_quotation(quote_no: str) -> dict[str, Any] | None:
    for q in load_quotations():
        if q.get("quote_no") == quote_no:
            return q
    return None


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def implied_validity_date(quotation: dict[str, Any], validity_days: int = DEFAULT_VALIDITY_DAYS) -> date | None:
    quote_date = parse_date(quotation.get("date"))
    if quote_date is None:
        return None
    return quote_date + timedelta(days=validity_days)


def duplicate_quote_nos(quotations: list[dict[str, Any]] | None = None) -> set[str]:
    """The exact same (client, date) grouping rule
    `quotation.py::intelligence_summary()`'s `possible_duplicates` already
    uses — reused, not reinvented (Section 1: "Exclude... duplicate
    records"). Returns every quote_no EXCEPT the earliest-created one in
    each duplicate group — the earliest stays eligible for follow-up, the
    rest are excluded as likely re-issues of the same quotation."""
    quotations = quotations if quotations is not None else load_quotations()
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for q in quotations:
        key = (str(q.get("client_name", q.get("client", ""))).strip().lower(), str(q.get("date", "")))
        if not key[0]:
            continue
        groups.setdefault(key, []).append(q)

    excluded: set[str] = set()
    for group in groups.values():
        if len(group) <= 1:
            continue
        ordered = sorted(group, key=lambda q: q.get("created_at", ""))
        for q in ordered[1:]:
            no = q.get("quote_no")
            if no:
                excluded.add(no)
    return excluded
