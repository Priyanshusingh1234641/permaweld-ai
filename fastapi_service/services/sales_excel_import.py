"""Sales/Dispatch Excel Import — Stock module -> Sales tab.

Appends genuinely NEW sales/dispatch rows from an uploaded workbook into
the same, real, already-live mechanisms the application already uses for
a manually-entered sale:

  - utils.data_entry.add_sales_entry() — the exact function
    POST /data-entry/sales already calls, which appends to the "New
    Entries" sheet inside the real sales_data.xlsx register (the same
    file utils.sales_loader.py reads for /sales, Sales Intelligence, and
    the AI assistant — see this phase's fix to that loader, which taught
    it to read that sheet back for the first time).

No new storage for the sales record itself, no new "sales" concept, and
no write to the historical year sheets — those are never touched by this
module.

CONFIRMED DISPATCH STOCK LEDGER (business rule, approved): a sales import
row — on its own — is NOT a confirmed physical dispatch and must never
move calculated stock by itself. Earlier in this project's history this
module called utils.stock_loader.update_stock_dispatch() unconditionally
for every newly-inserted row (mirroring fastapi_service/routers/
invoices.py::_deduct_stock()'s real-invoice behavior). That was changed
per explicit business-rule approval: commit_import() now only creates
REVIEW-STATE candidates in the separate dispatch ledger
(services.dispatch_ledger.create_dispatch_candidates()) — pending_
confirmation, unmapped_product_review, ambiguous_product_review, or
reconciliation_required. Only an explicit, separately authorized
POST /stock/dispatch-ledger/{id}/confirm call (services.dispatch_ledger.
confirm_dispatch()) ever affects calculated stock. The manually
maintained Excel Balance column remains completely untouched either way
— see STOCK_RECONCILIATION_RULES.md.
"""
from __future__ import annotations

import hashlib
import io
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import pandas as pd

from core import config  # noqa: F401 — sets sys.path to the repo root

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB — generous for a sales register, bounded against abuse
MAX_ROWS_PER_SHEET = 20_000  # a hard ceiling against an accidental/malicious giant workbook
ALLOWED_EXTENSIONS = {"xlsx", "xls"}

# A single process-wide lock around the whole read-existing -> decide-new
# -> write sequence. This prevents two concurrent import commits (or an
# import commit racing a manual /data-entry/sales POST) within THIS
# running process from both deciding the same row is "new" and double-
# inserting it — the same race a naive read-modify-write JSON/Excel append
# is otherwise exposed to. Documented limitation: this does not protect
# against multiple separate OS processes (e.g. two uvicorn workers) — see
# this phase's report.
_IMPORT_LOCK = threading.Lock()

# ---------------------------------------------------------------------------
# Column mapping
# ---------------------------------------------------------------------------

REQUIRED_FIELDS = ("date", "client_name", "product", "quantity", "rate")

_HEADER_ALIASES: dict[str, str] = {
    "date": "date", "transaction date": "date", "sale date": "date", "invoice date": "date",
    "client": "client_name", "client name": "client_name", "customer": "client_name",
    "customer name": "client_name", "party": "client_name", "party name": "client_name",
    "billed to": "client_name", "consignee": "client_name",
    "product": "product", "item": "product", "description": "product",
    "product name": "product", "item description": "product", "product/item": "product",
    "qty": "quantity", "quantity": "quantity", "units": "quantity", "qty dispatched": "quantity",
    "rate": "rate", "price": "rate", "unit price": "rate", "unit rate": "rate",
    "voucher no": "voucher_no", "voucher": "voucher_no", "voucher no.": "voucher_no",
    "invoice no": "voucher_no", "invoice number": "voucher_no", "invoice no.": "voucher_no",
    "bill no": "voucher_no", "ref no": "voucher_no", "reference no": "voucher_no",
    "state": "state",
    "salesperson": "salesperson", "sales person": "salesperson", "sp": "salesperson",
    "narration": "narration", "remarks": "narration", "notes": "narration",
}


def normalize_header(raw: str) -> str:
    """Case/space/underscore-insensitive normalization — the only kind of
    "common header variation" this import safely resolves on its own
    (per the directive's own "unambiguous" qualifier). Never guesses a
    semantically different header into matching (e.g. "Qty In" is left
    unmapped, not silently treated as "quantity" — see the mapping table:
    only exact, known aliases are recognized)."""
    return " ".join(str(raw).strip().lower().replace("_", " ").replace(".", " ").split())


@dataclass
class ColumnMapping:
    # canonical field -> original header text, exactly as it appeared in the sheet
    mapping: dict[str, str]
    missing_required: list[str]
    ambiguous: dict[str, list[str]]  # canonical field -> the >1 raw headers that all mapped to it

    @property
    def ok(self) -> bool:
        return not self.missing_required and not self.ambiguous


def _detect_mapping(headers: list[str], aliases: dict[str, str], required: tuple[str, ...]) -> ColumnMapping:
    by_canonical: dict[str, list[str]] = {}
    for raw in headers:
        norm = normalize_header(raw)
        canonical = aliases.get(norm)
        if canonical:
            by_canonical.setdefault(canonical, []).append(raw)

    ambiguous = {c: raws for c, raws in by_canonical.items() if len(raws) > 1}
    mapping = {c: raws[0] for c, raws in by_canonical.items() if len(raws) == 1}
    missing = [f for f in required if f not in mapping]
    return ColumnMapping(mapping=mapping, missing_required=missing, ambiguous=ambiguous)


def detect_column_mapping(headers: list[str]) -> ColumnMapping:
    return _detect_mapping(headers, _HEADER_ALIASES, REQUIRED_FIELDS)


# ---------------------------------------------------------------------------
# "Billing & Dispatch" format — the REAL workbook ("Daily Stock Billing
# Details"). Two sheets: "Stock" (manually maintained Balance column, never
# read here — see STOCK_SHEET_PATTERN below) and a billing/dispatch log
# sheet (name carries the fiscal year, e.g. "Billing & Dispatch 26-2027",
# and will change next year — matched by substring, not an exact name)
# whose columns are Sl. No., Inv. Date, Inv. No., Customer, Place of
# Delivery, Product, Qty, Courier/Transport, Dkt. No., Dkt. Dt., Delivery
# Dt., Remarks. This has NO rate/amount column at all — never invented,
# see _validate_dispatch_row()'s normalized["rate"] — and its Qty values
# are free text with units ("20 Kgs", "02 Nos"), sometimes describing
# several products in one cell ("10 & 05 Kgs & 10 Ltrs") — never silently
# coerced to a single number, see _parse_dispatch_quantity().
# ---------------------------------------------------------------------------

STOCK_SHEET_PATTERN = re.compile(r"^\s*stock\s*$", re.IGNORECASE)
BILLING_DISPATCH_SHEET_PATTERN = re.compile(r"billing.*dispatch|dispatch.*billing", re.IGNORECASE)

# Required to even attempt row-by-row parsing of a billing/dispatch sheet.
# No "rate" here — this format genuinely has no such column; see the
# module docstring above and requirement to never invent one.
_DISPATCH_REQUIRED_FIELDS = ("date", "client_name", "product", "quantity_display", "voucher_no")

_DISPATCH_HEADER_ALIASES: dict[str, str] = {
    "inv date": "date", "invoice date": "date",
    "inv no": "voucher_no", "inv no.": "voucher_no", "invoice no": "voucher_no",
    "customer": "client_name", "customer name": "client_name",
    "place of delivery": "place_of_delivery", "place": "place_of_delivery",
    "product": "product", "item": "product",
    "qty": "quantity_display", "quantity": "quantity_display",
    "courier/transport": "courier", "courier": "courier", "transport": "courier",
    "dkt no": "docket_no", "docket no": "docket_no",
    "dkt dt": "docket_date", "docket date": "docket_date",
    "delivery dt": "delivery_date", "delivery date": "delivery_date",
    "remarks": "remarks", "remark": "remarks",
}


def detect_dispatch_column_mapping(headers: list[str]) -> ColumnMapping:
    return _detect_mapping(headers, _DISPATCH_HEADER_ALIASES, _DISPATCH_REQUIRED_FIELDS)


def classify_sheet_kind(sheet_name: str, headers: list[str]) -> str:
    """"excluded_stock" (never parsed as sales/dispatch data — requirement
    3/10), "billing_dispatch" (the real workbook's format), or "generic"
    (the original Tally-style sales-register format, untouched)."""
    name = str(sheet_name or "").strip()
    if STOCK_SHEET_PATTERN.match(name):
        return "excluded_stock"
    if BILLING_DISPATCH_SHEET_PATTERN.search(name):
        return "billing_dispatch"
    # Fallback: detect by header signature alone, so a future fiscal
    # year's renamed sheet (or a differently-named copy of the same
    # format) is still recognized rather than silently mis-parsed as the
    # generic format and rejected wholesale for a "missing rate" column.
    normalized = {normalize_header(h) for h in headers}
    signature = sum(1 for sig in ("inv no", "dkt no", "courier/transport", "delivery dt") if sig in normalized)
    if signature >= 2:
        return "billing_dispatch"
    return "generic"


_QTY_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")


def _parse_dispatch_quantity(raw: Any) -> tuple[str, float | None, bool]:
    """Returns (raw text exactly as written — units preserved, best-effort
    single numeric value or None, ambiguous flag). A cell combining several
    products/units with "&" (e.g. "10 & 05 Kgs & 10 Ltrs") is marked
    ambiguous and never collapsed into one guessed number — it is still
    imported (the text is preserved verbatim) but excluded from automatic
    dispatch-ledger candidate creation; see commit_import()."""
    if raw is None:
        return "", None, False
    text = str(raw).strip()
    if not text or text.lower() in ("nan", "none"):
        return "", None, False
    ambiguous = "&" in text
    if ambiguous:
        return text, None, True
    numbers = _QTY_NUMBER_RE.findall(text)
    numeric = float(numbers[0]) if numbers else None
    return text, numeric, False


def _parse_date_dayfirst(value: Any) -> datetime | None:
    """The real workbook's dates are Indian-convention DD.MM.YYYY text
    (e.g. "01.04.2026"). The generic _parse_date() below tries
    dayfirst=False FIRST, which silently mis-parses any ambiguous date
    (day <= 12, e.g. "02.04.2026") as February 4th instead of April 2nd —
    confirmed during this phase's root-cause investigation. This parser
    tries the exact known format first, then falls back to an explicit
    dayfirst=True parse — it never falls back to month-first, which would
    reintroduce that silent corruption for this source."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    if not text or text.lower() in ("nan", "none"):
        return None
    ts = pd.to_datetime(text, format="%d.%m.%Y", errors="coerce")
    if pd.isna(ts):
        ts = pd.to_datetime(text, errors="coerce", dayfirst=True)
    if pd.isna(ts):
        return None
    return ts.to_pydatetime()


def _is_header_repeat_row(raw_row: dict[str, Any], mapping: dict[str, str]) -> bool:
    """The real workbook repeats its header row at the start of every
    month section (verified by direct inspection: openpyxl rows 40, 91,
    125, 169, 208, 248). df.dropna(how="all") does not catch these —
    every mapped cell IS populated, just with the literal header text
    again. True only when every populated mapped cell exactly matches its
    own header label (case/space-insensitive) and at least 3 are
    populated — never a coincidence for real data."""
    checks = 0
    matches = 0
    for field_name, header in mapping.items():
        val = raw_row.get(header)
        if val is None or (isinstance(val, float) and pd.isna(val)):
            continue
        checks += 1
        if str(val).strip().lower() == str(header).strip().lower():
            matches += 1
    return checks >= 3 and checks == matches


def _clean_str(value: Any) -> str:
    """str(value or "").strip() looks safe but isn't: a blank Excel cell
    read via pandas with dtype=object often comes back as float('nan'),
    and float('nan') is TRUTHY in Python (only 0/empty/None/False are
    falsy) — so `nan or ""` evaluates to nan, not "", and str() of that
    produces the literal text "nan" into a field that should be empty.
    Confirmed during this phase's testing (a blank Remarks cell was
    coming out as the string "nan" instead of ""). Every blank-capable
    text field in the dispatch-format parser below goes through this."""
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    s = str(value).strip()
    return "" if s.lower() in ("nan", "none") else s


def _is_dispatch_separator_row(raw_row: dict[str, Any], mapping: dict[str, str]) -> bool:
    """A month-label row (e.g. "2026-APRIL" written into the Place of
    Delivery column, confirmed at openpyxl row 2/41/92/...) or a stray
    note — never a real dispatch line, which always has an invoice
    number, product and quantity. Essential-field blankness is checked
    regardless of what's in OTHER columns (row 126 carries a stray note
    "O-091 NO Invoice" in the Customer column alongside the "2026-JULY"
    month label — still correctly a separator, not a data row)."""
    def get(field_name: str) -> str:
        header = mapping.get(field_name)
        return _clean_str(raw_row.get(header)) if header else ""

    return not get("voucher_no") and not get("product") and not get("quantity_display")


# ---------------------------------------------------------------------------
# Row classification
# ---------------------------------------------------------------------------

@dataclass
class RowOutcome:
    row_number: int  # 1-based, relative to the data rows (excludes header)
    status: str  # "new" | "duplicate" | "conflict" | "rejected"
    reasons: list[str] = field(default_factory=list)
    normalized: dict[str, Any] | None = None
    composite_key: str | None = None


def _composite_key(client_name: str, date_iso: str, product: str, quantity: float, rate: float) -> str:
    raw = f"{client_name.strip().lower()}|{date_iso}|{product.strip().lower()}|{round(quantity, 4)}|{round(rate, 4)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _parse_date(value: Any) -> datetime | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    ts = pd.to_datetime(value, errors="coerce", dayfirst=False)
    if pd.isna(ts):
        ts = pd.to_datetime(value, errors="coerce", dayfirst=True)
    if pd.isna(ts):
        return None
    return ts.to_pydatetime()


def _parse_number(value: Any) -> float | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    try:
        n = float(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return None
    if pd.isna(n):
        return None
    return n


def validate_row(raw_row: dict[str, Any], mapping: dict[str, str], row_number: int) -> RowOutcome:
    reasons: list[str] = []

    def get(field_name: str) -> Any:
        header = mapping.get(field_name)
        return raw_row.get(header) if header else None

    date_val = _parse_date(get("date"))
    client_name = str(get("client_name") or "").strip()
    product = str(get("product") or "").strip()
    quantity = _parse_number(get("quantity"))
    rate = _parse_number(get("rate"))

    if date_val is None:
        reasons.append("Missing or unparseable date")
    if not client_name:
        reasons.append("Missing client/customer name")
    if not product:
        reasons.append("Missing product/item description")
    if quantity is None:
        reasons.append("Missing or non-numeric quantity")
    elif quantity <= 0:
        reasons.append("Quantity must be greater than zero")
    if rate is None:
        reasons.append("Missing or non-numeric rate")
    elif rate < 0:
        reasons.append("Rate cannot be negative")

    if reasons:
        return RowOutcome(row_number=row_number, status="rejected", reasons=reasons)

    voucher_header = mapping.get("voucher_no")
    voucher_no = str(raw_row.get(voucher_header) or "").strip() if voucher_header else ""
    if voucher_no.lower() in ("nan", "none"):
        voucher_no = ""

    date_iso = date_val.strftime("%Y-%m-%d")
    normalized = {
        "date": date_iso,
        "client_name": client_name,
        "product": product,
        "quantity": quantity,
        "rate": rate,
        "voucher_no": voucher_no,
        "state": str(raw_row.get(mapping.get("state")) or "Karnataka").strip() or "Karnataka" if mapping.get("state") else "Karnataka",
        "salesperson": str(raw_row.get(mapping.get("salesperson")) or "").strip() if mapping.get("salesperson") else "",
        "narration": str(raw_row.get(mapping.get("narration")) or "").strip() if mapping.get("narration") else "",
    }
    key = _composite_key(client_name, date_iso, product, quantity, rate)
    return RowOutcome(row_number=row_number, status="new", normalized=normalized, composite_key=key)


def _existing_composite_keys_and_vouchers(existing_entries: list[dict[str, Any]]) -> tuple[set[str], dict[str, dict[str, Any]]]:
    """existing_entries: already-normalized rows from the SAME "New
    Entries" sheet (via utils.sales_loader.load_new_entries()), i.e. every
    row ever saved by /data-entry/sales OR a prior import — this is what
    "re-uploading the same workbook must not create duplicate records"
    and "do not assume invoice number alone is unique" are checked
    against, not the full historical register (a prior YEAR's real
    invoice sharing a coincidental voucher number is not what this import
    is importing new data against)."""
    keys: set[str] = set()
    by_voucher: dict[str, dict[str, Any]] = {}
    for e in existing_entries:
        try:
            date_iso = pd.to_datetime(e.get("date")).strftime("%Y-%m-%d")
        except Exception:
            continue
        client_name = str(e.get("client_name") or "")
        product = str(e.get("product") or "")
        quantity = float(e.get("quantity") or 0)
        rate = float(e.get("rate") or 0)
        keys.add(_composite_key(client_name, date_iso, product, quantity, rate))
        voucher_no = str(e.get("voucher_no") or "").strip()
        if voucher_no:
            by_voucher.setdefault(voucher_no.lower(), {
                "client_name": client_name, "date": date_iso, "product": product,
                "quantity": quantity, "rate": rate,
            })
    return keys, by_voucher


def classify_rows(outcomes: list[RowOutcome], existing_entries: list[dict[str, Any]]) -> list[RowOutcome]:
    """Second pass: reclassify every "new"-so-far row (validate_row already
    rejected malformed ones) against existing data AND against earlier
    rows in this SAME upload. Never mutates a "rejected" outcome."""
    existing_keys, existing_by_voucher = _existing_composite_keys_and_vouchers(existing_entries)
    seen_keys_this_upload: set[str] = set()
    seen_vouchers_this_upload: dict[str, RowOutcome] = {}

    for outcome in outcomes:
        if outcome.status == "rejected":
            continue
        row = outcome.normalized
        assert row is not None

        voucher_no = row["voucher_no"].strip().lower()
        if voucher_no and voucher_no in existing_by_voucher:
            prior = existing_by_voucher[voucher_no]
            same_content = (
                prior["client_name"].strip().lower() == row["client_name"].strip().lower()
                and prior["date"] == row["date"]
                and prior["product"].strip().lower() == row["product"].strip().lower()
                and abs(prior["quantity"] - row["quantity"]) < 1e-6
                and abs(prior["rate"] - row["rate"]) < 1e-6
            )
            if same_content:
                outcome.status = "duplicate"
                outcome.reasons = [f"Voucher No '{row['voucher_no']}' already recorded with identical details"]
            else:
                outcome.status = "conflict"
                outcome.reasons = [f"Voucher No '{row['voucher_no']}' already exists with DIFFERENT details — not auto-updated, needs review"]
            continue

        if outcome.composite_key in existing_keys:
            outcome.status = "duplicate"
            outcome.reasons = ["Identical client, date, product, quantity and rate already recorded"]
            continue

        if outcome.composite_key in seen_keys_this_upload:
            outcome.status = "duplicate"
            outcome.reasons = ["Duplicate of another row earlier in this same file"]
            continue

        if voucher_no and voucher_no in seen_vouchers_this_upload:
            earlier = seen_vouchers_this_upload[voucher_no]
            earlier_row = earlier.normalized
            same_content = (
                earlier_row["client_name"].strip().lower() == row["client_name"].strip().lower()
                and earlier_row["product"].strip().lower() == row["product"].strip().lower()
                and abs(earlier_row["quantity"] - row["quantity"]) < 1e-6
                and abs(earlier_row["rate"] - row["rate"]) < 1e-6
            )
            outcome.status = "duplicate" if same_content else "conflict"
            outcome.reasons = [f"Voucher No '{row['voucher_no']}' repeated within this file" + ("" if same_content else " with different details")]
            continue

        seen_keys_this_upload.add(outcome.composite_key)
        if voucher_no:
            seen_vouchers_this_upload[voucher_no] = outcome

    return outcomes


def _validate_dispatch_row(raw_row: dict[str, Any], mapping: dict[str, str], row_number: int) -> RowOutcome:
    """The "Billing & Dispatch" format's own row parser — a genuinely
    different required-field set and classification shape from
    validate_row() above (no rate, free-text quantity, extra
    courier/docket/delivery/remarks fields to preserve). Never shares
    validate_row() because this source's schema is not a specialization of
    the generic one — forcing it through the same required-rate path is
    exactly the root cause this phase fixes (see module docstring)."""
    def get(field_name: str) -> Any:
        header = mapping.get(field_name)
        return raw_row.get(header) if header else None

    if _is_header_repeat_row(raw_row, mapping):
        return RowOutcome(row_number=row_number, status="skipped", reasons=["Repeated header row (printed again at the start of a month section) — not a data row"])
    if _is_dispatch_separator_row(raw_row, mapping):
        label = str(get("place_of_delivery") or "").strip()
        reason = f"Month/section separator row ('{label}')" if label else "Blank separator row between month sections"
        return RowOutcome(row_number=row_number, status="skipped", reasons=[reason])

    reasons: list[str] = []
    date_val = _parse_date_dayfirst(get("date"))
    client_name = _clean_str(get("client_name"))
    product = _clean_str(get("product"))
    quantity_display, quantity_numeric, quantity_ambiguous = _parse_dispatch_quantity(get("quantity_display"))
    voucher_no = _clean_str(get("voucher_no"))

    if date_val is None:
        reasons.append("Missing or unparseable invoice date")
    if not client_name:
        reasons.append("Missing customer name")
    if not product:
        reasons.append("Missing product description")
    if not quantity_display:
        reasons.append("Missing quantity")
    if not voucher_no:
        reasons.append("Missing invoice number")

    if reasons:
        return RowOutcome(row_number=row_number, status="rejected", reasons=reasons)

    docket_date_val = _parse_date_dayfirst(get("docket_date"))
    delivery_date_val = _parse_date_dayfirst(get("delivery_date"))
    date_iso = date_val.strftime("%Y-%m-%d")

    normalized = {
        "date": date_iso,
        "client_name": client_name,
        "product": product,
        "quantity": quantity_numeric,  # best-effort numeric; None when the cell is ambiguous — never guessed
        "quantity_display": quantity_display,  # raw text, units preserved verbatim — never lost
        "quantity_ambiguous": quantity_ambiguous,
        "rate": None,  # this workbook has no rate/amount column — never invented, see module docstring
        "rate_flagged_for_review": True,
        "voucher_no": voucher_no,
        "place_of_delivery": _clean_str(get("place_of_delivery")),
        "courier": _clean_str(get("courier")),
        "docket_no": _clean_str(get("docket_no")),
        "docket_date": docket_date_val.strftime("%Y-%m-%d") if docket_date_val else None,
        "delivery_date": delivery_date_val.strftime("%Y-%m-%d") if delivery_date_val else None,
        "remarks": _clean_str(get("remarks")),
        "narration": _clean_str(get("remarks")),
    }

    advisories: list[str] = []
    if quantity_ambiguous:
        advisories.append("Quantity describes multiple products/units in one cell — review manually; not posted to the dispatch stock ledger automatically")
    if not normalized["delivery_date"]:
        # Per the directive: a blank Delivery Date is never inferred as
        # either dispatched or not — it is only ever surfaced for review.
        advisories.append("No delivery date recorded yet — shown for review; dispatch/delivery status not assumed either way")

    from services import dispatch_billing_register
    key = dispatch_billing_register.composite_key(voucher_no, product, quantity_display, date_iso)
    return RowOutcome(row_number=row_number, status="new", reasons=advisories, normalized=normalized, composite_key=key)


def classify_dispatch_rows(outcomes: list[RowOutcome]) -> list[RowOutcome]:
    """Duplicate/conflict detection for the billing/dispatch format,
    against services.dispatch_billing_register's own store (never the
    revenue "New Entries" sheet — a different, wholly separate record).

    Deliberately keyed on (invoice_no, product) rather than invoice_no
    alone: the real workbook legitimately repeats one invoice number
    across several lines for different products (e.g. invoice "O-035"
    across 6 lines, each a different product/quantity) — those are
    genuinely new records, not conflicts of each other. A conflict is
    only raised when the SAME (invoice_no, product) pair already exists
    with a DIFFERENT quantity or date."""
    from services import dispatch_billing_register

    existing = dispatch_billing_register.list_entries()
    existing_keys, existing_by_invoice_product = dispatch_billing_register.existing_keys_and_invoice_products(existing)
    seen_keys_this_upload: set[str] = set()
    seen_invoice_product_this_upload: dict[tuple[str, str], RowOutcome] = {}

    for outcome in outcomes:
        if outcome.status != "new":
            continue
        row = outcome.normalized
        assert row is not None
        inv = row["voucher_no"].strip().lower()
        prod = row["product"].strip().lower()

        if outcome.composite_key in existing_keys:
            outcome.status = "duplicate"
            outcome.reasons = ["Identical invoice number, product, quantity and date already recorded"]
            continue
        if outcome.composite_key in seen_keys_this_upload:
            outcome.status = "duplicate"
            outcome.reasons = ["Duplicate of another row earlier in this same file"]
            continue

        prior = existing_by_invoice_product.get((inv, prod))
        if prior is not None and (
            str(prior.get("quantity_display", "")).strip().lower() != row["quantity_display"].strip().lower()
            or prior.get("invoice_date") != row["date"]
        ):
            outcome.status = "conflict"
            outcome.reasons = [f"Invoice '{row['voucher_no']}' / product '{row['product']}' already recorded with a DIFFERENT quantity or date — not auto-updated, needs review"]
            continue

        earlier = seen_invoice_product_this_upload.get((inv, prod))
        if earlier is not None:
            earlier_row = earlier.normalized
            assert earlier_row is not None
            if earlier_row["quantity_display"].strip().lower() != row["quantity_display"].strip().lower() or earlier_row["date"] != row["date"]:
                outcome.status = "conflict"
                outcome.reasons = [f"Invoice '{row['voucher_no']}' / product '{row['product']}' repeated within this file with a DIFFERENT quantity or date"]
            else:
                outcome.status = "duplicate"
                outcome.reasons = ["Duplicate of another row earlier in this same file"]
            continue

        seen_keys_this_upload.add(outcome.composite_key)
        seen_invoice_product_this_upload[(inv, prod)] = outcome

    return outcomes


# ---------------------------------------------------------------------------
# Workbook parsing
# ---------------------------------------------------------------------------

class WorkbookError(Exception):
    pass


@dataclass
class ParsedSheet:
    sheet_name: str
    headers: list[str]
    mapping: ColumnMapping
    outcomes: list[RowOutcome]
    kind: str = "generic"  # "generic" | "billing_dispatch" | "excluded_stock"
    excluded_reason: str | None = None


def parse_workbook(file_bytes: bytes, filename: str) -> list[ParsedSheet]:
    ext = (filename or "").rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise WorkbookError("Unsupported file type — only .xlsx and .xls are accepted")
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise WorkbookError(f"File too large — the limit is {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB")
    if len(file_bytes) == 0:
        raise WorkbookError("The uploaded file is empty")

    try:
        # pandas/openpyxl never evaluates formulas as code and never
        # auto-executes macros — it only reads cached cell values; .xls
        # (xlrd engine) is a legacy binary format with no macro/formula
        # execution surface either. Neither engine touches VBA/XLM content.
        xl = pd.ExcelFile(io.BytesIO(file_bytes))
    except Exception as e:
        raise WorkbookError(f"Could not read this workbook — it may be corrupted or password-protected ({e})")

    if not xl.sheet_names:
        raise WorkbookError("The workbook has no worksheets")

    parsed: list[ParsedSheet] = []
    for sheet_name in xl.sheet_names:
        # Requirement: the Stock sheet (manually maintained Balance
        # column) must never be read as sales/dispatch data — excluded by
        # name alone, before any column parsing is even attempted.
        if STOCK_SHEET_PATTERN.match(str(sheet_name).strip()):
            parsed.append(ParsedSheet(
                sheet_name=sheet_name, headers=[], mapping=ColumnMapping({}, [], {}), outcomes=[],
                kind="excluded_stock",
                excluded_reason="Stock sheet — manually maintained Balance column; never read as sales/dispatch data.",
            ))
            continue

        try:
            df = xl.parse(sheet_name, header=0, dtype=object)
        except Exception as e:
            raise WorkbookError(f"Could not read sheet '{sheet_name}' — it may be corrupted ({e})")

        df = df.dropna(how="all")
        if df.empty:
            parsed.append(ParsedSheet(sheet_name=sheet_name, headers=[], mapping=ColumnMapping({}, list(REQUIRED_FIELDS), {}), outcomes=[]))
            continue
        if len(df) > MAX_ROWS_PER_SHEET:
            raise WorkbookError(f"Sheet '{sheet_name}' has {len(df)} rows — the limit is {MAX_ROWS_PER_SHEET}")

        headers = [str(c).strip() for c in df.columns]
        kind = classify_sheet_kind(sheet_name, headers)

        if kind == "billing_dispatch":
            mapping = detect_dispatch_column_mapping(headers)
            outcomes = []
            if mapping.ok:
                for i, (_, raw_row) in enumerate(df.iterrows(), start=1):
                    outcomes.append(_validate_dispatch_row(dict(raw_row), mapping.mapping, i))
            parsed.append(ParsedSheet(sheet_name=sheet_name, headers=headers, mapping=mapping, outcomes=outcomes, kind="billing_dispatch"))
            continue

        # Generic (original Tally-style sales register) format — unchanged.
        mapping = detect_column_mapping(headers)
        outcomes = []
        if mapping.ok:
            for i, (_, raw_row) in enumerate(df.iterrows(), start=1):
                outcomes.append(validate_row(dict(raw_row), mapping.mapping, i))
        parsed.append(ParsedSheet(sheet_name=sheet_name, headers=headers, mapping=mapping, outcomes=outcomes, kind="generic"))

    return parsed


# ---------------------------------------------------------------------------
# Preview / commit
# ---------------------------------------------------------------------------

# Bounds only the PAYLOAD shown to the caller (a 20,000-row sheet must
# never produce a 20,000-row JSON response) — never the actual set of
# rows classified/written. classify_parsed_sheets() below always works
# against the complete, unbounded row list.
MAX_PREVIEW_ROWS_PER_SHEET = 200


def classify_parsed_sheets(parsed_sheets: list[ParsedSheet]) -> list[tuple[ParsedSheet, list[RowOutcome]]]:
    """The one place classification actually happens — shared by
    build_preview() (read-only, for display) and commit_import() (which
    needs the COMPLETE outcome list, not a capped preview slice, to
    decide what to actually write)."""
    from utils.sales_loader import load_new_entries

    existing_df = load_new_entries()
    existing_entries = existing_df.to_dict("records") if not existing_df.empty else []

    result = []
    for sheet in parsed_sheets:
        if sheet.kind == "excluded_stock":
            result.append((sheet, []))
            continue
        if sheet.kind == "billing_dispatch":
            if not sheet.mapping.ok:
                result.append((sheet, []))
                continue
            result.append((sheet, classify_dispatch_rows(sheet.outcomes)))
            continue
        if not sheet.mapping.ok:
            result.append((sheet, []))
            continue
        result.append((sheet, classify_rows(sheet.outcomes, existing_entries)))
    return result


def _outcomes_to_payload(sheet: ParsedSheet, outcomes: list[RowOutcome]) -> dict[str, Any]:
    if sheet.kind == "excluded_stock":
        return {
            "sheet_name": sheet.sheet_name,
            "headers": sheet.headers,
            "mapping_ok": True,
            "excluded": True,
            "excluded_reason": sheet.excluded_reason,
            "rows": [],
            "row_count": 0,
        }
    if not sheet.mapping.ok:
        return {
            "sheet_name": sheet.sheet_name,
            "headers": sheet.headers,
            "mapping_ok": False,
            "missing_required": sheet.mapping.missing_required,
            "ambiguous": sheet.mapping.ambiguous,
            "rows": [],
        }
    rows = [
        {"row_number": o.row_number, "status": o.status, "reasons": o.reasons, "data": o.normalized}
        for o in outcomes[:MAX_PREVIEW_ROWS_PER_SHEET]
    ]
    payload = {
        "sheet_name": sheet.sheet_name,
        "headers": sheet.headers,
        "mapping_ok": True,
        "mapping": sheet.mapping.mapping,
        "rows": rows,
        "row_count": len(outcomes),
    }
    if sheet.kind == "billing_dispatch":
        payload["kind"] = "billing_dispatch"
    return payload


def _totals(classified: list[tuple[ParsedSheet, list[RowOutcome]]]) -> dict[str, int]:
    totals = {"total_rows": 0, "new": 0, "duplicate": 0, "conflict": 0, "rejected": 0, "skipped": 0}
    for _sheet, outcomes in classified:
        for o in outcomes:
            totals["total_rows"] += 1
            totals[o.status] += 1
    return totals


def build_preview(parsed_sheets: list[ParsedSheet]) -> dict[str, Any]:
    classified = classify_parsed_sheets(parsed_sheets)
    sheets_out = [_outcomes_to_payload(sheet, outcomes) for sheet, outcomes in classified]
    return {"sheets": sheets_out, "totals": _totals(classified)}


def commit_import(file_bytes: bytes, filename: str, actor_username: str) -> dict[str, Any]:
    """Re-parses and re-validates/re-classifies from scratch — never
    trusts anything the client previously saw in a preview response, per
    the explicit "never trust client-side validation" requirement. Only
    rows this fresh pass classifies as "new" are ever written.

    Operates on the COMPLETE classified row list (not the capped preview
    payload) — a sheet with more than MAX_PREVIEW_ROWS_PER_SHEET genuinely
    new rows must still import all of them, not just the first page."""
    from utils.data_entry import add_sales_entry
    from services.dispatch_ledger import create_dispatch_candidates
    from services import dispatch_billing_register

    with _IMPORT_LOCK:
        parsed_sheets = parse_workbook(file_bytes, filename)
        classified = classify_parsed_sheets(parsed_sheets)

        inserted = 0
        dispatch_candidate_rows: list[dict[str, Any]] = []
        pending_billing_rows: list[tuple[RowOutcome, dict[str, Any]]] = []

        for sheet, outcomes in classified:
            if sheet.kind == "billing_dispatch":
                for outcome in outcomes:
                    if outcome.status != "new":
                        continue
                    data = outcome.normalized
                    assert data is not None
                    entry = {
                        "composite_key": outcome.composite_key,
                        "invoice_no": data["voucher_no"],
                        "invoice_date": data["date"],
                        "client_name": data["client_name"],
                        "place_of_delivery": data["place_of_delivery"],
                        "product": data["product"],
                        "quantity_display": data["quantity_display"],
                        "quantity_numeric": data["quantity"],
                        "quantity_ambiguous": data["quantity_ambiguous"],
                        "courier": data["courier"],
                        "docket_no": data["docket_no"],
                        "docket_date": data["docket_date"],
                        "delivery_date": data["delivery_date"],
                        "remarks": data["remarks"],
                        "rate": None,
                        "rate_flagged_for_review": True,
                        "source_file": filename,
                        "source_sheet": sheet.sheet_name,
                        "imported_by": actor_username,
                    }
                    pending_billing_rows.append((outcome, entry))
                continue

            # Generic (original Tally-style sales register) format — unchanged.
            for outcome in outcomes:
                if outcome.status != "new":
                    continue
                data = outcome.normalized
                assert data is not None
                value = round(data["quantity"] * data["rate"], 2)
                save_data = {
                    "Date": data["date"],
                    "client name": data["client_name"],
                    "Type": "Product",
                    "Consignee": data["product"],
                    "Voucher No.": data["voucher_no"],
                    "Narration": data["narration"] or "Imported from Excel (Sales/Dispatch import)",
                    "Quantity": data["quantity"],
                    "Rate": data["rate"],
                    "Value": value,
                    "State": data["state"],
                    "GST Type": "", "GST %": 0, "CGST Amt": 0, "SGST Amt": 0, "IGST Amt": 0, "GST Amount": 0,
                    "Gross Total": value,
                    "Salesperson": data["salesperson"],
                }
                if not add_sales_entry(save_data):
                    # Honest failure reporting — this row flips to
                    # "rejected" in place, so the totals computed below
                    # (from this SAME outcome list, after the write loop)
                    # correctly reflect it. Never silently counted as
                    # imported.
                    outcome.status = "rejected"
                    outcome.reasons = ["Failed to save — the sales workbook could not be written"]
                    continue
                inserted += 1
                voucher_for_stock = data["voucher_no"] or f"IMPORT-{outcome.composite_key}"
                dispatch_candidate_rows.append({
                    "product": data["product"],
                    "quantity": data["quantity"],
                    "date": data["date"],
                    "voucher_no": voucher_for_stock,
                    "client_name": data["client_name"],
                })

        if pending_billing_rows:
            saved = dispatch_billing_register.append_entries([entry for _outcome, entry in pending_billing_rows])
            saved_keys = {e["composite_key"] for e in saved}
            for outcome, entry in pending_billing_rows:
                if entry["composite_key"] in saved_keys:
                    inserted += 1
                    if not entry["quantity_ambiguous"] and entry["quantity_numeric"] is not None:
                        dispatch_candidate_rows.append({
                            "product": entry["product"],
                            "quantity": entry["quantity_numeric"],
                            "date": entry["invoice_date"],
                            "voucher_no": entry["invoice_no"],
                            "client_name": entry["client_name"],
                        })
                else:
                    # Lost a race against a concurrent identical commit —
                    # honestly reflected as a duplicate, never silently
                    # over- or under-counted (mirrors the generic path's
                    # _IMPORT_LOCK-based race safety, test_10 above).
                    outcome.status = "duplicate"
                    outcome.reasons = ["Already recorded by a concurrent import of the same data"]

        # Rule 1 (approved): a sales import row alone is never a confirmed
        # physical dispatch. This only creates review-state candidates in
        # the separate dispatch ledger — no calculated-stock effect until
        # an authorized user explicitly confirms each one via
        # confirm_dispatch(). The manually maintained Excel Balance is
        # untouched either way.
        dispatch_candidates = create_dispatch_candidates(dispatch_candidate_rows, source_type="sales_import", actor=actor_username)

        from services.cache import invalidate
        invalidate("data-entry:entries:")
        invalidate("data-entry:meta")
        invalidate("sales:")
        invalidate("overview:")

        totals = _totals(classified)  # computed AFTER the write loop — reflects any late "rejected"/"duplicate" flips
        summary = {
            "total_rows": totals["total_rows"],
            "new_inserted": inserted,
            "duplicates_skipped": totals["duplicate"],
            "conflicts": totals["conflict"],
            "rejected": totals["rejected"],
            "skipped": totals["skipped"],
            "dispatch_candidates_created": len(dispatch_candidates),
        }

        sheets_payload = [_outcomes_to_payload(sheet, outcomes) for sheet, outcomes in classified]
        _log_import(actor_username, filename, summary)
        return {"summary": summary, "sheets": sheets_payload}


def _log_import(actor_username: str, filename: str, summary: dict[str, Any]) -> None:
    """Existing audit-log convention (agent_core/integrations/
    activity_logging.py — the same append+truncate JSON file approach
    login_history.json already uses). Logs counts and the acting user
    only — never raw workbook cell content."""
    try:
        from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
        from agent_core.integrations.activity_logging import build_activity_log, persist_activity_log

        result = AgentResult(
            status=AgentStatus.SUCCESS if summary["new_inserted"] > 0 or summary["total_rows"] == 0 else AgentStatus.PARTIAL,
            summary=(
                f"Sales/Dispatch Excel import by {actor_username}: {summary['new_inserted']} new of "
                f"{summary['total_rows']} rows ({summary['duplicates_skipped']} duplicates, "
                f"{summary['conflicts']} conflicts, {summary['rejected']} rejected)"
            ),
            data={"filename": filename, "actor": actor_username, **summary},
            risk_level=RiskLevel.LOW,
        )
        log = build_activity_log(
            agent_name="SalesDispatchExcelImport",
            trigger="manual_import",
            context_summary=f"file={filename}",
            result=result,
        )
        persist_activity_log(log)
    except Exception:
        # Audit logging must never fail the actual import.
        pass
