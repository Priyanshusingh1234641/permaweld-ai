"""Who may read and write each Portal module.

From the owner's 2026-12-03 clarification, which deliberately OVERRIDES
the generic "own records only" rule: these modules are owned by a DESK,
not by an individual, because Mani and Lijo work on each other's records
by design — Lijo must be able to open Mani's Awarded entry to raise the
invoice for it.

                      | quotation | tender | awarded | sales
  --------------------+-----------+--------+---------+-------
  md                  | write     | write  | write   | write
  desk2 Tender (Mani) | write     | write  | write   | read
  desk1 Sales  (Lijo) | write     | read   | read    | write
  desk3 Accounts      | -         | -      | -       | read
  desk4 Stock         | -         | -      | -       | -

desk1 writes QUOTATIONS as well — owner decision, 2026-12-03: "KEEP desk1
in QUOTATION_ROLES, Lijo (Sales desk) also creates quotations." Within
quotations the "own records only" rule still applies per user/desk, which
is the quotation router's own `_require_ownership(saved_by)` check — this
matrix is the module-level gate, not a replacement for it.

AWARDED is the one place the desks deliberately read each other's work:
Lijo must open Mani's Awarded entry to raise the invoice from it, so that
is a whole-desk read rather than own-records-only.

`read` for desk2 on sales is scoped further by the caller: Mani sees only
the invoices that chain back to a quotation his desk owns (see
`sales_visible_to`).

This module is the single source of truth for both Express and FastAPI
and is enforced on BOTH — the frontend role lists in
next-app/lib/domain/roles.ts only decide what to render.
"""
from __future__ import annotations

MODULE_QUOTATION = "quotation"
# The tender TRACKER (tenders.json) is a separate module from quotation
# documents (quote_log.json). They were briefly the same, which made the
# owner's "desk1 also creates quotations" decision leak into tender
# tracking — desk2's own work — and left FastAPI disagreeing with the
# Express gate, which had always been desk2+md there.
MODULE_TENDER = "tender"
MODULE_AWARDED = "awarded"
MODULE_SALES = "sales"
MODULES = (MODULE_QUOTATION, MODULE_TENDER, MODULE_AWARDED, MODULE_SALES)

READ = "read"
WRITE = "write"

# role -> module -> READ | WRITE. A module absent from a role's map means
# no access at all. md is handled separately so a new module can never
# accidentally be invisible to the owner.
_MATRIX: dict[str, dict[str, str]] = {
    "desk2": {MODULE_QUOTATION: WRITE, MODULE_TENDER: WRITE, MODULE_AWARDED: WRITE, MODULE_SALES: READ},
    "desk1": {MODULE_QUOTATION: WRITE, MODULE_TENDER: READ, MODULE_AWARDED: READ, MODULE_SALES: WRITE},
    "desk3": {MODULE_SALES: READ},
    "desk4": {},
}

MD_ROLE = "md"

# The desk that owns each module's records, used to stamp created_by's
# desk and to decide whose records a desk may edit.
OWNING_DESK: dict[str, str] = {
    MODULE_QUOTATION: "desk2",
    MODULE_TENDER: "desk2",
    MODULE_AWARDED: "desk2",
    MODULE_SALES: "desk1",
}


class PortalPermissionError(PermissionError):
    """Raised with a plain-English message the UI can show as-is."""


def _module(module: str) -> str:
    if module not in MODULES:
        raise ValueError(f"unknown portal module {module!r}")
    return module


def can_read(module: str, role: str) -> bool:
    _module(module)
    if role == MD_ROLE:
        return True
    return _MATRIX.get(role, {}).get(module) in (READ, WRITE)


def can_write(module: str, role: str) -> bool:
    _module(module)
    if role == MD_ROLE:
        return True
    return _MATRIX.get(role, {}).get(module) == WRITE


_LABELS = {
    MODULE_QUOTATION: "quotations",
    MODULE_TENDER: "tender entries",
    MODULE_AWARDED: "awarded entries",
    MODULE_SALES: "sales invoices",
}


def require_read(module: str, role: str) -> None:
    if not can_read(module, role):
        raise PortalPermissionError(f"Your role does not have access to {_LABELS[_module(module)]}")


def require_write(module: str, role: str) -> None:
    _module(module)
    if can_write(module, role):
        return
    if can_read(module, role):
        # The far more common and more confusing case — say which desk owns
        # it rather than a bare "access denied".
        raise PortalPermissionError(
            f"You can view {_LABELS[module]} but not change them — "
            f"that is the {OWNING_DESK[module]} desk's work"
        )
    raise PortalPermissionError(f"Your role does not have access to {_LABELS[module]}")


def sales_visible_to(role: str, invoices: list[dict], own_offer_nos: set[str]) -> list[dict]:
    """desk2's read access to Sales is scoped to invoices that chain back
    to one of their own quotations/tenders (the owner's wording: "read-only
    view of Sales Invoices linked to their quotations"). Everyone else with
    read access on the module sees the whole list.

    An invoice with no offer_no at all is NOT shown to desk2 — it cannot be
    established as theirs, and guessing would leak another desk's invoice.
    """
    if role == MD_ROLE or role != "desk2":
        return list(invoices)
    return [inv for inv in invoices if (inv.get("offer_no") or "") in own_offer_nos]
