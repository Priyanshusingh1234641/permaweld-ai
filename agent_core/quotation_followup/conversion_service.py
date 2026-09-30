"""Quotation Follow-up — quotation-to-order conversion, Phase 58 Section 4.

No order-creation API exists anywhere in this codebase (verified directly
— no `Order`/`create_order`/order store of any kind was found in
`fastapi_service`, `agent_core`, or `server/src`). Per Section 4's own
explicit instruction ("If the existing application does not have a
complete order-creation API, expose the actual limitation and implement
only the supported parts. Do not create fake orders."), this module does
NOT invent an Order entity, pricing/tax recomputation, or a new
order-creation flow. It implements exactly the supported part: **recording
the real fact that a quotation converted**, with a human-supplied
reference to wherever the real order/invoice actually lives (e.g. a real
`sales_data.xlsx` voucher number the user can independently verify) —
always a deliberate human action, never automatic, and never re-doable
once recorded (idempotent — a second conversion attempt for an
already-converted quotation is rejected, not silently repeated).
"""
from __future__ import annotations

from agent_core.quotation_followup import quotation_source
from agent_core.quotation_followup.quotation_status_store import (
    ACCEPTED,
    CONVERTED,
    PENDING,
    QuotationStatusStore,
    UnauthorizedFollowUpChangeError,
    get_quotation_status_store,
)


class QuotationNotFoundError(Exception):
    pass


class AlreadyConvertedError(Exception):
    pass


class ConversionNotAllowedError(Exception):
    pass


def convert_quotation_to_order(
    quote_no: str,
    order_reference: str,
    username: str,
    role: str,
    notes: str = "",
    store: QuotationStatusStore | None = None,
) -> dict:
    """Section 4's full validation chain, in order:
    1. RBAC (delegated to the store's own check).
    2. The quotation genuinely exists in the real source.
    3. Not already converted (idempotent — never a duplicate conversion).
    4. Current status must be ACCEPTED, or PENDING with an explicit human
       override reason in `notes` — REJECTED/EXPIRED quotations are never
       convertible (Section 4: "do not create an order automatically
       merely because a quotation is old... or nearing expiry" — and
       certainly never for one already rejected).
    5. A real, non-blank order_reference is required — never a
       fabricated one.
    """
    store = store or get_quotation_status_store()

    if not order_reference or not order_reference.strip():
        raise ValueError("A real order/invoice reference is required to record a conversion — never left blank.")

    quotation = quotation_source.get_quotation(quote_no)
    if quotation is None:
        raise QuotationNotFoundError(f"No real quotation found for quote_no={quote_no!r}")

    existing = store.get(quote_no)
    if existing is not None and existing.status == CONVERTED:
        raise AlreadyConvertedError(
            f"quote_no={quote_no!r} was already converted (order_reference={existing.order_reference!r}, "
            f"by {existing.updated_by!r} at {existing.updated_at}) — a quotation is never converted twice."
        )

    current_status = existing.status if existing is not None else PENDING
    if current_status == PENDING and not notes.strip():
        raise ConversionNotAllowedError(
            "This quotation has not been marked ACCEPTED — converting a still-PENDING quotation requires an "
            "explicit note explaining why (e.g. a verbal confirmation), never a silent default."
        )
    if current_status not in (ACCEPTED, PENDING):
        raise ConversionNotAllowedError(
            f"quote_no={quote_no!r} is {current_status} — only an ACCEPTED (or explicitly justified PENDING) "
            "quotation can be converted."
        )

    try:
        record = store.mark_converted(quote_no, order_reference.strip(), username, role, notes.strip())
    except UnauthorizedFollowUpChangeError:
        raise

    return {
        "quote_no": quote_no,
        "status": record.status,
        "order_reference": record.order_reference,
        "converted_by": record.updated_by,
        "converted_at": record.updated_at,
        "quotation_client": quotation.get("client_name", quotation.get("client", "")),
        "quotation_grand_total": quotation.get("grand_total"),
    }
