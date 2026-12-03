import json
import os
import re
import shutil
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.quotation_pdf import generate_quotation_pdf
from agent_core.portal.atomic_io import atomic_write_json, lock_for

router = APIRouter()

QUOTE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations"
COUNTER_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quote_counter.json"
QUOTE_LOG = os.path.join(QUOTE_DIR, "quote_log.json")

# Urgent fix, 2026-12-03: quote_log.json and quote_counter.json are always
# read/modified/written together (allocating a number touches the counter;
# saving touches the log) — ONE lock covers that whole pair, keyed off
# QUOTE_LOG, same shared primitive agent_core/portal/store.py now uses.
# Every route below that mutates either file holds this for its entire
# read-check-write body, so two near-simultaneous saves can no longer both
# pass the uniqueness check against the same stale snapshot and have the
# second one silently discard the first's new entry.
_STORE_LOCK = lock_for(QUOTE_LOG)

STATUS_DRAFT = "draft"
STATUS_FINAL = "final"

QUOTE_TERMS_DEFAULT = [
    "Price: FOR To Your Works",
    "Tax: GST Extra @18% & HSN Code: 34031900",
    "Delivery: Within 20 days.",
    "Payment Terms: 100% payment within 30 Days",
    "Discount: Not Applicable",
    "Packing & Forwarding Charge: Extra @ 2%",
    "Insurance to our account.",
    "Prices are valid for 30 days.",
    "Our Tin No. 29900405656 & GST No. 29AADCP6488R1Z9",
]

# Service quotations, 2026-12-03 (multiple-service-lines feature): the
# Product defaults above don't make sense for a service line — no
# packing/forwarding, and "HSN Code: 34031900" is a product tax code, not
# a service one. The real SAC code hasn't been confirmed by the owner, so
# this is a literal placeholder rather than a guess — never auto-filled
# into anything that affects a calculation, only the editable terms text.
QUOTE_TERMS_SERVICE_DEFAULT = [
    "Price: FOR To Your Works",
    "Tax: GST Extra @18% & SAC Code: <to be confirmed>",
    "Completion: Within the agreed timeline.",
    "Payment Terms: 100% payment within 30 Days",
    "Discount: Not Applicable",
    "Insurance to our account.",
    "Prices are valid for 30 days.",
    "Our Tin No. 29900405656 & GST No. 29AADCP6488R1Z9",
]


# ---------------------------------------------------------------------------
# Quotation number: auto-allocated, but editable (2026-12-02, tender desk)
#
# The desk enters OLD quotations as well as new ones, so the number and
# the date both have to be typeable — not just whatever today's counter
# says. Three separate concerns, deliberately kept apart:
#
#   1. VALIDATION (hard, _normalise_quote_no): only what would break the
#      PDF filename this number becomes part of, or escape QUOTE_DIR, is
#      rejected. It is intentionally permissive, because the real
#      quote_log.json already holds "Q-23", "001", "QP-01" and
#      "LL/TN/2026-27/O-QTN/ DEVI/PMB -02" — a strict rule would make the
#      genuine historical series un-enterable.
#   2. PATTERN HINT (soft, _pattern_warning): tells the user their number
#      doesn't look like the current house series. Never blocks — see (1).
#   3. UNIQUENESS (hard, _assert_number_is_free): two quotations may never
#      share a number, and the auto counter never hands back a number that
#      has ever been used.
# ---------------------------------------------------------------------------

QUOTE_NO_MAX_LEN = 60

# Safe-in-a-filename characters only: \ : * ? " < > | and control chars
# are out, as is any path traversal (checked separately below).
_QUOTE_NO_ALLOWED_RE = re.compile(r"^[A-Za-z0-9/\-_. ]+$")

# The current house series — Q-<running number>/<MM>/<YYYY>, e.g.
# Q-361/12/2026 — plus the older bare forms ("Q-23", "001", "QP-01") that
# are really the same running series without the date suffix. Used to
# derive the next auto number and for the soft hint, never to reject.
_SERIES_RE = re.compile(r"^(?P<prefix>[A-Za-z]{0,4}-?)(?P<num>\d{1,6})(?:/(?P<mm>\d{2})/(?P<yyyy>\d{4}))?$")

CANONICAL_PATTERN_HINT = "Q-<number>/MM/YYYY"


def _normalise_quote_no(raw: str) -> str:
    """Trim and hard-validate a user-entered quotation number. Raises 400
    with a plain-English message the desk can act on."""
    quote_no = (raw or "").strip()
    if not quote_no:
        raise HTTPException(status_code=400, detail="Quotation number is required")
    if len(quote_no) > QUOTE_NO_MAX_LEN:
        raise HTTPException(status_code=400, detail=f"Quotation number is too long (maximum {QUOTE_NO_MAX_LEN} characters)")
    if not _QUOTE_NO_ALLOWED_RE.match(quote_no):
        raise HTTPException(
            status_code=400,
            detail="Quotation number may only contain letters, numbers, spaces and the symbols / - _ .",
        )
    if ".." in quote_no or quote_no.startswith("/") or quote_no.endswith("/"):
        raise HTTPException(status_code=400, detail="Quotation number may not start or end with / or contain ..")
    return quote_no


def _pattern_warning(quote_no: str) -> str | None:
    """Soft, non-blocking: the number is accepted either way. Returns a
    message only when it does not look like the house series at all.

    Kept deliberately ASCII-only (plain "-", not an em dash): on the PDF
    paths this message travels as the X-Number-Warning response header,
    and HTTP header values are latin-1 — a non-latin-1 character makes
    both Starlette and Express throw while sending, turning a successful
    PDF generation into a 500. _header_safe() below is the backstop."""
    if _SERIES_RE.match(quote_no):
        return None
    return f"This number does not match the usual pattern ({CANONICAL_PATTERN_HINT}) - it has been saved as entered."


def _header_safe(value: str) -> str:
    """Anything that cannot survive a latin-1 HTTP header is dropped —
    see _pattern_warning above for why this matters."""
    return value.encode("latin-1", errors="ignore").decode("latin-1")


def _series_num(quote_no: str) -> int | None:
    match = _SERIES_RE.match((quote_no or "").strip())
    return int(match.group("num")) if match else None


def _counter_last_num() -> int:
    try:
        if os.path.exists(COUNTER_FILE):
            with open(COUNTER_FILE, encoding="utf-8") as f:
                return int(json.load(f).get("last_num", 0))
    except Exception:
        pass
    return 0


def _write_counter(num: int) -> None:
    try:
        # Atomic + fsynced (agent_core/portal/atomic_io.py) — a bare
        # open(..., "w") could leave this file truncated to zero bytes on
        # a crash mid-write, which _counter_last_num() would then read
        # back as 0, re-handing out every number from 1.
        atomic_write_json(COUNTER_FILE, {"last_num": num})
    except Exception:
        pass


def _highest_used_num(log: list) -> int:
    """Highest running number ever used — the counter file AND every
    number actually present in the log, so a manually-typed number higher
    than the counter still pushes the counter past itself and can never be
    handed out again."""
    nums = [n for n in (_series_num(q.get("quote_no", "")) for q in log) if n is not None]
    return max([_counter_last_num(), *nums]) if nums else _counter_last_num()


def _peek_quote_no(log: list | None = None) -> str:
    """Next auto number WITHOUT consuming it (the New Quotation screen's
    pre-fill). Highest existing + 1, never a reused number."""
    num = _highest_used_num(_load_log() if log is None else log) + 1
    return f"Q-{num}/{datetime.now().strftime('%m/%Y')}"


def _commit_quote_no(log: list | None = None) -> str:
    """Next auto number, counter advanced so it is never handed out twice."""
    quote_no = _peek_quote_no(log)
    num = _series_num(quote_no)
    if num is not None:
        _write_counter(num)
    return quote_no


def _assert_number_is_free(log: list, quote_no: str, *, except_for: str = "") -> None:
    if any(q.get("quote_no") == quote_no for q in log if q.get("quote_no") != except_for):
        raise HTTPException(status_code=409, detail=f"Quotation number {quote_no} already exists")


def _resolve_new_number(log: list, requested: str) -> tuple[str, str | None]:
    """The number a brand-new quotation should get: the desk's own entry
    if they typed one (validated + unique), otherwise the auto number.
    Returns (quote_no, soft warning or None)."""
    if (requested or "").strip():
        quote_no = _normalise_quote_no(requested)
        _assert_number_is_free(log, quote_no)
        # A manually-entered number must still push the counter, so the
        # auto allocator can never later hand the same number out again.
        num = _series_num(quote_no)
        if num is not None and num > _counter_last_num():
            _write_counter(num)
        return quote_no, _pattern_warning(quote_no)
    return _commit_quote_no(log), None


def _parse_quote_date(raw: str) -> datetime:
    """The desk types the real date of an old quotation; blank means
    today. Stored and compared as YYYY-MM-DD everywhere."""
    value = (raw or "").strip()
    if not value:
        return datetime.now()
    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Quotation date must be a real date in YYYY-MM-DD format")


def _pdf_filename(quote_no: str, client_name: str) -> str:
    safe = client_name[:20].replace(" ", "_")
    return f"Quotation_{quote_no.replace('/', '_')}_{safe}.pdf"


def _rename_quote_pdfs(old_no: str, new_no: str, other_quote_nos: list[str]) -> list[dict[str, str]]:
    """Renaming a quotation's number renames every PDF that carries it —
    the live file AND every _v1/_v2 … backup — so the folder never holds a
    file whose name claims a number that no longer exists.

    Once "/" is slugified to "_", a shorter number is a textual prefix of a
    longer one ("Q-01" vs "Q-01/04/2026"), so any file that belongs to a
    longer number still present in the log is deliberately left alone."""
    old_prefix = f"Quotation_{old_no.replace('/', '_')}_"
    new_prefix = f"Quotation_{new_no.replace('/', '_')}_"
    foreign_prefixes = [f"Quotation_{n.replace('/', '_')}_" for n in other_quote_nos if len(n) > len(old_no)]

    renamed: list[dict[str, str]] = []
    if not os.path.isdir(QUOTE_DIR):
        return renamed
    for name in sorted(os.listdir(QUOTE_DIR)):
        if not name.startswith(old_prefix) or not name.lower().endswith(".pdf"):
            continue
        if any(name.startswith(p) for p in foreign_prefixes):
            continue
        new_name = new_prefix + name[len(old_prefix):]
        dst = os.path.join(QUOTE_DIR, new_name)
        if os.path.exists(dst):
            # Never clobber a file that already belongs to the new number.
            continue
        os.rename(os.path.join(QUOTE_DIR, name), dst)
        renamed.append({"from": name, "to": new_name})
    return renamed


def _apply_number_change(log: list, idx: int, new_no: str, actor: str) -> str:
    """Renumber the log entry at `idx`, rename its PDFs, and audit it.
    Returns the new live-PDF filename for that entry (unchanged in name
    shape, just renumbered). Caller still writes the log."""
    existing = log[idx]
    old_no = existing.get("quote_no", "")
    _assert_number_is_free(log, new_no, except_for=old_no)

    others = [q.get("quote_no", "") for i, q in enumerate(log) if i != idx and q.get("quote_no")]
    renamed = _rename_quote_pdfs(old_no, new_no, others)

    old_file = existing.get("file", "")
    new_file = next((r["to"] for r in renamed if r["from"] == old_file), old_file) if old_file else ""

    from agent_core.integrations.audit_log import record_decision

    # Numbers and filenames only — never the client, address or line items
    # (same rule _audit below follows).
    record_decision(
        "quotation", new_no, "number_changed", actor or "unknown",
        extra={"old_quote_no": old_no, "new_quote_no": new_no, "renamed_files": len(renamed)},
    )
    return new_file


def _resolve_edit_identity(log: list, idx: int, body: "QuotationActionRequest") -> tuple[str, str, str, str | None, list[str]]:
    """The identity half of an edit — the number and the date, both of
    which the desk may now change. Returns (quote_no, date, live PDF
    filename, soft warning, extra changed-field labels for the audit
    entry).

    Both PUT /{quote_no}/save and PUT /{quote_no} go through here so they
    can never drift apart on what renumbering actually does."""
    existing = log[idx]
    old_no = existing.get("quote_no", "")
    new_file = existing.get("file", "")
    warning: str | None = None
    changed: list[str] = []

    new_no = old_no
    if (body.quote_no or "").strip():
        candidate = _normalise_quote_no(body.quote_no)
        if candidate != old_no:
            new_no = candidate
            warning = _pattern_warning(new_no)
            new_file = _apply_number_change(log, idx, new_no, body.actor)
            changed.append("quote_no")
            num = _series_num(new_no)
            if num is not None and num > _counter_last_num():
                # A renumber past the counter must push it, so the auto
                # allocator can never hand this number out again.
                _write_counter(num)

    old_date = existing.get("date") or datetime.now().strftime("%Y-%m-%d")
    new_date = old_date
    if (body.quote_date or "").strip():
        new_date = _parse_quote_date(body.quote_date).strftime("%Y-%m-%d")
        if new_date != old_date:
            changed.append("date")

    return new_no, new_date, new_file, warning, changed


def _load_log() -> list:
    if os.path.exists(QUOTE_LOG):
        try:
            with open(QUOTE_LOG, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def _save_log(log: list):
    # Atomic + fsynced — see _write_counter's comment above; same risk,
    # same fix.
    atomic_write_json(QUOTE_LOG, log)


@router.get("/next-number")
def next_number():
    """The pre-fill for a new quotation. `quote_no` is a PEEK — it is not
    consumed until the quotation is actually saved, and the desk may
    overwrite it with any number they like (see POST /save, /generate).
    `today` and `pattern_hint` let the screen pre-fill the date field and
    show the expected shape without hard-coding either in the frontend."""
    return {
        "quote_no": _peek_quote_no(),
        "pattern_hint": CANONICAL_PATTERN_HINT,
        "today": datetime.now().strftime("%Y-%m-%d"),
        "defaults": {"terms": QUOTE_TERMS_DEFAULT, "terms_service": QUOTE_TERMS_SERVICE_DEFAULT},
    }


@router.get("/history")
def history(role: str = Query(default="")):
    """`role` is the real session role, forwarded by
    server/src/routes/quotation.routes.ts from the authenticated request
    (never client-supplied) — "" or "md" returns everything, any other
    role returns only that desk's own saved_by entries. Enforced here
    (not just filtered client-side) so this is the one real authority on
    who can see what, same as the ownership check every mutating
    endpoint below shares."""
    log = _load_log()
    if role and role != "md":
        log = [q for q in log if q.get("saved_by") == role]
    return {"quotes": list(reversed(log))}


@router.get("/intelligence-summary")
def intelligence_summary():
    """Smart Features Phase 5 — management-friendly quotation summary.
    Reuses _load_log() (the exact same data GET /history already serves) —
    no second quotation store, no invented status. Deliberately NOT
    role-filtered like /history: this is a business-wide duplicate-quote
    signal meant to catch cross-desk duplicates while anyone is entering a
    new quote, not a per-desk "my quotations" view."""
    log = _load_log()
    total = len(log)

    recent = sorted(log, key=lambda q: q.get("created_at", ""), reverse=True)[:5]
    recent_quotations = [
        {"quote_no": q.get("quote_no"), "client": q.get("client_name", q.get("client", "")), "date": q.get("date"), "grand_total": q.get("grand_total")}
        for q in recent
    ]

    groups: dict[tuple[str, str], list[str]] = {}
    for q in log:
        key = (str(q.get("client_name", q.get("client", ""))).strip().lower(), str(q.get("date", "")))
        groups.setdefault(key, []).append(q.get("quote_no", "?"))
    duplicate_groups = [
        {"client": client, "date": date, "quote_nos": quote_nos, "count": len(quote_nos)}
        for (client, date), quote_nos in groups.items()
        if len(quote_nos) > 1 and client
    ]

    draft_count = sum(1 for q in log if q.get("status") == STATUS_DRAFT)

    return {
        "total_quotations": total,
        "recent_quotations": recent_quotations,
        "draft_quotations": {"count": draft_count},
        "possible_duplicates": {"count": len(duplicate_groups), "groups": duplicate_groups},
        "data_source": "quote_log.json (the same data GET /quotation/history serves)",
    }


class QuoteItem(BaseModel):
    sn_no: str = ""
    product: str = ""
    description: str = ""
    qty: float = 1
    uom: str = "NOS"
    hsn: str = ""
    rate: float = 0


class ClientInfo(BaseModel):
    name: str
    address: str = ""
    city: str = ""
    state: str = "Karnataka"
    pincode: str = ""
    gstin: str = ""
    state_code: str = ""


class QuotationRequest(BaseModel):
    category: str = "Product"  # "Product" or "Service"
    client: ClientInfo
    items: list[QuoteItem]
    add_pf: bool = False
    terms: list[str] = QUOTE_TERMS_DEFAULT
    scope: str = ""
    saved_by: str = ""
    # The number this quotation should carry. On a create (POST /save,
    # POST /generate) blank means "allocate the next auto number". On an
    # edit (PUT /{quote_no}…) the path holds the CURRENT number and this
    # holds the number it should become — blank means "leave it alone".
    quote_no: str = ""
    # The real quotation date (YYYY-MM-DD) — the desk is entering old
    # quotations, so this is not always today. Blank means today on a
    # create, and "unchanged" on an edit.
    quote_date: str = ""


class QuotationActionRequest(QuotationRequest):
    """Adds the two Express-injected, server-side-only identity fields
    every mutating endpoint below needs: `acting_role` for the ownership
    check (desk1/desk2 may only touch their own quotations; md always
    may) and `actor` for the audit log entry. Both are always stamped by
    quotation.routes.ts from the real authenticated session — never
    trusted from the original HTTP client, same rule as saved_by."""
    acting_role: str = ""
    actor: str = ""


def _require_ownership(existing: dict, acting_role: str) -> None:
    if acting_role == "md":
        return
    owner = existing.get("saved_by") or ""
    if not owner:
        raise HTTPException(status_code=403, detail="This quotation has no recorded owner — only md can view or edit it")
    if owner != acting_role:
        raise HTTPException(status_code=403, detail="You can only view or edit your own quotations")


def _calc_totals(body: "QuotationRequest"):
    final_items = [i.model_dump() for i in body.items]
    subtotal = sum(i.qty * i.rate for i in body.items)
    pf_amt = subtotal * 0.02 if body.add_pf else 0
    if body.add_pf:
        final_items.append({
            "sn_no": "P-0000056", "product": "P&F/Freight Charges",
            "description": "Freight Charges", "qty": 1.0, "uom": "PACK",
            "hsn": "998549", "rate": round(pf_amt, 2),
        })
    sub_final = subtotal + pf_amt

    is_igst = body.client.state.strip().lower() != "karnataka"
    gst_amt = sub_final * 0.18 if is_igst else sub_final * 0.09 * 2
    grand = round(sub_final + gst_amt)
    return final_items, is_igst, gst_amt, grand, sub_final


def _calc_and_render(quote_no: str, quote_date: datetime, body: "QuotationRequest"):
    """Shared by generate() and update() — one real GST/PDF calculation
    path, never a second copy that could silently drift."""
    final_items, is_igst, gst_amt, grand, sub_final = _calc_totals(body)
    pdf_bytes = generate_quotation_pdf({
        "quote_no": quote_no,
        "quote_date": quote_date.strftime("%d/%m/%Y"),
        "items": final_items,
        "client": body.client.model_dump(),
        "terms": body.terms,
        "scope": body.scope,
    })
    return pdf_bytes, final_items, is_igst, gst_amt, grand, sub_final


def _content_fields(body: "QuotationRequest", final_items, is_igst, gst_amt, grand, sub_final) -> dict:
    """The quotation's own content — never saved_by/status/file/pdf_version,
    which each caller below sets explicitly for its own operation."""
    return {
        "category": body.category,
        "client": body.client.name,
        "client_name": body.client.name,
        "client_addr": body.client.address,
        "client_city": body.client.city,
        "client_state": body.client.state,
        "client_pin": body.client.pincode,
        "client_gstin": body.client.gstin,
        "client_state_code": body.client.state_code,
        "state": body.client.state,
        "items": final_items,
        "is_igst": is_igst,
        "add_pf": body.add_pf,
        "subtotal": float(sub_final),
        "gst_amt": float(gst_amt),
        "grand_total": int(grand),
        "terms": body.terms,
        "scope": body.scope,
    }


_CHANGED_FIELD_CHECKS = (
    ("category", "category"),
    ("items", "items"),
    ("add_pf", "add_pf"),
    ("terms", "terms"),
    ("scope", "scope"),
    ("client_state", "state"),
)


def _changed_field_names(existing: dict | None, new_fields: dict) -> list[str]:
    """Names only — the audit log must never carry customer identity or
    full line-item content (see _audit below), only WHICH field groups
    changed."""
    if existing is None:
        return []
    return [label for key, label in _CHANGED_FIELD_CHECKS if existing.get(key) != new_fields.get(key)]


def _audit(action: str, quote_no: str, actor: str, *, status: str, pdf_version: int, changed_fields: list[str], old_grand_total, new_grand_total) -> None:
    from agent_core.integrations.audit_log import record_decision

    record_decision(
        "quotation", quote_no, action, actor or "unknown",
        extra={
            "status": status,
            "pdf_version": pdf_version,
            "changed_fields": changed_fields,
            "old_grand_total": old_grand_total,
            "new_grand_total": new_grand_total,
        },
    )


@router.post("/generate")
def generate(body: QuotationActionRequest):
    """Create a new quotation AND generate its PDF in one step — status
    "final" from the start. See POST /save for the no-PDF "draft" path."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")
    if not body.items or all(i.qty * i.rate <= 0 for i in body.items):
        raise HTTPException(status_code=400, detail="Add at least one item with price")

    # Urgent fix, 2026-12-03: the whole number-allocation + PDF-write +
    # log-append cycle is one critical section — see _STORE_LOCK's comment.
    with _STORE_LOCK:
        log = _load_log()
        # Date BEFORE number, always: _resolve_new_number advances the real
        # counter, so allocating first would permanently burn a quotation
        # number every time a request failed validation afterwards — leaving
        # gaps in the series the desk can never fill.
        quote_date = _parse_quote_date(body.quote_date)
        quote_no, number_warning = _resolve_new_number(log, body.quote_no)

        pdf_bytes, final_items, is_igst, gst_amt, grand, sub_final = _calc_and_render(quote_no, quote_date, body)

        os.makedirs(QUOTE_DIR, exist_ok=True)
        fname = _pdf_filename(quote_no, body.client.name)
        fpath = os.path.join(QUOTE_DIR, fname)
        with open(fpath, "wb") as f:
            f.write(pdf_bytes)

        content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)
        log.append({
            "quote_no": quote_no,
            "date": quote_date.strftime("%Y-%m-%d"),
            **content,
            "status": STATUS_FINAL,
            "file": fname,
            "pdf_version": 1,
            "created_at": quote_date.strftime("%Y-%m-%d %H:%M"),
            "saved_by": body.saved_by,
            "last_edited_by": body.actor or body.saved_by,
        })
        _save_log(log)

        _audit("pdf_generated", quote_no, body.actor, status=STATUS_FINAL, pdf_version=1, changed_fields=[], old_grand_total=None, new_grand_total=int(grand))

    headers = {
        "Content-Disposition": f'attachment; filename="{fname}"',
        "X-Quote-No": quote_no,
        "X-Grand-Total": str(grand),
        "X-Pdf-Version": "1",
    }
    if number_warning:
        headers["X-Number-Warning"] = _header_safe(number_warning)
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


@router.post("/save")
def save_new(body: QuotationActionRequest):
    """Create a new quotation WITHOUT a PDF — status "draft". Deliberately
    more lenient than /generate: a draft is allowed to have no priced
    items yet (it's a work-in-progress save, not a document being
    issued) — only a real client name is required."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")

    with _STORE_LOCK:
        log = _load_log()
        # Date before number — see the same note in generate() above: an
        # allocated number is gone for good, so nothing may be allocated until
        # every input has passed validation.
        quote_date = _parse_quote_date(body.quote_date)
        quote_no, number_warning = _resolve_new_number(log, body.quote_no)
        final_items, is_igst, gst_amt, grand, sub_final = _calc_totals(body)
        content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)

        log.append({
            "quote_no": quote_no,
            "date": quote_date.strftime("%Y-%m-%d"),
            **content,
            "status": STATUS_DRAFT,
            "file": "",
            "pdf_version": 0,
            "created_at": quote_date.strftime("%Y-%m-%d %H:%M"),
            "saved_by": body.saved_by,
            "last_edited_by": body.actor or body.saved_by,
        })
        _save_log(log)

        _audit("created", quote_no, body.actor, status=STATUS_DRAFT, pdf_version=0, changed_fields=[], old_grand_total=None, new_grand_total=int(grand))

    return {
        "quote_no": quote_no,
        "date": quote_date.strftime("%Y-%m-%d"),
        "status": STATUS_DRAFT,
        "grand_total": int(grand),
        "number_warning": number_warning,
    }


@router.put("/{quote_no:path}/save")
def save_existing(quote_no: str, body: QuotationActionRequest):
    """Edit an existing quotation's content WITHOUT touching its PDF —
    same quote_no, never a new entry. Registered ABOVE PUT /{quote_no}
    below: FastAPI's `:path` converter matches slashes too, so the more
    specific "/save" suffix route must be tried first or it would never
    be reached."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")

    with _STORE_LOCK:
        log = _load_log()
        idx = next((i for i, q in enumerate(log) if q.get("quote_no") == quote_no), None)
        if idx is None:
            raise HTTPException(status_code=404, detail="Quote not found")
        existing = log[idx]
        _require_ownership(existing, body.acting_role)

        final_items, is_igst, gst_amt, grand, sub_final = _calc_totals(body)
        content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)
        changed = _changed_field_names(existing, content)

        new_no, new_date, new_file, number_warning, renumber_changes = _resolve_edit_identity(log, idx, body)
        changed.extend(renumber_changes)

        log[idx] = {
            **existing,
            **content,
            "quote_no": new_no,
            "date": new_date,
            "file": new_file,
            # A content save without a fresh PDF never claims "final" — the
            # on-disk PDF (if any) no longer reflects this saved content.
            "status": STATUS_DRAFT,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            # Ownership never changes on an edit — only who most recently
            # touched it does.
            "saved_by": existing.get("saved_by", ""),
            "last_edited_by": body.actor or existing.get("last_edited_by", ""),
        }
        _save_log(log)

        _audit("saved", new_no, body.actor, status=STATUS_DRAFT, pdf_version=int(existing.get("pdf_version", 0)), changed_fields=changed, old_grand_total=existing.get("grand_total"), new_grand_total=int(grand))

    return {
        "quote_no": new_no,
        "date": new_date,
        "status": STATUS_DRAFT,
        "grand_total": int(grand),
        "number_warning": number_warning,
    }


@router.get("/download/{quote_no:path}")
def download(quote_no: str, role: str = Query(default="")):
    log = _load_log()
    entry = next((q for q in log if q.get("quote_no") == quote_no), None)
    if not entry:
        raise HTTPException(status_code=404, detail="Quote not found")
    _require_ownership(entry, role)
    if not entry.get("file"):
        raise HTTPException(status_code=404, detail="This quotation is still a draft — no PDF has been generated yet")

    pdf_bytes = generate_quotation_pdf({
        "quote_no": entry["quote_no"],
        "quote_date": datetime.strptime(entry["date"], "%Y-%m-%d").strftime("%d/%m/%Y"),
        "items": entry["items"],
        "client": {
            "name": entry.get("client_name", ""), "address": entry.get("client_addr", ""),
            "city": entry.get("client_city", ""), "state": entry.get("client_state", ""),
            "pincode": entry.get("client_pin", ""), "gstin": entry.get("client_gstin", ""),
            "state_code": entry.get("client_state_code", ""),
        },
        "terms": entry.get("terms", QUOTE_TERMS_DEFAULT),
        "scope": entry.get("scope", ""),
    })
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{entry["file"]}"'},
    )


@router.put("/{quote_no:path}")
def update(quote_no: str, body: QuotationActionRequest):
    """Edit an existing quotation AND (re)generate its PDF — status
    becomes/stays "final", same quote_no, no counter increment, no new
    quote_log.json entry. Before overwriting a live PDF that already
    exists, the file being replaced is kept forever as a numbered backup
    (_v1, _v2, …) — see the versioning block below."""
    if not body.client.name:
        raise HTTPException(status_code=400, detail="Client name is required")
    if not body.items or all(i.qty * i.rate <= 0 for i in body.items):
        raise HTTPException(status_code=400, detail="Add at least one item with price")

    with _STORE_LOCK:
        log = _load_log()
        idx = next((i for i, q in enumerate(log) if q.get("quote_no") == quote_no), None)
        if idx is None:
            raise HTTPException(status_code=404, detail="Quote not found")
        existing = log[idx]
        _require_ownership(existing, body.acting_role)

        # Number and date are both editable (2026-12-02): renaming happens
        # FIRST, so the version-backup block below operates on already-
        # renumbered files and never leaves a _v1 backup carrying the old
        # number. The date only moves if the desk actually changed it —
        # editing a quote otherwise fixes its content without re-issuing it on
        # today's date.
        new_quote_no, quote_date_str, renamed_live_file, number_warning, renumber_changes = _resolve_edit_identity(log, idx, body)
        quote_date = datetime.strptime(quote_date_str, "%Y-%m-%d")
        pdf_bytes, final_items, is_igst, gst_amt, grand, sub_final = _calc_and_render(new_quote_no, quote_date, body)
        content = _content_fields(body, final_items, is_igst, gst_amt, grand, sub_final)
        changed = _changed_field_names(existing, content)
        changed.extend(renumber_changes)

        os.makedirs(QUOTE_DIR, exist_ok=True)
        fname = _pdf_filename(new_quote_no, body.client.name)
        old_file = renamed_live_file
        old_version = int(existing.get("pdf_version", 0))
        if old_file:
            old_fpath = os.path.join(QUOTE_DIR, old_file)
            if os.path.exists(old_fpath):
                # Keep the file being superseded forever, labeled with the
                # version it WAS (v0 for a pre-versioning legacy file) — the
                # log entry's own "file" always points at the new live copy.
                backup_name = re.sub(r"\.pdf$", f"_v{old_version}.pdf", old_file, flags=re.IGNORECASE)
                shutil.copy2(old_fpath, os.path.join(QUOTE_DIR, backup_name))
                if fname != old_file:
                    os.remove(old_fpath)
        fpath = os.path.join(QUOTE_DIR, fname)
        with open(fpath, "wb") as f:
            f.write(pdf_bytes)
        new_version = old_version + 1

        log[idx] = {
            **existing,
            **content,
            "quote_no": new_quote_no,
            "date": quote_date_str,
            "status": STATUS_FINAL,
            "file": fname,
            "pdf_version": new_version,
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "saved_by": existing.get("saved_by", ""),
            "last_edited_by": body.actor or existing.get("last_edited_by", ""),
        }
        _save_log(log)

        _audit("updated", new_quote_no, body.actor, status=STATUS_FINAL, pdf_version=new_version, changed_fields=changed, old_grand_total=existing.get("grand_total"), new_grand_total=int(grand))

    headers = {
        "Content-Disposition": f'attachment; filename="{fname}"',
        "X-Quote-No": new_quote_no,
        "X-Grand-Total": str(grand),
        "X-Pdf-Version": str(new_version),
    }
    if number_warning:
        headers["X-Number-Warning"] = _header_safe(number_warning)
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


@router.delete("/{quote_no:path}")
def delete(quote_no: str, role: str = Query(default="")):
    with _STORE_LOCK:
        log = _load_log()
        entry = next((q for q in log if q.get("quote_no") == quote_no), None)
        if not entry:
            raise HTTPException(status_code=404, detail="Quote not found")
        _require_ownership(entry, role)

        # A draft has file == "", and os.path.join(QUOTE_DIR, "") is QUOTE_DIR
        # ITSELF — the unguarded version of this called os.remove() on the whole
        # quotations directory, so deleting any draft quotation was a hard 500
        # (WinError 5). Only ever remove a real, named file.
        fname = (entry.get("file") or "").strip()
        if fname:
            fpath = os.path.join(QUOTE_DIR, fname)
            if os.path.isfile(fpath):
                os.remove(fpath)

        log = [q for q in log if q.get("quote_no") != quote_no]
        _save_log(log)

        # Numbers only, never customer data — same rule as _audit.
        from agent_core.integrations.audit_log import record_decision

        record_decision("quotation", quote_no, "deleted", role or "unknown", extra={"had_pdf": bool(fname)})
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Smart RFQ Quote Agent — MASTER TASK v4, Phase 1. Real logic lives in
# agent_core.quotation.rfq_agent (framework-agnostic, independently
# testable) + rfq_draft_store.py (persistence). Finalizing an approved
# draft reuses THIS FILE's own generate() function directly (plain
# function call, not a second HTTP round trip) — one real PDF-generation
# code path, never a duplicate. "MD approves" is this phase's own
# simpler draft-status mechanism (Phase 7's own explicit scope is
# migrating this into the unified Approval Engine).
# ---------------------------------------------------------------------------

class RfqDraftRequest(BaseModel):
    role: str = "md"
    rfq_text: str
    created_by: str = ""


@router.post("/rfq/draft")
def create_rfq_draft(body: RfqDraftRequest):
    from agent_core.quotation.rfq_agent import build_rfq_draft
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    draft = build_rfq_draft(body.rfq_text, role=body.role)
    if draft.get("status") != "OK":
        raise HTTPException(status_code=400, detail=draft.get("reason", "could not build RFQ draft"))
    return get_rfq_draft_store().save_draft(draft, body.rfq_text, created_by=body.created_by or body.role)


@router.get("/rfq/drafts")
def list_rfq_drafts(status: str | None = None):
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    return {"drafts": get_rfq_draft_store().list_all(status=status)}


@router.get("/rfq/drafts/{draft_id}")
def get_rfq_draft(draft_id: str):
    from agent_core.quotation.rfq_draft_store import get_rfq_draft_store

    record = get_rfq_draft_store().get(draft_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No such RFQ draft")
    return record


class RfqDecisionRequest(BaseModel):
    role: str = "md"
    decided_by: str = ""
    client: ClientInfo | None = None
    # description_raw -> final rate, for any line the draft itself could
    # not price — MD's own real decision, never a value this system
    # invents or auto-fills.
    overrides: dict[str, float] = {}
    terms: list[str] = QUOTE_TERMS_DEFAULT
    scope: str = ""
    add_pf: bool = False
    # MASTER TASK v4, Phase 7 — the unified /approvals page's own
    # "approve/reject + reason" requirement; optional so every existing
    # caller that omits it keeps working unchanged.
    reason: str | None = None


@router.post("/rfq/drafts/{draft_id}/approve")
def approve_rfq_draft(draft_id: str, body: RfqDecisionRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail="only md can approve an RFQ draft")
    from agent_core.quotation.rfq_draft_store import STATUS_APPROVED, get_rfq_draft_store

    store = get_rfq_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No such RFQ draft")
    if record["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"draft already {record['status']}")
    if body.client is None:
        raise HTTPException(status_code=400, detail="client details are required to finalize a quotation")

    items: list[QuoteItem] = []
    for line in record["draft"]["line_items"]:
        rate = body.overrides.get(line["description_raw"], line["rate"])
        if rate is None:
            raise HTTPException(
                status_code=400,
                detail=f"line '{line['description_raw']}' still has no price — provide an override to approve",
            )
        items.append(QuoteItem(
            product=line["tally_item_name"] or line["description_raw"],
            description=line["description_raw"],
            qty=line["qty"],
            uom=(line.get("unit") or "NOS"),
            rate=rate,
        ))

    quotation_request = QuotationActionRequest(
        client=body.client, items=items, terms=body.terms, scope=body.scope,
        add_pf=body.add_pf, saved_by=body.decided_by or "md",
        acting_role="md", actor=body.decided_by or "md",
    )
    pdf_response = generate(quotation_request)  # the SAME /generate logic, called directly — no duplicate
    quote_no = pdf_response.headers["X-Quote-No"]
    store.decide(draft_id, STATUS_APPROVED, decided_by=body.decided_by or "md", quote_no=quote_no)

    from agent_core.integrations.audit_log import record_decision

    record_decision("rfq", draft_id, "approved", body.decided_by or "md", reason=body.reason, extra={"quote_no": quote_no})
    return pdf_response


@router.post("/rfq/drafts/{draft_id}/reject")
def reject_rfq_draft(draft_id: str, body: RfqDecisionRequest):
    if body.role != "md":
        raise HTTPException(status_code=403, detail="only md can reject an RFQ draft")
    from agent_core.quotation.rfq_draft_store import STATUS_REJECTED, get_rfq_draft_store

    store = get_rfq_draft_store()
    record = store.get(draft_id)
    if record is None:
        raise HTTPException(status_code=404, detail="No such RFQ draft")
    if record["status"] != "draft":
        raise HTTPException(status_code=409, detail=f"draft already {record['status']}")
    decided = store.decide(draft_id, STATUS_REJECTED, decided_by=body.decided_by or "md")

    from agent_core.integrations.audit_log import record_decision

    record_decision("rfq", draft_id, "rejected", body.decided_by or "md", reason=body.reason)
    return decided
