"""Kill switch for the Sales-Invoice auto stock deduction.

Urgent fix, 2026-12-03 (owner report): the Invoices page claimed
"auto-deducts stock", but Tally is the real source of truth for stock and
these same invoices are also entered in Tally — so every deduction here
double-counts the dispatch (once from the portal, once from Tally's own
voucher). Confirmed on inspection: the feature had never actually fired
on a real invoice (0 entries in data/stock_transactions.json are marked
`auto_deducted`; the matching audit in agent_core/data_accuracy/
service.py found the same thing independently), so there is no real data
to reverse — but the code path was live and would double-count the next
time someone saved a real invoice, so it is disabled by default here
rather than left armed.

Same convention as agent_core.notifications.live_send_gate.
is_live_send_enabled(): an env var, unset/anything but the literal
string "true" (case-insensitive) means disabled. Flipping this on is a
deliberate, reversible choice — never done by editing .env from this
session; the owner sets it when ready."""
from __future__ import annotations

import os


def is_stock_deduction_enabled() -> bool:
    return os.getenv("PORTAL_STOCK_DEDUCTION_ENABLED", "false").strip().lower() == "true"
