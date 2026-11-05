"""Owner decision (2026-11-05) — Tally-only mode.

The single place that defines which underlying source sales/purchase/
outstanding/stock/P&L data is allowed to come from. Default (and, per
the owner's explicit instruction, the ONLY supported value right now)
is "tally" — no silent Excel/JSON fallback for any of these. Reading
DATA_SOURCE=excel is kept as an explicit, visible escape hatch (never
the default, never triggered automatically just because Tally has no
data for a given period) for a future owner decision to roll back —
the standing "DATA_SOURCE rollback" concept from the prior task, now
narrowed to an explicit opt-in instead of an automatic fallback.

is_tally_only() is what every switched loader below calls before
deciding whether to raise/return NOT_AVAILABLE instead of silently
reading a stale Excel file.
"""
from __future__ import annotations

import os

DEFAULT_DATA_SOURCE = "tally"


def get_data_source_mode() -> str:
    value = (os.environ.get("DATA_SOURCE") or DEFAULT_DATA_SOURCE).strip().lower()
    return value if value in ("tally", "excel") else DEFAULT_DATA_SOURCE


def is_tally_only() -> bool:
    return get_data_source_mode() == "tally"
