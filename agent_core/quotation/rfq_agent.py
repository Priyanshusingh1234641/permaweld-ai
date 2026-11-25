"""Smart RFQ Quote Agent — MASTER TASK v4, Phase 1.

Extends the EXISTING quotation module — never a second quotation/PDF
system. The real PDF generator (services/quotation_pdf.py's
generate_quotation_pdf()) and its QuotationRequest/QuoteItem/ClientInfo
shape (fastapi_service/routers/quotation.py) are untouched; this
module's whole job is producing a DRAFT in a resolvable-to-that-same-
shape form from free-text RFQ input, so the existing, unchanged
/generate endpoint can turn an approved draft into the final PDF.

Pipeline, each stage its own pure/testable function:
  1. extract_rfq_text() — Claude extracts STRUCTURE only (customer
     name, delivery place, item descriptions + requested qty) — NEVER
     a price, NEVER a resolved Tally item name. Same extraction
     pattern as document_reader.py's own extract_from_pdf/
     extract_from_image (a direct anthropic.Anthropic call with a
     strict JSON-schema prompt), applied to plain text instead of a
     file.
  2. match_item_to_tally() — resolves each extracted item description
     to a real Tally stock_item_master name (normalize/squash/
     substring tiers) — never a fabricated match past a real
     normalized/substring hit, same discipline as agent_core.
     stock_manager_reports.item_mapping's own matcher for a
     differently-shaped input (free RFQ prose here, not a
     semi-structured Excel label there — tuned separately on purpose,
     matching this codebase's existing precedent of several small,
     independently-tuned matchers, e.g. agent_core.data_accuracy.
     service._normalize_stock_name()).
  3. resolve_item_price() — ONLY from real sources: this customer's
     most recent real sale of this item (Tally sales_detail, customer
     resolved via the EXISTING canonical-id matcher), else the most
     recent real sale to ANY customer, else reference/
     rfq_price_list.json if the owner has created one (none exists
     today — confirmed by grep; every line currently falls through to
     "price needed", which is itself correct and honest, never a bug).
     Reports source + date per line; rate is None, never 0 or a guess,
     when nothing real backs it.
  4. resolve_item_gst_rate() — derived from the most recent REAL sales
     voucher containing this item, via the EXISTING
     agent_core.tally_history.gst_extraction — never a hardcoded "18%"
     assumption. Voucher-level (total GST / taxable value), exact only
     when every item on that voucher shares one HSN rate — reported as
     "voucher_level_derived", never presented as a guaranteed
     per-item-exact figure.
  5. check_stock_availability() — from the latest stock manager Excel
     report (agent_core.stock_manager_reports.store), the SAME
     authoritative current-quantity source every other stock surface
     in this app now uses (MASTER TASK v3, Stock Manager Excel
     ingestion STEP 2) — never Tally's own stock_item_current.
  6. build_rfq_draft() — orchestrates 1-5 into one draft dict with a
     needs_review flag per line (unmatched item, or no real price
     found) — never silently hides a gap behind a fabricated figure.

Draft persistence (status draft/approved/rejected) and the actual
MD-approval step live in rfq_draft_store.py, kept deliberately
separate from this file's pure computation. Full migration into the
unified Approval Engine (agent_core.approval.approval_engine) is MASTER
TASK v4 Phase 7's own explicit scope ("ONE unified /approvals page
lists all pending actions — quotes, payment reminders, ...") — this
phase's own simpler draft-status mechanism is a deliberate, smaller
step consistent with that later phase doing the real unification, not
a shortcut around it.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

RFQ_EXTRACTION_MODEL = "claude-sonnet-5"

# QUOTATION_ROLES — mirrors server/src/routes/quotation.routes.ts's own
# requireRole("md","desk1","desk2") exactly (the same role set
# alert_categories.py's own "quotation" category already uses).
QUOTATION_ROLES = ("md", "desk1", "desk2")

PRICE_LIST_PATH = Path(__file__).resolve().parents[2] / "reference" / "rfq_price_list.json"


def extract_rfq_text(text: str, identity_store: Any = None, known_person_names: set[str] | None = None) -> dict[str, Any]:
    """Returns {"status": "OK", "customer_name": str|None,
    "delivery_place": str|None, "items": [{"description", "qty",
    "unit"}]} or {"status": "ERROR", "reason": str}. Never invents a
    price or a Tally item name here — those are resolved separately,
    deterministically, by the other functions in this module.

    Owner request, 2026-11-25 — PII masking. The raw RFQ text (a real
    customer's own document — routinely carries their company name,
    contact name, email, phone, GSTIN) is masked via agent_core.llm.
    masking BEFORE it is ever embedded in the outgoing Claude prompt,
    and the extracted customer_name/delivery_place/item descriptions are
    unmasked afterward using the same local token map — the map itself
    is never sent anywhere. Person names (contacts named in the RFQ
    text, or via a title like "Attn: Rajesh Kumar") are masked too, same
    as the chat assistant. `identity_store`/`known_person_names` are
    both injectable (tests pass an isolated temp store / a fixture name
    set — never the real customer_identity_store.json / users.json in a
    test); both default to the real source.

    Fail-safe: if masking.assert_fully_masked()/assert_no_known_
    sensitive_name() finds an unmasked sensitive-shaped pattern or a
    known real name in the about-to-be-sent text, this returns an ERROR
    and the Claude call is never made — never silently sends raw data.
    Same for an unexpected exception anywhere in the masking step
    itself."""
    if not text or not text.strip():
        return {"status": "ERROR", "reason": "RFQ text is empty"}

    try:
        import anthropic
    except ImportError:
        return {"status": "ERROR", "reason": "anthropic package not installed"}

    from agent_core.llm.masking import (
        assert_fully_masked,
        assert_no_known_sensitive_name,
        collect_known_sensitive_names,
        is_masking_enabled,
        mask_text,
        unmask_text,
        MaskingGuardError,
    )

    token_map: dict[str, str] = {}
    outgoing_text = text
    if is_masking_enabled():
        try:
            masking_result = mask_text(text, store=identity_store, known_person_names=known_person_names)
            assert_fully_masked(masking_result.masked_text, masking_result.token_map)
            known_names = collect_known_sensitive_names(identity_store, known_person_names)
            assert_no_known_sensitive_name(masking_result.masked_text, known_names)
        except MaskingGuardError as exc:
            return {"status": "ERROR", "reason": f"blocked before sending — masking could not guarantee no sensitive data: {exc}"}
        except Exception as exc:  # noqa: BLE001 — a masking bug must block the send, never fall through to raw text
            return {"status": "ERROR", "reason": f"blocked before sending — masking failed: {type(exc).__name__}: {exc}"}
        outgoing_text = masking_result.masked_text
        token_map = masking_result.token_map

    prompt = (
        "Extract the following from this RFQ (Request For Quotation) text. "
        "Return ONLY valid JSON, no markdown fences, no commentary.\n"
        '{"customer_name": "<name or null>", "delivery_place": "<place or null>", '
        '"items": [{"description": "<item exactly as described>", "qty": <number>, "unit": "<unit or null>"}]}\n'
        "Rules: never invent a quantity that is not stated — if genuinely absent for one item, use 1 and "
        "keep going for the rest. Never invent a price, a brand, or a Tally item code — extract only what "
        "the text actually says. The text may contain placeholder tokens like CUST_4F2A1B or EMAIL_001 — "
        "treat each token as an opaque name/value exactly as given, copy it through unchanged into your "
        "answer, never guess what it stands for.\n\n"
        f"RFQ TEXT:\n{outgoing_text}"
    )
    try:
        import os

        client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        response = client.messages.create(
            model=RFQ_EXTRACTION_MODEL,
            max_tokens=2000,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text if response.content else ""
    except Exception as exc:  # noqa: BLE001 — an API failure must be reported, never crash the caller
        return {"status": "ERROR", "reason": f"{type(exc).__name__}: {exc}"}

    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return {"status": "ERROR", "reason": "model did not return parseable JSON"}
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        return {"status": "ERROR", "reason": f"could not parse extracted JSON: {exc}"}

    items: list[dict[str, Any]] = []
    for item in parsed.get("items") or []:
        description = str(item.get("description") or "").strip()
        if not description:
            continue
        try:
            qty = float(item.get("qty") or 1)
        except (TypeError, ValueError):
            qty = 1.0
        items.append({"description": unmask_text(description, token_map), "qty": qty, "unit": (item.get("unit") or None)})

    return {
        "status": "OK",
        "customer_name": unmask_text((str(parsed.get("customer_name") or "").strip() or None), token_map),
        "delivery_place": unmask_text((str(parsed.get("delivery_place") or "").strip() or None), token_map),
        "items": items,
    }


def _normalize(name: str) -> str:
    name = name.upper()
    name = re.sub(r"[^A-Z0-9]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def _squash(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", name.upper())


def match_item_to_tally(description: str, tally_item_names: list[str]) -> tuple[str | None, str]:
    """Returns (matched_name_or_None, confidence) — "high" (an exact
    normalized/squashed match), "low" (a real substring match, longest
    candidate wins), or "none". Never guesses past a real match."""
    norm_desc = _normalize(description)
    if not norm_desc:
        return None, "none"
    squash_desc = _squash(description)

    norm_index = {_normalize(n): n for n in tally_item_names}
    if norm_desc in norm_index:
        return norm_index[norm_desc], "high"

    squash_index = {_squash(n): n for n in tally_item_names}
    if squash_desc and squash_desc in squash_index:
        return squash_index[squash_desc], "high"

    best: str | None = None
    for norm_name, orig in norm_index.items():
        if norm_name and (norm_desc in norm_name or norm_name in norm_desc):
            if best is None or len(orig) > len(best):
                best = orig
    if best:
        return best, "low"
    return None, "none"


def _most_recent_rate(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    dated = [r for r in rows if r.get("date")]
    if not dated:
        return None
    latest = max(dated, key=lambda r: r["date"])
    try:
        qty = abs(float(latest.get("actual_qty")))
        amount = abs(float(latest.get("amount")))
    except (TypeError, ValueError):
        return None
    if qty <= 0:
        return None
    return {"value": round(amount / qty, 2), "date": latest["date"]}


def _lookup_price_list_file(tally_item_name: str, path: Path | str | None = None) -> float | None:
    """Reads reference/rfq_price_list.json ({"<tally_item_name>": rate})
    IF the owner has created one — none exists today (confirmed by
    grep), so this is currently always a safe no-op, never a bug."""
    target = Path(path) if path is not None else PRICE_LIST_PATH
    if not target.exists():
        return None
    try:
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    value = data.get(tally_item_name)
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def resolve_item_price(tally_item_name: str, customer_canonical_id: str | None, sales_lines: list[dict[str, Any]]) -> dict[str, Any]:
    """`sales_lines` is agent_core.analytics_store.loaders.
    load_sales_detail_lines()'s own rows — already real, already
    flattened, never re-queried here. Returns {"rate": float|None,
    "source": str|None, "date": str|None} — rate is None (never 0 or a
    guess) when no real source exists at all."""
    item_rows = [r for r in sales_lines if r.get("stock_item_name") == tally_item_name]

    if customer_canonical_id:
        customer_rows = [r for r in item_rows if r.get("canonical_customer_id") == customer_canonical_id]
        rate = _most_recent_rate(customer_rows)
        if rate is not None:
            return {"rate": rate["value"], "source": "last_price_to_this_customer", "date": rate["date"]}

    rate = _most_recent_rate(item_rows)
    if rate is not None:
        return {"rate": rate["value"], "source": "last_price_to_any_customer", "date": rate["date"]}

    price_list_rate = _lookup_price_list_file(tally_item_name)
    if price_list_rate is not None:
        return {"rate": price_list_rate, "source": "price_list_file", "date": None}

    return {"rate": None, "source": None, "date": None}


def resolve_item_gst_rate(tally_item_name: str, sales_detail_records: list[dict[str, Any]]) -> dict[str, Any]:
    """`sales_detail_records` is TallyHistoricalStore.list_all(
    "sales_detail")'s own raw records (never the flattened lines —
    this needs each voucher's full ledger_entries, via the EXISTING
    agent_core.tally_history.gst_extraction). Finds the MOST RECENT
    real voucher whose inventory_entries include this item, and
    reports that voucher's own OVERALL GST rate (total_gst /
    taxable_value) — exact only when every item on that voucher shares
    one HSN rate; reported as "voucher_level_derived", never a
    guaranteed per-item-exact figure. DATA_NOT_AVAILABLE (never a
    guessed percentage) when no real voucher/GST data exists."""
    from agent_core.tally_history.gst_extraction import extract_gst_from_voucher_detail, load_gst_ledger_names_from_store

    candidates = []
    for rec in sales_detail_records:
        data = rec.get("data") or {}
        if not data.get("date"):
            continue
        if any(line.get("stock_item_name") == tally_item_name for line in data.get("inventory_entries") or []):
            candidates.append(data)
    if not candidates:
        return {"status": "DATA_NOT_AVAILABLE", "reason": "no real sales voucher found for this item"}

    latest = max(candidates, key=lambda d: d["date"])
    gst_ledger_names = load_gst_ledger_names_from_store()
    gst = extract_gst_from_voucher_detail(latest, gst_ledger_names)
    if not gst["has_gst"] or not gst.get("taxable_value"):
        return {
            "status": "DATA_NOT_AVAILABLE",
            "reason": "the most recent real voucher for this item has no extractable GST",
            "source_voucher_no": gst["voucher_no"],
            "source_date": gst["date"],
        }

    rate_percent = round((gst["total_gst"] / gst["taxable_value"]) * 100, 2)
    return {
        "status": "OK",
        "gst_rate_percent": rate_percent,
        "source": "voucher_level_derived",
        "source_voucher_no": gst["voucher_no"],
        "source_date": gst["date"],
    }


def check_stock_availability(tally_item_name: str) -> dict[str, Any]:
    """Latest stock manager Excel report — the SAME authoritative
    current-quantity source every other stock surface in this app now
    uses (MASTER TASK v3, Stock Manager Excel ingestion STEP 2), never
    Tally's own stock_item_current."""
    from agent_core.stock_manager_reports.store import get_stock_report_store

    report = get_stock_report_store().get_latest_report()
    if report is None:
        return {"status": "DATA_NOT_AVAILABLE", "reason": "no stock manager report has ever been received"}
    for item in report.get("items", []):
        if item.get("tally_item_name") == tally_item_name:
            return {"status": "OK", "current_qty": item.get("current_qty"), "report_date": report.get("report_date")}
    return {"status": "DATA_NOT_AVAILABLE", "reason": "item not found in the latest stock report"}


def build_rfq_draft(rfq_text: str, role: str = "md") -> dict[str, Any]:
    """The one real entry point. Pure computation only — never persists
    anything (see rfq_draft_store.py's save_draft() for that, kept
    deliberately separate so a caller can preview a draft without
    committing to a stored record)."""
    if role not in QUOTATION_ROLES:
        return {"status": "ERROR", "reason": f"role {role!r} is not permitted to draft a quotation (md/desk1/desk2 only)"}

    extraction = extract_rfq_text(rfq_text)
    if extraction["status"] != "OK":
        return extraction

    from agent_core.analytics_store.loaders import load_sales_detail_lines
    from agent_core.customer_identity.matcher import match_customer
    from agent_core.customer_identity.store import get_customer_identity_store
    from agent_core.tally_history.store import get_tally_historical_store

    tally_store = get_tally_historical_store()
    tally_item_names = sorted({
        r["data"]["name"] for r in tally_store.list_all("stock_item_master") if r.get("data", {}).get("name")
    })
    sales_lines, _ = load_sales_detail_lines()
    sales_detail_records = tally_store.list_all("sales_detail")

    customer_canonical_id = None
    customer_match_status = "no_name_extracted"
    if extraction["customer_name"]:
        identity_store = get_customer_identity_store()
        match = match_customer(extraction["customer_name"], identity_store)
        customer_match_status = match.status
        if match.status == "VERIFIED":
            customer_canonical_id = match.canonical_customer_id

    line_items: list[dict[str, Any]] = []
    for item in extraction["items"]:
        tally_name, match_confidence = match_item_to_tally(item["description"], tally_item_names)
        if tally_name:
            price = resolve_item_price(tally_name, customer_canonical_id, sales_lines)
            gst = resolve_item_gst_rate(tally_name, sales_detail_records)
            stock = check_stock_availability(tally_name)
        else:
            price = {"rate": None, "source": None, "date": None}
            gst = {"status": "DATA_NOT_AVAILABLE", "reason": "item not matched to a real Tally stock item"}
            stock = {"status": "DATA_NOT_AVAILABLE", "reason": "item not matched to a real Tally stock item"}

        line_items.append({
            "description_raw": item["description"],
            "qty": item["qty"],
            "unit": item.get("unit"),
            "tally_item_name": tally_name,
            "item_match_confidence": match_confidence,
            "rate": price["rate"],
            "price_source": price["source"],
            "price_date": price["date"],
            "gst_rate_percent": gst.get("gst_rate_percent"),
            "gst_source": gst.get("status"),
            "stock_available_qty": stock.get("current_qty"),
            "stock_report_date": stock.get("report_date"),
            "needs_review": tally_name is None or price["rate"] is None,
        })

    return {
        "status": "OK",
        "customer_name": extraction["customer_name"],
        "customer_canonical_id": customer_canonical_id,
        "customer_match_status": customer_match_status,
        "delivery_place": extraction["delivery_place"],
        "line_items": line_items,
        "any_line_needs_review": any(li["needs_review"] for li in line_items),
    }
