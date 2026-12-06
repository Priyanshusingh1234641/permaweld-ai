"""Regenerates reference/PERMABOT_DATA_DICTIONARY.md.

The dictionary has exactly ONE source: the view definitions in
agent_core/analytics_store/ask_views.py. That same source is what the
model is given in its system prompt, so the document and the prompt can
never disagree about what a column means — the document is a rendering of
the prompt's own text, not a second copy maintained by hand.

Read-only: reads the analytics store to find out which views genuinely
exist, writes one markdown file, touches nothing else.

    python scripts/generate_permabot_data_dictionary.py
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

OUTPUT_PATH = REPO_ROOT / "reference" / "PERMABOT_DATA_DICTIONARY.md"

HEADER = """# PermaBot data dictionary

Every table and column PermaBot can query, and what each one really
means. This is the ask-anything data layer: one read-only view per
business concept, over the already-synced Tally data.

**This file is generated.** Do not edit it by hand — edit the view
definitions in `agent_core/analytics_store/ask_views.py` and re-run
`python scripts/generate_permabot_data_dictionary.py`. The same text is
what the model is given in its system prompt, so there is only one copy
of the answer to "what does this column mean".

## How to read it

- Every figure is in rupees unless the column says otherwise, and every
  amount is **positive** — Tally's own sign conventions (purchase lines
  and creditor balances are negative in the source) are normalised in the
  view, not left for a query to remember.
- `fiscal_year` is the Indian April-March convention, e.g. `2026-27`
  means 1-Apr-2026 to 31-Mar-2027.
- A `NOTE:` line is a real, confirmed limitation of that data, not a
  disclaimer. Ignoring one produces a confident wrong answer — the
  purchase-lines note is the clearest example.
- `canonical_customer_id` is an internal join key. It is never shown to
  a user.

## The two rules that matter most

1. **Totals come from the voucher-level views.** `v_sales_vouchers` for
   sales, `v_purchase_vouchers` for purchases. Both were verified live
   against Tally's own Sales and Purchase Registers.
2. **Product detail comes from the line views.** `v_sales_lines` for
   which products sold to whom. Never build a *total* from
   `v_purchase_lines` — a majority of real purchase vouchers carry no
   stock line at all.

## Guardrails on querying

Queries run through `agent_core/analytics_store/sql_tool.py`, which
enforces, in code: SELECT only (DuckDB's own parser rejects everything
else), only the views below, one statement per call, no table functions,
no file or network access, a row cap, and a time limit. Every query —
allowed or refused — is appended to
`data/analytics_store/sql_query_log.jsonl`.

---

"""


def main() -> int:
    from agent_core.analytics_store.ask_views import ASK_VIEW_NAMES, data_dictionary_text
    from agent_core.analytics_store.sql_tool import list_queryable_tables

    available = list_queryable_tables()
    missing = [name for name in ASK_VIEW_NAMES if name not in available]

    body = data_dictionary_text(available=available or None)
    lines = [HEADER]
    lines.append(f"_Generated {date.today().isoformat()} — {len(available) or len(ASK_VIEW_NAMES)} tables available._\n")
    if missing:
        lines.append(
            "The following tables are defined but are NOT currently queryable, because their underlying "
            "source produced no rows at the last rebuild (an empty source is deliberately not created as a "
            "table — see `agent_core/analytics_store/build.py`): "
            + ", ".join(f"`{name}`" for name in missing)
            + ".\n"
        )
    lines.append("```")
    lines.append(body)
    lines.append("```")
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT_PATH} ({len(available)} tables, {len(missing)} unavailable)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
