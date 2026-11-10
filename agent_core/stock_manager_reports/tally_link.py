"""Confirms a dispatch row's derived `tally_voucher_no`
(PMB/<FY>/<Inv.No.> — see parser.py's derive_tally_voucher_no(), STEP
1's own deterministic-linkage finding) against REAL Tally sales
vouchers actually ingested into TallyHistoricalStore — MASTER TASK v3,
Stock Manager Excel ingestion STEP 2's own "link to Tally invoices
where possible" requirement. The derivation itself is deterministic,
but "where possible" means never presenting it as a confirmed link
without checking it against real data first — a dispatch row dated
before this app ever ingested that invoice, or simply mis-keyed,
would otherwise look linked when it is not.
"""
from __future__ import annotations

from typing import Any


def get_real_sales_voucher_numbers() -> set[str]:
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    return {
        r["data"]["voucher_no"]
        for r in store.list_all("sales")
        if (r.get("data") or {}).get("voucher_no")
    }


def annotate_tally_link_status(rows: list[dict[str, Any]], real_voucher_numbers: set[str] | None = None) -> list[dict[str, Any]]:
    """Returns new dicts (never mutates the input) with one added field,
    `tally_link_confirmed`: True only when `tally_voucher_no` matches a
    REAL ingested Tally sales voucher exactly — never assumed true just
    because the derivation itself succeeded."""
    voucher_numbers = real_voucher_numbers if real_voucher_numbers is not None else get_real_sales_voucher_numbers()
    out = []
    for row in rows:
        confirmed = row.get("tally_voucher_no") in voucher_numbers
        out.append({**row, "tally_link_confirmed": confirmed})
    return out
