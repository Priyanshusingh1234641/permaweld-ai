"""Contribution: sales value minus cost of goods, as far as the data allows.

Built for the MD's brief (2026-12-14): contribution per product, per
import shipment, the effect of the rupee on import cost, and the margin
on fixed-price contracts.

READ private_docs/CONTRIBUTION_DATA_CHECK.md FIRST. It measures what
Tally actually holds, and the short version governs everything here:

  - Sales detail is complete (158 of 158 vouchers last quarter carry
    stock lines).
  - Cost detail is not. Imports — which are the bulk of the business —
    are booked with NO stock lines at all, so there is no quantity and
    therefore no per-unit cost in Tally. 46.6% of last quarter's sales
    value is for items that have never once appeared on a purchase line.
  - There is no batch number, no bill of entry and one single godown, so
    FIFO lot matching is impossible. The order number in the voucher
    narration is the only shipment key that exists.
  - No contract rate exists anywhere, in Tally or in this app.

So the engine computes what the data supports, labels every figure with
the method that produced it, and reports "not available" for the rest.
It never estimates a cost without saying so.
"""
from agent_core.contribution.config import (  # noqa: F401
    ALLOCATION_BY_VALUE,
    ALLOCATION_EXACT,
    COST_METHODS,
    METHOD_GROUP_LEDGER,
    METHOD_LANDED_TEMPLATE,
    METHOD_PURCHASE_LINE_WAVG,
    METHOD_UNAVAILABLE,
    method_label,
)
from agent_core.contribution.shipments import (  # noqa: F401
    Shipment,
    build_shipments,
    coverage,
    parse_exchange_rate,
    parse_order_no,
    parse_usd,
    rate_history,
)
