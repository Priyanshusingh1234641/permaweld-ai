"""Shared rules for the Portal Upgradation modules (Mani's 21 May 2026
email): Tenders/Quotations, Awarded and Sales.

Framework-agnostic and side-effect free so it is testable without FastAPI,
Express or any real data file — which the earlier quotation work proved
matters: a non-hermetic test burned eight real quotation numbers out of
the live series. Nothing in this package reads or writes `data/`.

  states.py  — Indian states + UTs with GST state codes (one source of
               truth; the list used to be duplicated in two places and
               carried no codes)
  money.py   — invoice-correct 2dp rounding, Indian amount-in-words
  gst.py     — the single GST split / totals calculation
  gstin.py   — optional-but-format-checked GSTIN
  permissions.py — which desk may read/write which module
  store.py   — the shared JSON store: ownership, uniqueness, audit,
               atomic writes (path injected, so tests stay hermetic)
"""
from .gst import DEFAULT_GST_RATE, GST_RATES, InvalidGstRateError, compute_totals, line_total
from .gstin import InvalidGstinError, normalise_gstin, validate_gstin
from .money import amount_in_words, money2, number_to_indian_words
from .permissions import (
    MODULE_AWARDED,
    MODULE_QUOTATION,
    MODULE_SALES,
    MODULE_TENDER,
    MODULES,
    OWNING_DESK,
    PortalPermissionError,
    can_read,
    can_write,
    require_read,
    require_write,
    sales_visible_to,
)
from .store import DuplicateKeyError, PortalStore, RecordNotFoundError
from .states import (
    GST_STATE_CODES,
    HOME_STATE,
    HOME_STATE_CODE,
    INDIAN_STATES,
    canonical_state,
    is_home_state,
    state_code_for,
)

__all__ = [
    "DEFAULT_GST_RATE", "GST_RATES", "InvalidGstRateError", "compute_totals", "line_total",
    "InvalidGstinError", "normalise_gstin", "validate_gstin",
    "amount_in_words", "money2", "number_to_indian_words",
    "MODULE_AWARDED", "MODULE_QUOTATION", "MODULE_SALES", "MODULE_TENDER", "MODULES", "OWNING_DESK",
    "PortalPermissionError", "can_read", "can_write", "require_read", "require_write",
    "sales_visible_to",
    "DuplicateKeyError", "PortalStore", "RecordNotFoundError",
    "GST_STATE_CODES", "HOME_STATE", "HOME_STATE_CODE", "INDIAN_STATES",
    "canonical_state", "is_home_state", "state_code_for",
]
