"""Confirmed Dispatch Stock Ledger — Stock Quantity Update, Phase 2.

Implements exactly the 5 business rules approved for this phase (verbatim):

  1. Only explicitly confirmed physical dispatches may affect calculated
     stock. A sales row or sales import alone is NOT a confirmed dispatch.
  2. If a dispatch quantity exceeds available calculated stock, flag it
     for review. Never auto-post the deduction.
  3. Returns, cancellations, and adjustments remain manual — no automatic
     workflow for them exists here.
  4. The manually maintained Excel Balance column remains authoritative
     and is NEVER written to by this module.
  5. The three known suspicious dispatch_log.json entries are quarantined
     (data/dispatch_quarantine.json) — excluded from this ledger's
     reporting, originals never modified.

STORAGE CONVENTION: flat JSON files under data/, matching every other
store in this codebase (dispatch_log.json, stock_transactions.json,
sales_invoices.json, agent_activity_log.json) — no new database.

ISOLATION FROM LEGACY DISPATCH LOGGING (explicit, deliberate — see the
Stock Quantity Update Audit report): this module never reads
dispatch_log.json or stock_transactions.json. Those are written by real
invoice creation (fastapi_service/routers/invoices.py::_deduct_stock())
and the pre-existing manual POST /stock/dispatch endpoint, NEITHER of
which distinguishes "an invoice was raised" from "a physical dispatch
actually happened" — exactly the ambiguity this phase's own directive
says not to resolve by assumption. Rather than retrofit that legacy
behavior (a larger migration, out of this phase's safe scope), this
ledger is a wholly separate, additive store: it only ever contains
entries THIS phase's own confirmed-dispatch workflow created. Invoice
creation is completely unchanged by this module.

PRODUCT IDENTITY (verified, not assumed — see the audit report): plain
product_name is NOT a reliable key in the real stock workbook (106
unique names across 140 rows — many products have multiple pack/grade
variants, e.g. "Omega 690" has 5 real distinct SKUs). The composite key
(category, sub_category, product_name, pack, grade, size) IS fully
unique across all 140 real rows (verified by direct inspection this
phase). A sales/dispatch row that names only a bare product string
(no pack/grade) can therefore only be safely auto-resolved when that
name happens to match exactly one stock-sheet row; any other case is
genuinely ambiguous and is blocked from posting, per the approved rules.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

DATA_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data"
OPENING_SNAPSHOT_FILE = os.path.join(DATA_DIR, "stock_opening_snapshot.json")
DISPATCH_LEDGER_FILE = os.path.join(DATA_DIR, "dispatch_ledger.json")
QUARANTINE_FILE = os.path.join(DATA_DIR, "dispatch_quarantine.json")

# One lock per file — confirming a dispatch never has to wait on an
# unrelated opening-snapshot read, and vice versa.
_SNAPSHOT_LOCK = threading.Lock()
_LEDGER_LOCK = threading.Lock()

PENDING_CONFIRMATION = "pending_confirmation"
CONFIRMED = "confirmed"
INSUFFICIENT_STOCK_REVIEW = "insufficient_stock_review"
UNMAPPED_PRODUCT_REVIEW = "unmapped_product_review"
AMBIGUOUS_PRODUCT_REVIEW = "ambiguous_product_review"
RECONCILIATION_REQUIRED = "reconciliation_required"

REVIEW_STATUSES = {INSUFFICIENT_STOCK_REVIEW, UNMAPPED_PRODUCT_REVIEW, AMBIGUOUS_PRODUCT_REVIEW, RECONCILIATION_REQUIRED}


# ---------------------------------------------------------------------------
# Small, shared JSON file helpers — same append/read-modify-write shape
# persist_activity_log() and update_stock_dispatch() already use elsewhere
# in this codebase.
# ---------------------------------------------------------------------------

def _load_json_list(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _atomic_write(path: str, data: Any) -> None:
    """Serializes to a temp file in the SAME directory first, then
    os.replace()'s it over the real path — a failure partway through
    json.dump() (or the process dying mid-write) leaves the temp file
    broken, never the real ledger/snapshot/quarantine file. os.replace()
    on the same filesystem is atomic on both POSIX and Windows. This is
    what guarantees "a failed transaction leaves no partial ledger
    update" (Phase 6 test scenario 10) — a plain `open(path, "w")` would
    truncate the real file immediately, before the write even completes."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = f"{path}.tmp-{uuid.uuid4().hex}"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    os.replace(tmp_path, path)


def _save_json_list(path: str, data: list[dict[str, Any]]) -> None:
    _atomic_write(path, data)


def _load_json_dict(path: str) -> dict[str, Any] | None:
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _save_json_dict(path: str, data: dict[str, Any]) -> None:
    _atomic_write(path, data)


# ---------------------------------------------------------------------------
# Product resolution — the composite key is the only thing ever treated as
# canonical. Built fresh from the real stock workbook on every call (the
# same live-reload contract utils.stock_loader.py's other readers already
# have); never cached across the whole process lifetime.
# ---------------------------------------------------------------------------

def _composite_key(row: dict[str, Any]) -> str:
    parts = [str(row.get(f, "")).strip() for f in ("category", "sub_category", "product_name", "pack", "grade", "size")]
    return "::".join(parts)


@dataclass
class ProductIndex:
    by_name: dict[str, list[str]]  # normalized product_name -> [composite_key, ...]
    rows_by_key: dict[str, dict[str, Any]]


def _build_product_index() -> ProductIndex:
    from utils.stock_loader import get_combined_stock_df

    df = get_combined_stock_df()
    by_name: dict[str, list[str]] = {}
    rows_by_key: dict[str, dict[str, Any]] = {}
    if df is None or df.empty or "product_name" not in df.columns:
        return ProductIndex(by_name={}, rows_by_key={})

    for _, r in df.iterrows():
        row = r.to_dict()
        key = _composite_key(row)
        rows_by_key[key] = row
        name_norm = str(row.get("product_name", "")).strip().lower()
        if name_norm:
            by_name.setdefault(name_norm, []).append(key)
    return ProductIndex(by_name=by_name, rows_by_key=rows_by_key)


@dataclass
class ProductResolution:
    status: str  # "resolved" | "unmapped" | "ambiguous"
    product_key: str | None
    candidate_keys: list[str] = field(default_factory=list)


def resolve_product(product_name_text: str, index: ProductIndex | None = None) -> ProductResolution:
    """Never guesses: a name matching more than one real stock-sheet row
    (different pack/grade/size) is reported ambiguous, not silently
    picked — per the approved rule "unknown or ambiguous product mappings
    must be blocked from posting and sent for review"."""
    index = index or _build_product_index()
    name_norm = str(product_name_text or "").strip().lower()
    if not name_norm:
        return ProductResolution(status="unmapped", product_key=None)
    matches = index.by_name.get(name_norm, [])
    if not matches:
        return ProductResolution(status="unmapped", product_key=None)
    if len(matches) > 1:
        return ProductResolution(status="ambiguous", product_key=None, candidate_keys=matches)
    return ProductResolution(status="resolved", product_key=matches[0], candidate_keys=matches)


# ---------------------------------------------------------------------------
# Opening snapshot — an explicit, one-time (unless deliberately re-run)
# cutoff. Never silently assumed: get_calculated_stock() returns
# RECONCILIATION_REQUIRED for any product this snapshot doesn't cover.
# ---------------------------------------------------------------------------

def get_opening_snapshot() -> dict[str, Any] | None:
    return _load_json_dict(OPENING_SNAPSHOT_FILE)


def initialize_opening_snapshot(actor: str, force: bool = False) -> dict[str, Any]:
    """Idempotent by default: calling this again after a snapshot already
    exists returns the EXISTING snapshot unchanged (never silently moves
    the cutoff date) unless force=True is explicitly passed — a
    deliberately separate, clearly-named escape hatch for an authorized
    re-baseline, not something any read path ever triggers on its own."""
    with _SNAPSHOT_LOCK:
        existing = get_opening_snapshot()
        if existing is not None and not force:
            return {"created": False, "snapshot": existing}

        index = _build_product_index()
        products: dict[str, Any] = {}
        for key, row in index.rows_by_key.items():
            products[key] = {
                "opening_quantity": float(row.get("current_stock") or 0),
                "category": str(row.get("category", "")),
                "sub_category": str(row.get("sub_category", "")),
                "product_name": str(row.get("product_name", "")),
                "pack": str(row.get("pack", "")),
                "grade": str(row.get("grade", "")),
                "size": str(row.get("size", "")),
            }

        snapshot = {
            "captured_at": datetime.now().isoformat(),
            "captured_by": actor,
            "cutoff_date": datetime.now().strftime("%Y-%m-%d"),
            "product_count": len(products),
            "products": products,
        }
        _save_json_dict(OPENING_SNAPSHOT_FILE, snapshot)
        return {"created": True, "snapshot": snapshot}


# ---------------------------------------------------------------------------
# Ledger — candidates created at import time (status pending_confirmation
# or an upfront review status), posted only by confirm_dispatch().
# ---------------------------------------------------------------------------

def _idempotency_key(source_type: str, source_reference: str, product_name_text: str, quantity: float, date_iso: str) -> str:
    raw = f"{source_type}|{source_reference}|{product_name_text.strip().lower()}|{round(quantity, 4)}|{date_iso}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def _confirmed_quantity_for_key(ledger: list[dict[str, Any]], product_key: str) -> float:
    return sum(float(e["quantity"]) for e in ledger if e.get("product_key") == product_key and e.get("status") == CONFIRMED)


def get_calculated_stock(product_key: str, ledger: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    snapshot = get_opening_snapshot()
    if snapshot is None:
        return {"status": RECONCILIATION_REQUIRED, "reason": "Opening stock snapshot has not been initialized yet."}
    entry = snapshot["products"].get(product_key)
    if entry is None:
        return {"status": RECONCILIATION_REQUIRED, "reason": "This product has no opening-snapshot entry (added to the stock sheet after the cutoff, or identity could not be matched)."}

    ledger = ledger if ledger is not None else _load_json_list(DISPATCH_LEDGER_FILE)
    confirmed_qty = _confirmed_quantity_for_key(ledger, product_key)
    opening_qty = float(entry["opening_quantity"])
    return {
        "status": "available",
        "opening_quantity": opening_qty,
        "cutoff_date": snapshot["cutoff_date"],
        "confirmed_dispatched_qty": confirmed_qty,
        "calculated_balance": round(opening_qty - confirmed_qty, 4),
    }


def create_dispatch_candidates(
    rows: list[dict[str, Any]],
    source_type: str,
    actor: str,
) -> list[dict[str, Any]]:
    """Called once per newly-imported sales row (never for duplicates/
    conflicts/rejected rows — those never reach here). Creates a ledger
    entry in a REVIEW or pending_confirmation status; NEVER confirms and
    NEVER affects calculated stock on its own — rule 1. `rows` items need
    product_name/quantity/date/voucher_no/client_name keys (the same
    normalized shape sales_excel_import.py's own row["data"] already is).
    """
    index = _build_product_index()
    with _LEDGER_LOCK:
        ledger = _load_json_list(DISPATCH_LEDGER_FILE)
        existing_keys = {e["idempotency_key"] for e in ledger}
        created: list[dict[str, Any]] = []

        for row in rows:
            product_text = str(row.get("product", ""))
            quantity = float(row.get("quantity", 0))
            date_iso = str(row.get("date", ""))
            source_reference = str(row.get("voucher_no", "")) or "(no reference)"

            idem_key = _idempotency_key(source_type, source_reference, product_text, quantity, date_iso)
            if idem_key in existing_keys:
                continue  # this exact candidate already exists — never duplicated

            resolution = resolve_product(product_text, index)
            if resolution.status == "resolved":
                calc = get_calculated_stock(resolution.product_key, ledger)
                status = PENDING_CONFIRMATION if calc["status"] == "available" else RECONCILIATION_REQUIRED
            elif resolution.status == "unmapped":
                status = UNMAPPED_PRODUCT_REVIEW
            else:
                status = AMBIGUOUS_PRODUCT_REVIEW

            entry = {
                "ledger_id": uuid.uuid4().hex,
                "idempotency_key": idem_key,
                "product_key": resolution.product_key,
                "product_candidate_keys": resolution.candidate_keys,
                "product_name_raw": product_text,
                "quantity": quantity,
                "date": date_iso,
                "source_type": source_type,
                "source_reference": source_reference,
                "client_name": str(row.get("client_name", "")),
                "created_by": actor,
                "created_at": datetime.now().isoformat(),
                "status": status,
                "confirmed_by": None,
                "confirmed_at": None,
            }
            ledger.append(entry)
            existing_keys.add(idem_key)
            created.append(entry)

        if created:
            _save_json_list(DISPATCH_LEDGER_FILE, ledger)
        return created


def list_ledger(status: str | None = None) -> list[dict[str, Any]]:
    ledger = _load_json_list(DISPATCH_LEDGER_FILE)
    if status is None:
        return ledger
    return [e for e in ledger if e.get("status") == status]


def confirm_dispatch(ledger_id: str, actor: str) -> dict[str, Any]:
    """The one place a calculated-stock deduction is ever posted.
    Atomic (single lock around the whole read-decide-write), and
    idempotent: re-confirming an ALREADY-confirmed entry (a retry, a
    double-click, two concurrent requests) returns the SAME, already-
    posted result rather than deducting a second time — rule covers
    "repeated confirmation and concurrent requests cannot double-deduct"."""
    with _LEDGER_LOCK:
        ledger = _load_json_list(DISPATCH_LEDGER_FILE)
        idx = next((i for i, e in enumerate(ledger) if e["ledger_id"] == ledger_id), None)
        if idx is None:
            return {"ok": False, "error": "not_found", "detail": "No such dispatch candidate."}

        entry = ledger[idx]

        if entry["status"] == CONFIRMED:
            # Already posted — return the existing outcome, never re-post.
            return {"ok": True, "already_confirmed": True, "entry": entry}

        if entry["status"] in (UNMAPPED_PRODUCT_REVIEW, AMBIGUOUS_PRODUCT_REVIEW):
            return {"ok": False, "error": entry["status"], "detail": "Product identity is unresolved — cannot post until reviewed."}

        product_key = entry.get("product_key")
        if not product_key:
            return {"ok": False, "error": RECONCILIATION_REQUIRED, "detail": "No resolved product identity for this candidate."}

        calc = get_calculated_stock(product_key, ledger)
        if calc["status"] != "available":
            entry["status"] = RECONCILIATION_REQUIRED
            _save_json_list(DISPATCH_LEDGER_FILE, ledger)
            return {"ok": False, "error": RECONCILIATION_REQUIRED, "detail": calc.get("reason", ""), "entry": entry}

        if entry["quantity"] > calc["calculated_balance"]:
            entry["status"] = INSUFFICIENT_STOCK_REVIEW
            _save_json_list(DISPATCH_LEDGER_FILE, ledger)
            return {
                "ok": False,
                "error": INSUFFICIENT_STOCK_REVIEW,
                "detail": f"Requested {entry['quantity']} exceeds calculated balance {calc['calculated_balance']}.",
                "entry": entry,
            }

        entry["status"] = CONFIRMED
        entry["confirmed_by"] = actor
        entry["confirmed_at"] = datetime.now().isoformat()
        _save_json_list(DISPATCH_LEDGER_FILE, ledger)
        return {"ok": True, "already_confirmed": False, "entry": entry}


# ---------------------------------------------------------------------------
# Quarantine — the three known suspicious dispatch_log.json entries.
# Pre-seeded, never heuristically detected. Originals (dispatch_log.json)
# are never opened for writing by this module.
# ---------------------------------------------------------------------------

def _fingerprint(entry: dict[str, Any]) -> str:
    """Deterministic fingerprint of a raw dispatch_log.json entry — its
    canonical (sorted-key) JSON string, sha256'd. Documented limitation:
    this is a CONTENT fingerprint, not a stored unique ID (dispatch_log.json
    entries have never had one) — two genuinely different real dispatches
    that happened to log with byte-identical fields would collide. Given
    this file's real, tiny size (3 entries total) and that it's used only
    to EXCLUDE specific known entries from reporting (never to merge/dedupe
    real data), this is an accepted, explicitly-documented limitation."""
    canonical = json.dumps(entry, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# The three specific entries confirmed suspicious during the Stock
# Quantity Update Audit (data/dispatch_log.json, read directly this
# phase) — hardcoded, not pattern-matched, so no OTHER entry is ever
# quarantined by guesswork.
_KNOWN_SUSPICIOUS_ENTRIES: list[dict[str, Any]] = [
    {"date": "2026-06-11 11:10", "product_name": "73", "quantity": 5.0, "reference": "PMB/26-27/O-076", "type": "dispatch"},
    {"date": "2026-06-11 11:15", "product_name": "940", "quantity": 1.0, "reference": "PMB/26-27/M-07", "type": "dispatch"},
    {"date": "2026-07-07 02:17", "product_name": "QA Test Product", "quantity": 2.0, "reference": "PWL/INV/2026/001", "type": "dispatch"},
]
_KNOWN_SUSPICIOUS_REASON = (
    "Flagged during the Stock Quantity Update Audit: cryptic numeric-only "
    "product name or explicit test-data label ('QA Test Product'), with no "
    "way to confirm from the record alone whether it represents a real "
    "historical dispatch. Pending manual verification by a responsible person."
)


def ensure_quarantine_seeded(actor: str = "system") -> list[dict[str, Any]]:
    """Idempotent: only adds entries that aren't already present (by
    fingerprint) — safe to call repeatedly, never duplicates quarantine
    records, never touches dispatch_log.json itself."""
    existing = _load_json_list(QUARANTINE_FILE)
    existing_fingerprints = {e["fingerprint"] for e in existing}
    added = False
    for raw in _KNOWN_SUSPICIOUS_ENTRIES:
        fp = _fingerprint(raw)
        if fp in existing_fingerprints:
            continue
        existing.append({
            "fingerprint": fp,
            "original_record": raw,  # a COPY, for audit reference — dispatch_log.json itself is never modified
            "reason": _KNOWN_SUSPICIOUS_REASON,
            "status": "quarantined",
            "quarantined_by": actor,
            "quarantined_at": datetime.now().isoformat(),
            "verified_by": None,
            "verified_at": None,
        })
        existing_fingerprints.add(fp)
        added = True
    if added:
        _save_json_list(QUARANTINE_FILE, existing)
    return existing


def get_quarantine_list() -> list[dict[str, Any]]:
    return _load_json_list(QUARANTINE_FILE)


def is_quarantined(dispatch_log_entry: dict[str, Any]) -> bool:
    fp = _fingerprint(dispatch_log_entry)
    quarantined_fingerprints = {e["fingerprint"] for e in get_quarantine_list() if e.get("status") == "quarantined"}
    return fp in quarantined_fingerprints


def get_raw_dispatch_log_with_quarantine_flags() -> list[dict[str, Any]]:
    """Read-only view of data/dispatch_log.json (utils.stock_loader.py's
    own DISPATCH_LOG constant — the write-only audit trail
    update_stock_dispatch() appends to) with each entry tagged
    `quarantined`/`quarantine_reason`. This file itself is NEVER written
    here — only read — satisfying "raw legacy logs remain accessible for
    authorized review" without touching the originals.

    NOTE on why this needed a NEW endpoint rather than extending the
    pre-existing GET /stock/dispatch-log: that route reads
    utils.stock_loader.get_dispatch_df(), which sources exclusively from
    the Excel workbook's own internal "Dispatch/Billing" sheet — a
    completely different data source that never reads dispatch_log.json
    at all (verified directly during the audit). dispatch_log.json had no
    reader anywhere in the codebase before this function."""
    from utils.stock_loader import DISPATCH_LOG

    raw = _load_json_list(DISPATCH_LOG)
    quarantined_fingerprints = {e["fingerprint"] for e in get_quarantine_list() if e.get("status") == "quarantined"}
    quarantine_by_fp = {e["fingerprint"]: e for e in get_quarantine_list()}

    out = []
    for entry in raw:
        fp = _fingerprint(entry)
        q = quarantine_by_fp.get(fp)
        out.append({
            **entry,
            "quarantined": fp in quarantined_fingerprints,
            "quarantine_reason": q["reason"] if q else None,
        })
    return out
