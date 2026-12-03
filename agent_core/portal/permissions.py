"""Who may read and write each Portal module.

**THE FINAL ACCESS MATRIX** (owner, 2026-12-03 urgent fix — supersedes
the narrower matrix from earlier the same day, which left Mani blocked
from saving invoices and desk1 blocked from the Awarded page):

                      | quotation | tender | awarded | sales
  --------------------+-----------+--------+---------+-------
  md                  | write     | write  | write   | write
  desk2 Tender (Mani) | write     | write  | write   | write
  desk1 Sales  (Lijo) | write     | read   | read    | write
  desk3 Accounts      | -         | -      | -       | read
  desk4 Stock         | -         | -      | -       | -

This deliberately OVERRIDES the generic "own records only" rule: these
modules are owned by a DESK, not an individual — Mani and Lijo work on
each other's records (and now both write Sales Invoices) by design.

desk1 writes QUOTATIONS too — owner decision, 2026-12-03: "KEEP desk1 in
QUOTATION_ROLES, Lijo (Sales desk) also creates quotations." Within
quotations the "own records only" rule still applies per user/desk (the
quotation router's own `_require_ownership(saved_by)` check) — this
matrix is the module-level gate, not a replacement for it.

AWARDED is read by both desks on purpose: Lijo must open Mani's Awarded
entry to raise the invoice from it; md/desk2 may add or edit, desk1 may
only list and view (no add/edit — enforced here AND by the frontend
hiding the controls, never only the frontend).

desk2 on SALES is now full READ+WRITE, same as desk1 — this was the Bug 1
fix: Mani saving an invoice previously hit "Your role does not have
permission to view this." because this module gave desk2 read-only
access scoped to their own chains (`sales_visible_to`, still defined
below for any future narrower need, but no longer called for desk2 —
a full-write role sees the whole list like every other write role here).

This module is the single source of truth for Express, FastAPI AND the
frontend: next-app/lib/domain/roles.ts's constants are checked against
this exact matrix by tests/test_portal_permissions_contract.py (Python
side) and next-app/tests/role-permissions-contract.test.ts (frontend
side), both of which load docs/permissions_matrix.json — a plain JSON
mirror of the table above, kept in sync by hand but verified by both
test suites so a drift between any two of {this file, roles.ts, the
Express route gates} fails a test instead of shipping silently (Bug 2's
real cause: AWARDED_ROLES and TENDER_ROLES were two independently
maintained frontend lists that happened to diverge).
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
    "desk2": {MODULE_QUOTATION: WRITE, MODULE_TENDER: WRITE, MODULE_AWARDED: WRITE, MODULE_SALES: WRITE},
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
    """Retired for desk2 as of the 2026-12-03 final matrix — desk2 now has
    full WRITE on Sales, so there is no more "desk2 sees only their own
    chain" scoping; a write role sees the whole list like every other
    write role here. Kept defined (still unit-tested on its own, pure
    behaviour) in case a FUTURE role needs this exact scoped-read shape
    again — nothing currently calls it with a role that triggers the
    filter below, so it is presently a no-op passthrough for every real
    caller."""
    if role == MD_ROLE or role != "desk2":
        return list(invoices)
    return [inv for inv in invoices if (inv.get("offer_no") or "") in own_offer_nos]
