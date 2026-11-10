"""P&L provisional -> final switch — MASTER TASK v3, Item 7 (2026-11-10).

reference/pnl_confirmation.json is the ONE owner-editable setting this
item asks for (a config file, never code): a list of fiscal-year
periods ("2025-26"-style, April-March — the same convention
smart_accounts.py::_fiscal_year_bounds() already uses) the accountant
has reviewed and signed off on. A period not listed here — or any
period, once its entry is removed — stays provisional; this module
makes no judgement of its own about whether a period SHOULD be
confirmed, it only reports what the config file says.

Read fresh on every call — this is a rare, human-edited file (an
accountant signs off on a whole fiscal year at a time), not a hot-path
lookup like reference/SERVICE_ITEMS.json's classify_stock_item(), so
no caching is needed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_PNL_CONFIRMATION_PATH = Path(__file__).resolve().parent.parent.parent / "reference" / "pnl_confirmation.json"

CONFIRMED_STATUS = "accountant_confirmed"


def get_pnl_confirmation(period: str) -> dict[str, Any] | None:
    """Returns the confirmation record for this exact period string
    (e.g. "2025-26") if the accountant has confirmed it — pnl_status
    must be exactly "accountant_confirmed", every other value (or a
    missing/malformed file) means "not confirmed", never an error."""
    try:
        with open(_PNL_CONFIRMATION_PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None

    for entry in data.get("confirmations", []):
        if entry.get("period") == period and entry.get("pnl_status") == CONFIRMED_STATUS:
            return entry
    return None


def is_period_confirmed(period: str) -> bool:
    return get_pnl_confirmation(period) is not None
