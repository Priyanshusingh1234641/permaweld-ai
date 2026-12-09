"""Deterministic customer timeline — Phase 28.

Assembles REAL events from existing, already-trusted data loaders — never a
second copy of business data, never a new persisted store. Every event is
computed fresh, read-only, on each call. A row is only included when its
own customer-name field EXACT-matches (agent_core.customer_history.keys)
the requested customer_key — the same safety rule client.py already uses.
No fuzzy matching, no invented dates (a business date already present in
the source row, never the time this function happened to run), and no
event type is fabricated for a source that lacks a genuine date field.

Sources wired: Sales register, Billing/Invoices, Outstanding (observed
balance, not a discrete transaction), Quotations, Tenders, Visits, and
Phase 27's TallyHistoricalStore (sales/purchase/outstanding entities —
currently empty in this environment since Tally is unavailable; see
PHASE27/PHASE31 reports). Stock is intentionally excluded from this
store too — it has no customer field at all.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from agent_core.customer_history.keys import compute_customer_key

_DATE_CANDIDATES = ("date", "tender_date", "submission_date", "opening_date", "closing_date", "due_date")


def _find_date_column(df: pd.DataFrame) -> str | None:
    lower_cols = {str(c).strip().lower(): c for c in df.columns}
    for candidate in _DATE_CANDIDATES:
        if candidate in lower_cols:
            return lower_cols[candidate]
    return None


def _iso_date(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    ts = pd.to_datetime(value, errors="coerce")
    if pd.isna(ts):
        return None
    return ts.date().isoformat()


def _num(value: Any) -> float | None:
    """A JSON-safe number, or None.

    Replaces the `float(x or 0) or None` idiom this module used in eight
    places. That idiom silently let NaN through, because **NaN is truthy
    in Python**: `float("nan") or 0` is NaN, not 0, and `NaN or None` is
    NaN, not None. The `or None` only ever caught a real zero.

    A pandas column with a blank cell yields NaN, so any such row put a
    raw NaN straight into the API response, and json.dumps() rejects it:

        ValueError: Out of range float values are not JSON compliant: nan

    Confirmed live 2026-12-09: GET /customer-identity/360/
    cust_0c6c93bbbb1a492b returned HTTP 500 for exactly this reason
    (4 NaN values -- one products_purchased.total_quantity, one
    recent_activity.quantity, two historical_activity_timeline.quantity),
    which also broke the /learning-intelligence page. A different
    customer with no blank quantities returned 200, which is why this
    went unnoticed.

    Infinity is rejected for the same reason -- json.dumps() emits the
    non-standard `Infinity` literal, which strict JSON parsers reject.
    Zero still becomes None, preserving the previous behaviour of these
    call sites exactly (these fields mean "not recorded", and the
    downstream aggregates already treat None that way)."""
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):  # NaN or +/-Inf
        return None
    return out or None


def _matches(df: pd.DataFrame, name_col: str, customer_key: str) -> pd.Series:
    return df[name_col].astype(str).apply(lambda v: compute_customer_key(v) == customer_key)


def _sales_events(customer_key: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    try:
        from utils.sales_loader import get_available_years, load_register_by_year

        for year in get_available_years():
            df = load_register_by_year(year)
            if df is None or df.empty or "client_name" not in df.columns:
                continue
            match = df[_matches(df, "client_name", customer_key)]
            for _, row in match.iterrows():
                events.append({
                    "event_type": "SALE",
                    "event_date": _iso_date(row.get("date")),
                    "source": "sales_data.xlsx",
                    "customer_key": customer_key,
                    "raw_name": str(row.get("client_name") or "") or None,
                    "amount": _num(row.get("gross_total")),
                    "source_reference": str(row.get("voucher_no") or "") or None,
                    # Phase 29 Part 3 (PRODUCT RELATIONSHIP) — the sales
                    # register already has these columns; previously
                    # dropped here even though the raw row carries them.
                    "product": str(row.get("product") or "") or None,
                    "quantity": _num(row.get("quantity")),
                })
    except Exception:
        pass
    return events


def _invoice_events(customer_key: str) -> list[dict[str, Any]]:
    """Uses agents.accounts_agent._load_billing() directly — the same
    underlying function fastapi_service/services/data_helpers.py's
    load_billing_df() wraps — rather than importing through
    fastapi_service.services, which depends on fastapi_service's own
    process-relative `from core import config` sys.path setup and is not
    reliably importable from a plain repo-root-relative module like this
    one.

    No separate COLLECTION/payment event type is emitted: this source has
    no real payment date anywhere, and its `payment_received` column is
    NOT an observed value — accounts_agent.py derives it as a formula
    (invoice_amount if payment_status=="paid", invoice_amount*0.5 if
    "partial", else 0), not a real collected amount on a real date.
    Fabricating a dated collection event from that formula would violate
    this phase's explicit "never invent missing dates/fields" rule. The
    one real, observed field — `payment_status` (paid/partial/pending) —
    is instead surfaced honestly on the INVOICE event itself."""
    events: list[dict[str, Any]] = []
    try:
        from agents.accounts_agent import _load_billing

        df = _load_billing()
        if df is None or df.empty or "client_name" not in df.columns:
            return events
        match = df[_matches(df, "client_name", customer_key)]
        for _, row in match.iterrows():
            events.append({
                "event_type": "INVOICE",
                "event_date": _iso_date(row.get("invoice_date")),
                "source": "billing_data.xlsx",
                "customer_key": customer_key,
                "raw_name": str(row.get("client_name") or "") or None,
                "amount": _num(row.get("invoice_amount")),
                "source_reference": None,
                "payment_status": row.get("payment_status") or None,
                "product": str(row.get("product") or "") or None,
            })
    except Exception:
        pass
    return events


def _outstanding_events(customer_key: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    try:
        from utils.outstanding_loader import load_outstanding

        data = load_outstanding()
        df = data.get("sheet1", pd.DataFrame()) if isinstance(data, dict) else pd.DataFrame()
        if df is None or df.empty or "client_name" not in df.columns:
            return events
        match = df[_matches(df, "client_name", customer_key)]
        for _, row in match.iterrows():
            events.append({
                # An observed balance, not a discrete transaction — named
                # accordingly per this phase's own vocabulary, and never
                # treated as a "sale" or "payment" event.
                "event_type": "OUTSTANDING_OBSERVATION",
                "event_date": _iso_date(row.get("due_date")),
                "source": "outstanding_data.xlsx",
                "customer_key": customer_key,
                "raw_name": str(row.get("client_name") or "") or None,
                "amount": _num(row.get("total_outstanding")),
                "source_reference": None,
            })
    except Exception:
        pass
    return events


def _quotation_events(customer_key: str) -> list[dict[str, Any]]:
    import json
    from pathlib import Path

    events: list[dict[str, Any]] = []
    # Phase 46 — found via a real-data accuracy re-check (Section 6/7):
    # this was `Path("data") / "quotations" / "quote_log.json"`, a bare
    # relative path resolved against the importing process's cwd — the
    # exact same defect class Phase 45 found and fixed in
    # agent_core/customer_identity/store.py. The real FastAPI service runs
    # with cwd=fastapi_service/, where fastapi_service/data/quotations/
    # does not exist at all, so `quote_log.exists()` was always False
    # there and every customer's quotation history silently came back
    # empty — this is what Phase 45 observed for Demo Customer 41 (a real
    # quotation exists) and mischaracterized as a "latest observation"
    # backend-design limitation; it was actually this bug. Anchored to
    # this file's own location (repo_root/agent_core/customer_history/
    # timeline.py -> parents[2] == repo root), matching Phase 45's fix.
    quote_log = Path(__file__).resolve().parents[2] / "data" / "quotations" / "quote_log.json"
    try:
        if not quote_log.exists():
            return events
        with open(quote_log, encoding="utf-8") as f:
            rows = json.load(f)
        for row in rows:
            if compute_customer_key(row.get("client")) != customer_key:
                continue
            events.append({
                "event_type": "QUOTATION",
                "event_date": _iso_date(row.get("date")),
                "source": "quote_log.json",
                "customer_key": customer_key,
                "raw_name": row.get("client") or None,
                "amount": _num(row.get("grand_total")),
                "source_reference": row.get("quote_no"),
            })
    except Exception:
        pass
    return events


def _tender_events(customer_key: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    try:
        from utils.tender_loader import get_combined_tender_df

        df = get_combined_tender_df()
        if df is None or df.empty or "client_name" not in df.columns:
            return events
        match = df[_matches(df, "client_name", customer_key)]
        date_col = _find_date_column(df)
        for _, row in match.iterrows():
            events.append({
                "event_type": "TENDER",
                "event_date": _iso_date(row.get(date_col)) if date_col else None,
                "source": "tender",
                "customer_key": customer_key,
                "raw_name": str(row.get("client_name") or "") or None,
                "amount": _num(row.get("tender_value")),
                "source_reference": None,
            })
    except Exception:
        pass
    return events


def _visit_events(customer_key: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    try:
        from visit_tracker import load_visits

        df = load_visits()
        if df is None or df.empty or "Client Name" not in df.columns:
            return events
        match = df[_matches(df, "Client Name", customer_key)]
        for _, row in match.iterrows():
            events.append({
                "event_type": "VISIT",
                "event_date": _iso_date(row.get("Visit Date")),
                "source": "client_visits.xlsx",
                "customer_key": customer_key,
                "raw_name": str(row.get("Client Name") or "") or None,
                "amount": None,
                "source_reference": row.get("Outcome") or None,
            })
    except Exception:
        pass
    return events


def _tally_history_events(customer_key: str) -> list[dict[str, Any]]:
    """Phase 27's isolated store. `party` (not `client_name`) is the source
    field. Currently produces zero events in this environment because the
    store has zero real records (Tally unavailable) — this function is
    still exercised and verified by fixture-based tests.

    Phase 31 fix: `outstanding` records were being ingested into the store
    (agent_core/tally_history/normalize.py::normalize_outstanding_rows,
    called by ingestion.py) but this function only ever read back `sales`
    and `purchase` — a real broken Tally -> customer-history handoff, since
    Tally-sourced outstanding bills could never surface as an
    OUTSTANDING_OBSERVATION event or reach Customer 360. Fixed by reading
    the same `outstanding` entity_type this store already has, using the
    field names agent_core.tally_history.normalize actually writes
    (party/ref_no/pending/due_date) — no new category invented, matching
    the existing Excel-sourced OUTSTANDING_OBSERVATION shape exactly.

    Tally AI Agent phase — same treatment extended to the newly-ingested
    receipt/payment/sales_return/purchase_return entity types (all
    voucher-shaped, same normalize_voucher_rows() fields as sales/purchase).
    journal/contra are deliberately NOT surfaced here — they are not
    reliably party-specific business events in the same sense a real
    customer's sale/receipt/return is, and Part 6 of that phase's own scope
    lists only sales/purchase/payments/receipts/outstanding/products for
    customer history."""
    events: list[dict[str, Any]] = []
    try:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()
        voucher_entity_to_event_type = {
            "sales": "SALE",
            "purchase": "PURCHASE",
            "receipt": "RECEIPT",
            "payment": "PAYMENT",
            "sales_return": "SALES_RETURN",
            "purchase_return": "PURCHASE_RETURN",
        }
        for entity_type, event_type in voucher_entity_to_event_type.items():
            for record in store.list_all(entity_type):
                data = record.get("data", {})
                if compute_customer_key(data.get("party")) != customer_key:
                    continue
                events.append({
                    "event_type": event_type,
                    "event_date": data.get("date"),
                    "source": "tally_history",
                    "customer_key": customer_key,
                    "raw_name": data.get("party") or None,
                    "amount": _num(data.get("amount")),
                    "source_reference": data.get("voucher_no") or None,
                })
        for record in store.list_all("outstanding"):
            data = record.get("data", {})
            if compute_customer_key(data.get("party")) != customer_key:
                continue
            events.append({
                "event_type": "OUTSTANDING_OBSERVATION",
                "event_date": data.get("due_date"),
                "source": "tally_history",
                "customer_key": customer_key,
                "raw_name": data.get("party") or None,
                "amount": _num(data.get("pending")),
                "source_reference": data.get("ref_no") or None,
            })
    except Exception:
        pass
    return events


def build_customer_timeline(customer_key: str) -> list[dict[str, Any]]:
    """Deterministic, chronologically ordered (oldest first) list of real
    events for one canonical customer_key. Events with no known date sort
    last, grouped by source then source_reference for full determinism —
    never by insertion order or dict/set iteration order."""
    if not customer_key:
        return []

    events: list[dict[str, Any]] = []
    events.extend(_sales_events(customer_key))
    events.extend(_invoice_events(customer_key))
    events.extend(_outstanding_events(customer_key))
    events.extend(_quotation_events(customer_key))
    events.extend(_tender_events(customer_key))
    events.extend(_visit_events(customer_key))
    events.extend(_tally_history_events(customer_key))

    def sort_key(e: dict[str, Any]) -> tuple[int, str, str, str]:
        has_date = 0 if e.get("event_date") else 1
        return (has_date, e.get("event_date") or "", e.get("source") or "", str(e.get("source_reference") or ""))

    events.sort(key=sort_key)
    return events
