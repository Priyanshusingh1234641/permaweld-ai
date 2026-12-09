"""
Permaweld Direct Tally Connector
Connects live to Tally via its built-in HTTP XML server (no Excel export needed).

SETUP (one-time in Tally):
  TallyPrime → F12 (Configure) → Advanced Configuration
  → Enable TallyPrime Server → Port: 9000 → Accept

Then this module pulls data directly from running Tally.
"""
import re
import time
import requests
import xml.etree.ElementTree as ET
import pandas as pd
import json
import os
from datetime import datetime, date

CONFIG_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_config.json"

def _load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                return json.load(f)
        except:
            pass
    return {"host": "localhost", "port": 9000}

def save_config(host: str, port: int = 9000):
    os.makedirs(os.path.dirname(CONFIG_FILE), exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump({"host": host.strip(), "port": port}, f)

def _get_url() -> str:
    # MASTER TASK v3, Fix 9 (2026-11-05) — thin wrapper. This module's
    # own _load_config()/save_config()/CONFIG_FILE above are kept as-is
    # (get_current_config() below still calls _load_config() directly,
    # and save_config() is this module's own write path for the host/
    # port config file — a different concern from reading Tally data).
    # Only the URL derivation itself is now shared with tally_mcp.py's
    # own (previously independent) copy — see utils/tally_xml_utils.py.
    from utils.tally_xml_utils import get_url

    return get_url()

TIMEOUT = 10  # seconds


# ════════════════════════════════════════════════════════════
# CONNECTION CHECK
# ════════════════════════════════════════════════════════════

def is_tally_running(host: str = None, port: int = None, attempts: int = 3) -> bool:
    """Check if Tally HTTP server is active.

    Retries a FAILED probe before reporting Tally down (2026-12-09). The
    probe itself is unchanged — still a plain GET with timeout=3, and a
    healthy Tally answers it on the first attempt (measured live: 8-28 ms
    over 10 consecutive probes, so the 3 s timeout is generous), which is
    why this stays `called_once` for a reachable server.

    Why retry at all: TallyPrime's HTTP server is single-worker, so one
    sufficiently busy moment makes this probe time out even though Tally
    is perfectly healthy. Every caller treats a False here as "Tally is
    down" and abandons the entire run — `master_sync.py` returns
    TALLY_UNAVAILABLE and fetches nothing, then waits for tomorrow's
    tick. Confirmed live on 2026-12-09: stock_master_sync started
    05:00:00.78 UTC and gave up at 05:00:03.95 (i.e. exactly on the 3 s
    timeout) reporting "Tally HTTP server is not reachable", while a
    Balance Sheet request succeeded against that same Tally 12 seconds
    later at 05:00:16 — Tally was never down. A whole day's stock and
    outstanding snapshot was skipped because of one busy moment.

    Three quick attempts cost ~17 ms against a healthy server and at most
    ~9 s against a genuinely dead one, which no caller is sensitive to."""
    if host:
        h = host if host.startswith("http") else f"http://{host}"
        url = f"{h}:{port or 9000}"
    else:
        url = _get_url()
    for attempt in range(max(1, attempts)):
        try:
            r = requests.get(url, timeout=3)
            if r.status_code == 200:
                return True
        except Exception:  # noqa: BLE001 — any failure is just "not yet"; retried below
            pass
        if attempt < max(1, attempts) - 1:
            time.sleep(0.5)
    return False


def _post(xml_body: str, timeout: int = None, inject_company: bool = True) -> str:
    """Send XML request to Tally and return raw response, sanitized.

    Fix (confirmed live, TallyPrime Complete Data Extraction phase): a
    large real collection (e.g. all 4,263 ledger names) can contain a
    numeric XML character reference (&#N;) for a codepoint the XML 1.0
    spec forbids (e.g. a stray control character typed into a real
    ledger/party name at some point). xml.etree.ElementTree.fromstring()
    raises ParseError on that — "reference to invalid character
    number" — which previously meant ANY caller parsing a large enough
    real collection (including this module's own _parse_vouchers/
    _parse_stock/_parse_outstanding on a big enough register) could be
    taken down by a single bad character buried in thousands of
    records. Every caller of _post() gets this for free; no caller
    needs its own workaround.

    `inject_company=False` (see get_company_name()'s own docstring for
    the real incident this fixes) skips the <SVCURRENTCOMPANY> stamp for
    this one request — never used to fetch real business data, only by
    the one function whose job is to discover the truth independent of
    what's configured."""
    r = _send_raw(xml_body, timeout, inject_company=inject_company)
    r.encoding = "utf-8"
    text = _strip_invalid_xml_char_refs(r.text)
    text = _strip_raw_invalid_xml_chars(text)
    return text


def _send_raw(xml_body: str, timeout: int = None, inject_company: bool = True):
    """The single place this module actually issues a Tally HTTP
    request. _post() calls this and then cleans the result; added so a
    diagnostic raw-capture wrapper (see capture_raw_response_for_diagnostics
    below) can reuse the exact same request-building/HTTP-post call
    instead of sending a second request for the same logical call.
    Returns the untouched requests.Response — no encoding/cleaning here.

    MASTER TASK v3 — company-targeting fix. Every outgoing request is
    stamped with <SVCURRENTCOMPANY> (root .env's TALLY_COMPANY) here, in
    this one chokepoint, rather than in each of this module's ~15
    individual request-building functions — see utils/tally_company.py's
    own docstring for why this is the single place it belongs. A request
    with no <STATICVARIABLES> block (none exist in this module) or no
    TALLY_COMPANY configured is sent unchanged, same as before this fix.

    `inject_company=False` sends the request exactly as built, with no
    <SVCURRENTCOMPANY> stamp at all — see get_company_name()'s docstring."""
    from utils.tally_company import inject_current_company

    body = inject_current_company(xml_body) if inject_company else xml_body
    return requests.post(_get_url(), data=body.encode("utf-8"),
                      headers={"Content-Type": "text/xml"},
                      timeout=timeout or TIMEOUT)


# ════════════════════════════════════════════════════════════
# DIAGNOSTIC RAW CAPTURE (Probe A) — explicit opt-in only.
#
# Not called by _post(), any fetch_*_live(), or sync_all_from_tally() —
# ordinary fetches and syncs are completely unaffected by this. Exists
# only so one, separately-authorized diagnostic request ("Probe A") can
# capture the EXACT raw HTTP response bytes Tally sent, before
# _strip_invalid_xml_char_refs()/_strip_raw_invalid_xml_chars() or any
# XML parsing touches them — for diagnosing whether those cleaning
# steps themselves are discarding something that matters. Reuses
# _send_raw(), the same call _post() uses, so calling this never
# results in a second request for the one call made.
# ════════════════════════════════════════════════════════════

def capture_raw_response_for_diagnostics(xml_body: str, capture_path: str, timeout: int = None) -> bytes:
    """Diagnostic-only; never invoked automatically. Sends exactly ONE
    HTTP request (via _send_raw()) and writes the raw, unprocessed
    response bytes — before any XML cleaning or parsing — to
    `capture_path`. Returns those same bytes.

    Refuses to run if `capture_path` already exists (raises
    FileExistsError), so this can never clobber a prior capture or any
    other file — call again with a new, uniquely named path. Writes
    nowhere else: no production data directory, database, log file, or
    cloud service is touched by this function."""
    if os.path.exists(capture_path):
        raise FileExistsError(
            f"Refusing to overwrite existing diagnostic capture file: {capture_path}"
        )
    r = _send_raw(xml_body, timeout)
    raw_bytes = r.content
    parent = os.path.dirname(capture_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(capture_path, "xb") as f:  # exclusive create: atomic no-overwrite guarantee
        f.write(raw_bytes)
    return raw_bytes


_NUMERIC_CHAR_REF_RE = re.compile(r'&#(x?)([0-9A-Fa-f]+);')

# Fix (confirmed live, Complete TallyPrime Data Extraction phase): every
# real voucher's <STATKEY> element (Tally's own internal GST statutory
# tracking identifier, inside the <STAT.LIST> block every voucher has)
# contains RAW, unescaped ASCII 0x05 (ENQ) bytes as Tally's own internal
# field separator — e.g. "2024\x0574266\x05Outward Invoice\x05PMB/24-25/
# O-001". This is not a numeric character reference (the fix above does
# not catch it) — it is the literal control byte sitting directly in the
# XML text content, which XML 1.0 forbids outside tab/LF/CR. Confirmed by
# directly inspecting a real one-month Sales Register response; present
# in EVERY voucher, not a one-off data-entry anomaly, so this cannot be
# "fixed" by cleaning source data — it is Tally's own export behavior.
# Stripped the same conservative way as the numeric-reference fix: only
# bytes outside the XML-legal ranges are removed, so no real party/
# product/narration character is ever altered.
_RAW_INVALID_XML_CHAR_RANGES = (
    (0x09, 0x09), (0x0A, 0x0A), (0x0D, 0x0D),
    (0x20, 0xD7FF), (0xE000, 0xFFFD), (0x10000, 0x10FFFF),
)
_RAW_INVALID_XML_CHAR_PATTERN = "[^" + "".join(
    f"{chr(lo)}-{chr(hi)}" if lo != hi else chr(lo)
    for lo, hi in _RAW_INVALID_XML_CHAR_RANGES
) + "]"
_RAW_INVALID_XML_CHAR_RE = re.compile(_RAW_INVALID_XML_CHAR_PATTERN)


def _strip_raw_invalid_xml_chars(text: str) -> str:
    # MASTER TASK v3, Fix 9 (2026-11-05) — thin wrapper; tally_mcp.py had
    # the identical algorithm, independently written. See utils/
    # tally_xml_utils.py's own module docstring.
    from utils.tally_xml_utils import strip_raw_invalid_xml_chars

    return strip_raw_invalid_xml_chars(text)


def _is_valid_xml_char(codepoint: int) -> bool:
    from utils.tally_xml_utils import is_valid_xml_char

    return is_valid_xml_char(codepoint)


def _strip_invalid_xml_char_refs(text: str) -> str:
    """Removes only numeric character references (&#N; / &#xN;) that
    resolve to a codepoint XML 1.0 forbids — never touches any other
    text, so a real, valid character in a party/ledger/product name is
    never altered.

    MASTER TASK v3, Fix 9 (2026-11-05) — thin wrapper; see utils/
    tally_xml_utils.py's own module docstring."""
    from utils.tally_xml_utils import strip_invalid_xml_char_refs

    return strip_invalid_xml_char_refs(text)


def get_current_config() -> dict:
    return _load_config()


# ════════════════════════════════════════════════════════════
# COMPANY INFO
# ════════════════════════════════════════════════════════════

def get_company_name() -> str:
    """Get currently open company name from Tally.

    Fix (confirmed live, this phase — TallyPrime Read-Only Connection
    Setup): the previous "List of Companies" REPORTNAME does not exist in
    this TallyPrime version/configuration — Tally itself returns a
    well-formed <RESPONSE><LINEERROR>Could not find Report 'List of
    Companies'!</LINEERROR></RESPONSE>, which this function's old code
    never checked for, so every real connection silently fell through to
    "Unknown Company" even while genuinely connected. Replaced with the
    standard read-only custom-TDL Collection pattern (TYPE>Company,
    $Name) — verified live against the real, currently open company,
    which returned its real name correctly. Still strictly read-only:
    TALLYREQUEST is "EXPORT"/TYPE "DATA" and the TDL COLLECTION only
    FETCHes/SETs a field for display — no ALTER/CREATE/IMPORT anywhere in
    this request, same safety contract as every other function in this
    module.

    Second fix (confirmed live, MASTER TASK v3 — company-targeting fix,
    follow-up): deliberately sent with inject_company=False — this
    function's entire job is to report the truth of what's actually
    open, independent of what TALLY_COMPANY configures. Every OTHER
    request in this module gets <SVCURRENTCOMPANY> stamped so Tally
    scopes to the configured company; stamping it HERE too was
    self-defeating — confirmed live: when the configured company didn't
    match what was actually open, Tally rejected the whole request with
    <LINEERROR>Could not set 'SVCurrentCompany' to '...'</LINEERROR>
    instead of returning report data, and this function's old code
    collapsed that straight to "Unknown Company" — masking the real
    answer (verify_target_company()'s own mismatch error then reported
    the misleading "Tally answered 'Unknown Company'" instead of naming
    the real open company). verify_target_company() depends on this
    function telling the truth even — especially — when the configured
    company is wrong; it can never ask Tally to scope to the thing it is
    trying to verify.
    """
    xml = """<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>EXPORT</TALLYREQUEST>
    <TYPE>DATA</TYPE>
    <ID>PermaweldCompanyNameReport</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="PermaweldCompanyCollection" ISINITIALIZE="Yes">
            <TYPE>Company</TYPE>
          </COLLECTION>
          <REPORT NAME="PermaweldCompanyNameReport">
            <FORMS>PermaweldCompanyForm</FORMS>
          </REPORT>
          <FORM NAME="PermaweldCompanyForm">
            <TOPPARTS>PermaweldCompanyPart</TOPPARTS>
          </FORM>
          <PART NAME="PermaweldCompanyPart">
            <LINES>PermaweldCompanyLine</LINES>
            <REPEAT>PermaweldCompanyLine : PermaweldCompanyCollection</REPEAT>
            <SCROLLED>Vertical</SCROLLED>
          </PART>
          <LINE NAME="PermaweldCompanyLine">
            <FIELDS>PermaweldCompanyNameField</FIELDS>
          </LINE>
          <FIELD NAME="PermaweldCompanyNameField">
            <SET>$Name</SET>
          </FIELD>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""
    try:
        resp = _post(xml, inject_company=False)
        root = ET.fromstring(resp)
        # A failed/unrecognized report comes back as a well-formed
        # <RESPONSE><LINEERROR>...</LINEERROR></RESPONSE> — a real response,
        # not an exception, so it must be checked explicitly rather than
        # assumed successful just because parsing didn't raise.
        if root.find(".//LINEERROR") is not None:
            return "Unknown Company"
        name_el = root.find(".//PERMAWELDCOMPANYNAMEFIELD")
        name = name_el.text.strip() if name_el is not None and name_el.text else ""
        return name or "Unknown Company"
    except Exception:
        return "Unknown Company"


# ════════════════════════════════════════════════════════════
# MASTER DATA (LIVE) — Complete TallyPrime Data Extraction phase.
#
# A single generic, read-only TDL-Collection fetcher (same pattern
# verified live for get_company_name() above: TALLYREQUEST EXPORT /
# TYPE DATA with an inline Report+Form+Part+Line+Field chain over a
# COLLECTION of the given TYPE — never ALTER/CREATE/IMPORT). Every
# master-data function below is a thin, specific wrapper over this one
# function — no competing fetch mechanism, no duplicated XML-building
# logic per category.
# ════════════════════════════════════════════════════════════

def _fetch_collection_rows(
    type_name: str, field_exprs: dict, timeout: int = 30,
    as_on_date: str | None = None, name_filter_exact: list[str] | None = None,
) -> list[dict]:
    """field_exprs: {output_key: tally_$expression}, e.g. {"name": "$Name",
    "parent": "$Parent"}. Returns a list of dicts with exactly those keys,
    in collection order, for every record Tally returns — never a capped
    sample (callers that want a sample slice it themselves). Returns []
    if Tally reports the TYPE doesn't exist (LINEERROR) rather than
    raising, so one unsupported category never aborts a caller fetching
    several in sequence; a genuine connection failure (timeout/refused)
    DOES raise, so it is never silently mistaken for "this category has
    zero records".

    `as_on_date` (YYYYMMDD, optional) adds <SVTODATE> to the request —
    confirmed live (Stock-vs-Tally Reconciliation phase) that Tally
    genuinely scopes a StockItem's $ClosingBalance/$ClosingValue/
    $ClosingRate to that historical date rather than always "now",
    computed using that item's own real configured valuation method
    (FIFO/Avg. Cost/...) — this is how a past period's closing balance is
    read from Tally directly, never recomputed here.

    `name_filter_exact` (optional) restricts the collection to exactly
    those names via a $Name = "..." OR ... TDL filter — omitted entirely
    (fetch everything) when None, never an empty-result footgun for an
    empty list vs. None being conflated."""
    keys = list(field_exprs.keys())
    field_names = ",".join(f"PF{i+1}" for i in range(len(keys)))
    field_tags = "".join(f'<FIELD NAME="PF{i+1}"><SET>{field_exprs[k]}</SET></FIELD>' for i, k in enumerate(keys))
    # Confirmed live this phase: SVTODATE alone is NOT enough to pin a
    # StockItem's $ClosingBalance to a past date for a date near "now" —
    # Tally silently kept returning today's live figure. SVFROMDATE set
    # to the SAME date alongside it is what actually makes Tally scope
    # the object fetch to that exact point in time (proven: value genuinely
    # varies by month when both are set; a SVTODATE-only probe against
    # several near-today dates returned the identical, unchanged figure
    # every time despite real intervening Sales vouchers).
    as_on_tag = f"<SVFROMDATE>{as_on_date}</SVFROMDATE><SVTODATE>{as_on_date}</SVTODATE>" if as_on_date else ""
    filter_tag = ""
    filter_system = ""
    if name_filter_exact:
        escaped = [n.replace('"', '""') for n in name_filter_exact]
        expr = " OR ".join(f'$Name = "{n}"' for n in escaped)
        filter_tag = "<FILTER>PermaweldNameFilter</FILTER>"
        filter_system = f'<SYSTEM TYPE="Formulae" NAME="PermaweldNameFilter">{expr}</SYSTEM>'
    xml = f"""<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>EXPORT</TALLYREQUEST>
    <TYPE>DATA</TYPE>
    <ID>PermaweldMasterReport</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
        {as_on_tag}
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="PermaweldMasterCollection" ISINITIALIZE="Yes">
            <TYPE>{type_name}</TYPE>
            {filter_tag}
          </COLLECTION>
          {filter_system}
          <REPORT NAME="PermaweldMasterReport">
            <FORMS>PermaweldMasterForm</FORMS>
          </REPORT>
          <FORM NAME="PermaweldMasterForm">
            <TOPPARTS>PermaweldMasterPart</TOPPARTS>
          </FORM>
          <PART NAME="PermaweldMasterPart">
            <LINES>PermaweldMasterLine</LINES>
            <REPEAT>PermaweldMasterLine : PermaweldMasterCollection</REPEAT>
            <SCROLLED>Vertical</SCROLLED>
          </PART>
          <LINE NAME="PermaweldMasterLine">
            <FIELDS>{field_names}</FIELDS>
          </LINE>
          {field_tags}
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""
    resp = _post(xml, timeout=timeout)
    root = ET.fromstring(resp)
    if root.find(".//LINEERROR") is not None:
        return []
    columns = [[el.text for el in root.iter(f"PF{i+1}")] for i in range(len(keys))]
    if not columns or not columns[0]:
        return []
    return [dict(zip(keys, row)) for row in zip(*columns)]


def fetch_companies_live() -> list[dict]:
    """Every company CURRENTLY OPEN in this Tally instance (Tally can have
    more than one open at once) — name + books-starting-from date. This
    is the authoritative way to confirm how many companies, and which
    ones, are actually accessible right now; never assumed to be exactly
    one."""
    return _fetch_collection_rows("Company", {"name": "$Name", "starting_from": "$StartingFrom"})


def fetch_groups_live() -> list[dict]:
    return _fetch_collection_rows("Group", {"name": "$Name", "parent": "$Parent", "is_revenue": "$IsRevenue", "is_deemedpositive": "$IsDeemedPositive"})


def fetch_voucher_types_live() -> list[dict]:
    return _fetch_collection_rows("VoucherType", {"name": "$Name", "parent": "$Parent", "is_deemedpositive": "$IsDeemedPositive"})


def fetch_stock_groups_live() -> list[dict]:
    return _fetch_collection_rows("StockGroup", {"name": "$Name", "parent": "$Parent"})


def fetch_stock_categories_live() -> list[dict]:
    return _fetch_collection_rows("StockCategory", {"name": "$Name", "parent": "$Parent"})


def fetch_units_live() -> list[dict]:
    return _fetch_collection_rows("Unit", {"name": "$Name", "is_simple_unit": "$IsSimpleUnit"})


def fetch_godowns_live() -> list[dict]:
    return _fetch_collection_rows("Godown", {"name": "$Name", "parent": "$Parent"})


def fetch_cost_centres_live() -> list[dict]:
    return _fetch_collection_rows("CostCentre", {"name": "$Name", "parent": "$Parent", "category": "$Category"})


def fetch_cost_categories_live() -> list[dict]:
    return _fetch_collection_rows("CostCategory", {"name": "$Name"})


def fetch_currencies_live() -> list[dict]:
    return _fetch_collection_rows("Currency", {"name": "$Name"})


def fetch_tax_units_live() -> list[dict]:
    return _fetch_collection_rows("TaxUnit", {"name": "$Name"})


def fetch_ledger_masters_live() -> list[dict]:
    """The full ledger master list (chart-of-accounts leaves) with group
    (parent) and opening balance — this is what Tally actually has in
    place of a dedicated "customer/supplier master" report (there isn't
    one as a separate Tally object type; Sundry Debtors/Sundry Creditors
    ARE ledger groups within this same collection)."""
    return _fetch_collection_rows(
        "Ledger",
        {"name": "$Name", "parent": "$Parent", "opening_balance": "$OpeningBalance",
         "closing_balance": "$ClosingBalance", "gstin": "$PartyGSTIN", "state": "$LedgerStateName"},
        timeout=45,
    )


def fetch_stock_item_masters_live() -> list[dict]:
    """Stock item master list with stock group, base unit, and opening
    qty/value. $OpeningBalance for a stock item is a compound Tally
    string (quantity + unit, e.g. "20 Kgs") — preserved verbatim, never
    split/guessed here; see normalize_stock_item_master_rows()."""
    return _fetch_collection_rows(
        "StockItem",
        {"name": "$Name", "parent": "$Parent", "base_units": "$BaseUnits",
         "opening_balance": "$OpeningBalance", "opening_value": "$OpeningValue",
         "gst_hsn_code": "$HSNCode"},
        timeout=30,
    )


def fetch_stock_item_current_balances_live() -> list[dict]:
    """Item-level CURRENT (as-of-today) quantity and valuation — never
    inferred from opening balances; these are Tally's own native,
    live-computed $ClosingBalance/$ClosingValue/$ClosingRate fields on
    the SAME StockItem object fetch_stock_item_masters_live() already
    reads, just different fields. $ClosingBalance is compound text
    (quantity + unit, e.g. "20 Kgs") like $OpeningBalance — preserved
    verbatim; no numeric value is invented if Tally itself has none for
    an item. This is distinct from fetch_stock_live()'s "Stock Summary"
    report (which this TallyPrime version summarizes by STOCK GROUP, not
    item — see that function's own docstring).

    Stock-vs-Tally Reconciliation phase — also includes $Category and
    $CostingMethod.

    CORRECTNESS WARNING (confirmed live, 2026-12-02 — read before using
    $ClosingBalance/$ClosingValue/$ClosingRate from this function for
    anything that must match Tally): this object-level field was
    DISPROVEN against real data — it returned "5.00 KGS" for "OMEGA 65
    5KG" while Tally's own Stock Summary screen, checked directly by the
    owner at the same moment, showed "185.00 KGS" (and the SAME wrong
    reading persisted across repeated calls — not a one-off blip). The
    likely cause: this reads an internally cached "quick" aggregate on
    the StockItem object, which can go stale, vs. fetch_stock_summary_item_level_live()
    (same module), which does a live report recomputation every call and
    matched Tally's UI exactly across 4 independently-checked items.
    $Category/$CostingMethod (master attributes, not balances) are NOT
    implicated by this finding and remain fine to read from here.
    agent_core.stock_intelligence.tally_stock_reconciliation now uses
    fetch_stock_summary_item_level_live() for every quantity/value
    figure — this function's balance fields are kept only for callers
    that don't need exactness (e.g. a quick existence/presence check)."""
    return _fetch_collection_rows(
        "StockItem",
        {"name": "$Name", "parent": "$Parent", "category": "$Category", "base_units": "$BaseUnits",
         "closing_balance": "$ClosingBalance", "closing_value": "$ClosingValue",
         "closing_rate": "$ClosingRate", "costing_method": "$CostingMethod"},
        timeout=30,
    )


def fetch_stock_item_balances_as_of(as_on_date: str, item_names: list[str] | None = None) -> list[dict]:
    """Same StockItem object fields as fetch_stock_item_current_balances_live(),
    scoped to a historical `as_on_date` (YYYYMMDD) via <SVFROMDATE>/
    <SVTODATE> (both required — SVTODATE alone was confirmed live to
    silently return today's figure unchanged for a date near "now").

    RELIABILITY WARNING (confirmed live, Stock-vs-Tally Reconciliation
    phase, 2026-12-02): for a date in the recent past (days to a few
    weeks before Tally's own last-entry date), THIS SAME QUERY — same
    date, same item, no code change — returned different, each
    internally-consistent-for-its-own-session answers across separate
    test runs (185.00 KGS, then later 145.00 KGS, then 185.00 KGS again
    after a Tally restart), for "OMEGA 65 5KG" at "as of 2026-11-24".
    One of those readings was independently proven wrong: it equaled the
    *current* (2026-12-01) closing even though a real intervening Sales
    voucher existed, which is arithmetically impossible if that reading
    were a correct historical snapshot. A date well in the past (months,
    not days/weeks, before the last entry) read consistently every time
    this session — the instability is specific to dates close to "now".

    Because of this, agent_core.stock_intelligence.tally_stock_reconciliation
    deliberately does NOT call this function for its production path —
    it uses fetch_stock_summary_item_level_live() (a Stock Summary
    REPORT fetch, not this StockItem OBJECT fetch) for both opening and
    closing instead, which was independently proven correct against 4
    real items read directly off Tally's own UI, including at a
    historical SVTODATE. This function is kept as a documented-risky
    primitive (useful for sanity-spot-checking a single item/date by
    hand, or once this instability is root-caused) — any future caller
    MUST treat its result as unverified until cross-checked, never as
    ground truth on its own. `item_names`, when given, scopes the
    request to exactly those items; None fetches every stock item."""
    return _fetch_collection_rows(
        "StockItem",
        {"name": "$Name", "parent": "$Parent", "category": "$Category", "base_units": "$BaseUnits",
         "closing_balance": "$ClosingBalance", "closing_value": "$ClosingValue",
         "closing_rate": "$ClosingRate", "costing_method": "$CostingMethod"},
        timeout=30, as_on_date=as_on_date, name_filter_exact=item_names,
    )


# ════════════════════════════════════════════════════════════
# SALES REGISTER (LIVE)
# ════════════════════════════════════════════════════════════

def _build_sales_register_xml(from_date: str, to_date: str) -> str:
    """The exact Sales Voucher Register request XML fetch_sales_live()
    sends — extracted verbatim (same REPORTNAME/STATICVARIABLES/
    VOUCHERTYPENAME, same f-string) so a diagnostic capture path can
    reuse the real production request instead of a hand-copied
    approximation of it. Pure string-building only; sends nothing and
    has no side effect."""
    return f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Voucher Register</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>{from_date}</SVFROMDATE>
          <SVTODATE>{to_date}</SVTODATE>
          <VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""


def _clamp_vouchers_to_date_range(df: pd.DataFrame, from_date: str, to_date: str) -> pd.DataFrame:
    """Defensive client-side date clamp — MASTER TASK v3, date-range fix.

    Confirmed live: TallyPrime's own "Voucher Register" report does NOT
    reliably honor SVFROMDATE/SVTODATE for every requested window in
    this environment. Tested a run of single-month windows across 2024
    for the Sales register: May/July/August 2024 were each correctly
    bounded to their own month, but June 2024 alone (`20240601`-
    `20240630`) came back with 705 rows spanning through 2025-07-15 —
    SVTODATE silently not applied for that one specific request, while
    every other tested window worked. Reproduced twice, not a one-off
    timing glitch. No pattern found (it isn't "from == books-start",
    isn't response size, isn't request order) — this is Tally's own
    report engine, not something fixable from this side.

    Rather than trust Tally's own filtering, every voucher fetch now
    clamps its own ALREADY-PARSED result to the exact [from_date,
    to_date] window it asked for. This can only ever DROP a row Tally
    incorrectly included — it can never recover a row Tally incorrectly
    omitted (a silent-under-return is a separate, structurally
    undetectable failure mode this clamp cannot fix); but an
    over-return, which is what was actually observed, is now always
    caught here regardless of which window triggers it next."""
    if df.empty:
        return df
    start = datetime.strptime(from_date, "%Y%m%d")
    end = datetime.strptime(to_date, "%Y%m%d")
    return df[(df["date"] >= start) & (df["date"] <= end)].reset_index(drop=True)


def fetch_sales_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    """
    Fetch Sales Register directly from running Tally.
    from_date / to_date format: YYYYMMDD
    """
    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")

    xml = _build_sales_register_xml(from_date, to_date)

    try:
        resp = _post(xml, timeout=90)
        return _clamp_vouchers_to_date_range(_parse_vouchers(resp, vtype="Sales"), from_date, to_date)
    except Exception as e:
        print(f"Sales fetch error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# PURCHASE REGISTER (LIVE)
# ════════════════════════════════════════════════════════════

def fetch_purchases_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")

    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Voucher Register</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>{from_date}</SVFROMDATE>
          <SVTODATE>{to_date}</SVTODATE>
          <VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""

    try:
        resp = _post(xml, timeout=90)
        return _clamp_vouchers_to_date_range(_parse_vouchers(resp, vtype="Purchase"), from_date, to_date)
    except Exception as e:
        print(f"Purchase fetch error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# RECEIPTS / PAYMENTS / JOURNAL / CONTRA / RETURNS (LIVE)
# Tally AI Agent phase — reuses the exact same "Voucher Register" +
# VOUCHERTYPENAME request _parse_vouchers already parses for Sales/
# Purchase above; only the voucher type name changes. Credit Note /
# Debit Note are Tally's own built-in voucher type names for sales
# returns / purchase returns respectively (not invented here).
# ════════════════════════════════════════════════════════════

def _fetch_voucher_type_live(voucher_type_name: str, result_vtype: str, from_date: str, to_date: str | None) -> pd.DataFrame:
    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")
    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Voucher Register</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>{from_date}</SVFROMDATE>
          <SVTODATE>{to_date}</SVTODATE>
          <VOUCHERTYPENAME>{voucher_type_name}</VOUCHERTYPENAME>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
    try:
        resp = _post(xml, timeout=90)
        return _clamp_vouchers_to_date_range(_parse_vouchers(resp, vtype=result_vtype), from_date, to_date)
    except Exception as e:
        print(f"{result_vtype} fetch error: {e}")
        return pd.DataFrame()


def fetch_receipts_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    return _fetch_voucher_type_live("Receipt", "Receipt", from_date, to_date)


def fetch_payments_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    return _fetch_voucher_type_live("Payment", "Payment", from_date, to_date)


def fetch_journal_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    return _fetch_voucher_type_live("Journal", "Journal", from_date, to_date)


def fetch_contra_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    return _fetch_voucher_type_live("Contra", "Contra", from_date, to_date)


def fetch_sales_returns_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    """Tally's built-in voucher type for a sales return is "Credit Note" —
    not a separate "Sales Return" type unless a company has explicitly
    renamed/added one, which this connector cannot assume."""
    return _fetch_voucher_type_live("Credit Note", "Sales Return", from_date, to_date)


def fetch_purchase_returns_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    """Tally's built-in voucher type for a purchase return is "Debit Note"."""
    return _fetch_voucher_type_live("Debit Note", "Purchase Return", from_date, to_date)


# ════════════════════════════════════════════════════════════
# STOCK SUMMARY (LIVE)
# ════════════════════════════════════════════════════════════

def fetch_stock_live(as_on_date: str = None) -> pd.DataFrame:
    if as_on_date is None:
        as_on_date = datetime.now().strftime("%Y%m%d")

    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Stock Summary</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVTODATE>{as_on_date}</SVTODATE>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""

    try:
        resp = _post(xml, timeout=90)
        return _parse_stock(resp)
    except Exception as e:
        print(f"Stock fetch error: {e}")
        return pd.DataFrame()


def fetch_stock_summary_item_level_live(from_date: str, to_date: str) -> list[dict]:
    """Stock-vs-Tally Reconciliation phase. The SAME "Stock Summary"
    REPORTNAME fetch_stock_live() already uses, but with <EXPLODEFLAG>Yes</EXPLODEFLAG>
    added — confirmed live this phase: without it, this report is
    Stock-GROUP-level only (fetch_stock_live()'s own long-standing
    docstring); with it, every individual stock item appears too.

    THIS is the one Stock Summary figure proven, live, to exactly match
    Tally's own UI (cross-checked against 4 real items the owner read
    directly off Tally's Stock Summary screen: "OMEGA 65 5KG" 185.00
    KGS/Rs 5,52,490.60, "OMEGA 64 5KG" 5.00 KGS, "OMEGA 38 5KG" 5.00 KGS,
    "OMEGA 612-30 (2O LTR)" 480.00 LIT — all matched exactly, including
    at a historical SVTODATE). Use THIS for any closing/opening figure
    that must match Tally exactly — never the StockItem object's own
    $ClosingBalance field (fetch_stock_item_current_balances_live() /
    fetch_stock_item_balances_as_of()), which was independently proven
    WRONG against this same real data (returned a stale, months-old
    figure for "OMEGA 65 5KG" while this report was correct) — see
    those two functions' own docstrings for the full incident.

    Only a closing qty/value/rate is available per item from this report
    shape (no opening/inward/outward columns exist in it, exploded or
    not) — call this twice, once per date boundary, for an opening vs
    closing comparison; inward/outward still come from real voucher
    data (fetch_voucher_register_detail_live()).

    Returns one dict per row, INCLUDING stock-group header rows (blank
    `quantity_display`) interleaved with real item rows — callers must
    filter using agent_core.stock_intelligence.tally_stock_reconciliation's
    own is-this-a-real-item logic (a header row's name is also always an
    exact match against fetch_stock_groups_live()'s own real names), not
    assume every row here is an item."""
    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Stock Summary</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>{from_date}</SVFROMDATE>
          <SVTODATE>{to_date}</SVTODATE>
          <EXPLODEFLAG>Yes</EXPLODEFLAG>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
    resp = _post(xml, timeout=90)
    return _parse_stock_item_level(resp)


def _parse_stock_item_level(xml_text: str) -> list[dict]:
    """Same DSPACCNAME/DSPSTKINFO/DSPSTKCL shape _parse_stock() already
    parses (see that function's own docstring for the real, confirmed
    quirks: compound "qty + unit" text, "(-)" for negative, blank
    rate/amount meaning 0 — all preserved here identically), just kept
    as a plain list[dict] (never a DataFrame) and never filtered to
    stock-group rows only — fetch_stock_summary_item_level_live()'s own
    docstring explains why both header and item rows are returned."""
    root = ET.fromstring(xml_text)
    rows: list[dict] = []
    pending_name = None
    for child in root:
        if child.tag == "DSPACCNAME":
            disp = child.find("DSPDISPNAME")
            pending_name = (disp.text or "").strip() if disp is not None and disp.text else None
        elif child.tag == "DSPSTKINFO" and pending_name:
            cl = child.find("DSPSTKCL")
            if cl is not None:
                qty_display = (cl.findtext("DSPCLQTY") or "").strip()
                qty_num_match = re.search(r"\d[\d.]*", qty_display)
                qty = float(qty_num_match.group()) if qty_num_match else 0.0
                if qty and ("(-)" in qty_display or qty_display.startswith("-")):
                    qty = -qty
                rate = _safe_float(cl.findtext("DSPCLRATE") or "0")
                value = _safe_float(cl.findtext("DSPCLAMTA") or "0")
                if pending_name not in ("", "Total"):
                    rows.append({
                        "name": pending_name, "closing_qty": qty, "quantity_display": qty_display,
                        "closing_rate": rate, "closing_value": abs(value),
                    })
            pending_name = None
    return rows


# ════════════════════════════════════════════════════════════
# STOCK MOVEMENT ANALYSIS (LIVE) — Phase B, Tally Full Accuracy, 2026-12-05.
# ════════════════════════════════════════════════════════════

def fetch_stock_movement_analysis_live(from_date: str, to_date: str) -> list[dict]:
    """Tally's own "Movement Analysis" report — confirmed live this
    phase to expose real per-item Inward/Outward qty+value for a date
    range directly from Tally (<STKMIN>/<STKMOUT> tags), something
    fetch_stock_summary_item_level_live()'s own "Stock Summary" report
    does NOT have (re-confirmed: no opening/inward/outward tag exists
    there, exploded or not — see that function's docstring). This is
    the authoritative alternative to deriving inward/outward by summing
    individual Purchase/Sales/Credit Note/Debit Note/Stock Journal
    vouchers (agent_core.stock_intelligence.tally_stock_reconciliation.
    fetch_item_movement()) — reads Tally's own computed movement
    directly instead of re-deriving it, the same "trust Tally's own
    report" principle already applied to Stock Summary itself.

    EXPLODEFLAG=Yes gives item-level rows (confirmed; without it this
    report is stock-group-level only, same behavior as Stock Summary).
    No opening/closing in this report's own output — call
    fetch_stock_summary_item_level_live() for those, same as before."""
    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Movement Analysis</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>{from_date}</SVFROMDATE>
          <SVTODATE>{to_date}</SVTODATE>
          <EXPLODEFLAG>Yes</EXPLODEFLAG>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
    resp = _post(xml, timeout=90)
    return _parse_stock_movement_analysis(resp)


def _parse_stock_movement_analysis(xml_text: str) -> list[dict]:
    """<DSPACCNAME><DSPDISPNAME> (item name) followed by <STKANALINFO>
    with <STKMIN> (inward: STKINQTY/STKINCOST/STKINVALUE) and <STKMOUT>
    (outward: STKOUTQTY/STKOUTPRICE/STKOUTVALUE) — confirmed live this
    shape (qty fields are "N.NN UNIT" compound text like Stock Summary's
    own DSPCLQTY, STKINVALUE is confirmed negative in Tally's own sign
    convention for an inward value — abs()'d here same as closing_value
    elsewhere in this module; outward value is already positive).
    Header/group rows (blank qty fields) contribute nothing — same
    "real item" ambiguity _parse_stock_item_level() already documents,
    left to the caller to cross-reference against real item/group names
    exactly as that function's own docstring instructs."""
    root = ET.fromstring(xml_text)
    rows: list[dict] = []
    pending_name = None
    for child in root:
        if child.tag == "DSPACCNAME":
            disp = child.find("DSPDISPNAME")
            pending_name = (disp.text or "").strip() if disp is not None and disp.text else None
        elif child.tag == "STKANALINFO" and pending_name:
            stkmin = child.find("STKMIN")
            stkmout = child.find("STKMOUT")

            def _qty(display: str) -> float:
                match = re.search(r"\d[\d.]*", display)
                val = float(match.group()) if match else 0.0
                return -val if val and ("(-)" in display or display.startswith("-")) else val

            in_qty_display = (stkmin.findtext("STKINQTY") or "").strip() if stkmin is not None else ""
            out_qty_display = (stkmout.findtext("STKOUTQTY") or "").strip() if stkmout is not None else ""
            in_value = abs(_safe_float(stkmin.findtext("STKINVALUE") or "0")) if stkmin is not None else 0.0
            out_value = abs(_safe_float(stkmout.findtext("STKOUTVALUE") or "0")) if stkmout is not None else 0.0

            if pending_name not in ("", "Total"):
                rows.append({
                    "name": pending_name,
                    "inward_qty": _qty(in_qty_display), "inward_value": in_value,
                    "outward_qty": _qty(out_qty_display), "outward_value": out_value,
                })
            pending_name = None
    return rows


# ════════════════════════════════════════════════════════════
# OUTSTANDING BILLS (LIVE)
# ════════════════════════════════════════════════════════════

def fetch_outstanding_live(as_on_date: str = None) -> pd.DataFrame:
    if as_on_date is None:
        as_on_date = datetime.now().strftime("%Y%m%d")

    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Bills Receivable</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVTODATE>{as_on_date}</SVTODATE>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""

    try:
        resp = _post(xml, timeout=90)
        return _parse_outstanding(resp)
    except Exception as e:
        print(f"Outstanding fetch error: {e}")
        return pd.DataFrame()


# Phase B, Tally Full Accuracy (2026-12-05) — Tally's own "Bills Payable"
# report (Sundry Creditors, the mirror of "Bills Receivable" above) was
# never tried by this connector before; confirmed live it works via the
# IDENTICAL request shape and the same _parse_outstanding() parser (228
# real bills, Rs 88,58,383.32, ageing included) — no new TDL/F12 config
# needed. A prior pass (2026-12-02 audit) concluded payables had "no
# Bills Payable entity ingested from Tally at all," which was accurate
# for what existed then, not a statement that Tally can't provide it.
def fetch_payables_live(as_on_date: str = None) -> pd.DataFrame:
    if as_on_date is None:
        as_on_date = datetime.now().strftime("%Y%m%d")

    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Bills Payable</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVTODATE>{as_on_date}</SVTODATE>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""

    try:
        resp = _post(xml, timeout=90)
        return _parse_outstanding(resp)
    except Exception as e:
        print(f"Payables fetch error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# RICH VOUCHER DETAIL (LIVE) — Complete TallyPrime Data Extraction phase.
#
# fetch_sales_live()/fetch_purchases_live()/_fetch_voucher_type_live()
# above and their _parse_vouchers() parser deliberately keep only
# date/voucher_no/party/vch_type/amount — a per-voucher SUMMARY, already
# relied on by agent_core/tally_history/{ingestion,purchase_history,
# outstanding_rollup}.py and left completely unchanged by this section.
#
# This section is ADDITIVE: the SAME "Voucher Register" EXPORTDATA
# request (same REPORTNAME, same STATICVARIABLES — no new Tally report,
# no competing fetch mechanism), but a richer parser that preserves what
# the summary throws away — every ledger line (including tax lines),
# every inventory line (product, qty, unit, rate, amount), narration,
# and reference number/date — per the "preserve line-level allocations"
# requirement. Still strictly read-only: identical TALLYREQUEST/REPORTNAME
# as the proven summary fetchers, nothing added that could write.
# ════════════════════════════════════════════════════════════

def fetch_voucher_register_detail_live(voucher_type_name: str, from_date: str, to_date: str | None = None, timeout: int = 120) -> list[dict]:
    """Same Voucher Register XML request as fetch_sales_live() etc. (just
    a different VOUCHERTYPENAME), parsed by _parse_voucher_details()
    instead of _parse_vouchers() — full line-level detail, never a
    DataFrame (a nested ledger/inventory line list does not flatten into
    one row per voucher without losing data)."""
    if to_date is None:
        to_date = datetime.now().strftime("%Y%m%d")
    xml = f"""<ENVELOPE>
  <HEADER>
    <TALLYREQUEST>Export Data</TALLYREQUEST>
  </HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>Voucher Register</REPORTNAME>
        <STATICVARIABLES>
          <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
          <SVFROMDATE>{from_date}</SVFROMDATE>
          <SVTODATE>{to_date}</SVTODATE>
          <VOUCHERTYPENAME>{voucher_type_name}</VOUCHERTYPENAME>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
    resp = _post(xml, timeout=timeout)
    return _clamp_detail_rows_to_date_range(_parse_voucher_details(resp, vtype=voucher_type_name), from_date, to_date)


def _clamp_detail_rows_to_date_range(rows: list[dict], from_date: str, to_date: str) -> list[dict]:
    """Same defensive clamp as _clamp_vouchers_to_date_range() above, for
    this function's list[dict] shape — date is still the raw YYYYMMDD
    text at this point (normalize_voucher_detail_rows() converts it to
    ISO only afterward), so a plain string comparison is correct and
    exact for same-length zero-padded dates. A row with no date at all
    is kept — same policy _parse_voucher_details() itself already
    applies (missing is never treated as out-of-range)."""
    return [r for r in rows if not r.get("date") or (from_date <= r["date"] <= to_date)]


def _parse_voucher_details(xml_text: str, vtype: str) -> list[dict]:
    """Full line-level parse of a Voucher Register response. Never drops
    a voucher for having a zero/negative amount (unlike _parse_vouchers()
    above) — a detail record's purpose IS to preserve everything, so the
    only rows skipped are ones with neither a voucher number nor a date
    at all (not a real voucher). Never invents a field: a tag Tally
    didn't populate stays None, never 0 or ""."""
    root = ET.fromstring(xml_text)
    rows: list[dict] = []
    for voucher in root.iter("VOUCHER"):
        vdate = voucher.findtext("DATE") or None
        vno = voucher.findtext("VOUCHERNUMBER") or None
        if not vdate and not vno:
            continue

        ledger_entries = []
        # Same dual-tag fix as _parse_vouchers() (confirmed live this
        # phase): some vouchers of the SAME voucher type use the legacy
        # <ALLLEDGERENTRIES.LIST> tag instead of <LEDGERENTRIES.LIST> —
        # not purely a per-voucher-TYPE split (a few real Purchase
        # vouchers were found using the legacy tag too) — so both are
        # always checked, never assumed mutually exclusive by type.
        ledger_entry_elements = list(voucher.iter("LEDGERENTRIES.LIST")) or list(voucher.iter("ALLLEDGERENTRIES.LIST"))
        for entry in ledger_entry_elements:
            amt_txt = entry.findtext("AMOUNT")
            try:
                amt = float(amt_txt) if amt_txt is not None else None
            except (ValueError, TypeError):
                amt = None
            ledger_entries.append({
                "ledger_name": entry.findtext("LEDGERNAME"),
                "amount": amt,
                "is_party_ledger": entry.findtext("ISPARTYLEDGER"),
            })

        def _num(item, tag):
            txt = item.findtext(tag)
            if txt is None:
                return None
            try:
                return float(str(txt).split()[0])  # Tally renders "100.00 KGS" — numeric part only here; raw text kept separately
            except (ValueError, IndexError):
                return None

        def _entry(item, direction):
            amt_txt = item.findtext("AMOUNT")
            return {
                "stock_item_name": item.findtext("STOCKITEMNAME"),
                "actual_qty_display": item.findtext("ACTUALQTY"),  # raw, unit preserved verbatim
                "actual_qty": _num(item, "ACTUALQTY"),
                "billed_qty_display": item.findtext("BILLEDQTY"),
                "rate_display": item.findtext("RATE"),
                "amount": float(amt_txt) if amt_txt else None,
                # None for the standard tag below — direction there is
                # implied by the voucher TYPE (Purchase=in, Sales=out,
                # ...), decided by the caller, not per-line. "in"/"out"
                # only for Stock Journal's own two separate lists.
                "direction": direction,
            }

        inventory_entries = [_entry(item, None) for item in voucher.iter("ALLINVENTORYENTRIES.LIST")]
        # Stock Journal (confirmed live, Stock-vs-Tally Reconciliation
        # phase: real vouchers, e.g. an assembly consuming two components
        # into one finished item) does NOT use ALLINVENTORYENTRIES.LIST
        # at all — it has two separate, differently-named lists for the
        # receiving side and the consuming side. Missing this entirely
        # would silently return inventory_entries=[] for a voucher type
        # that genuinely moves real stock.
        inventory_entries += [_entry(item, "in") for item in voucher.iter("INVENTORYENTRIESIN.LIST")]
        inventory_entries += [_entry(item, "out") for item in voucher.iter("INVENTORYENTRIESOUT.LIST")]

        rows.append({
            "date": vdate,
            "voucher_no": vno,
            "vch_type": vtype,
            "party": voucher.findtext("PARTYLEDGERNAME") or None,
            "party_gstin": voucher.findtext("PARTYGSTIN") or None,
            "reference": voucher.findtext("REFERENCE") or None,
            "reference_date": voucher.findtext("REFERENCEDATE") or None,
            "narration": voucher.findtext("NARRATION") or None,
            "place_of_supply": voucher.findtext("PLACEOFSUPPLY") or None,
            "is_cancelled": voucher.findtext("ISCANCELLED"),
            "is_deleted": voucher.findtext("ISDELETED"),
            "is_optional": voucher.findtext("ISOPTIONAL"),
            "ledger_entries": ledger_entries,
            "inventory_entries": inventory_entries,
        })
    return rows


# ════════════════════════════════════════════════════════════
# XML PARSERS
# ════════════════════════════════════════════════════════════

def _parse_vouchers(xml_text: str, vtype: str) -> pd.DataFrame:
    """Parse Tally voucher XML into DataFrame.

    Fix (confirmed live, Complete TallyPrime Data Extraction phase): this
    TallyPrime version's Voucher Register export uses <LEDGERENTRIES.LIST>
    for each voucher's ledger lines, not <ALLLEDGERENTRIES.LIST> (the tag
    this function previously looked for) — confirmed by direct inspection
    of a real voucher's child-tag list. The old tag name was never once
    present in a real response in this environment, so `amount` was
    always 0.0 and every real voucher was silently dropped by the
    `amount == 0` filter below — fetch_sales_live()/fetch_purchases_live()
    etc. have returned an empty DataFrame against every real Tally
    connection so far, not because of connectivity, but this.

    Also fixed: `amount` previously summed every ledger line's absolute
    value and divided by 2, assuming exactly one debit + one matching
    credit line. A real GST sales voucher has 3+ lines (the party line,
    one or more tax lines, a rounding line) — summing all of them and
    halving is not the voucher's real value. The correct, simple value is
    the PARTY ledger's own line amount (ISPARTYLEDGER=Yes) — confirmed
    against a real voucher (party line -588861.00 vs. the voucher's real
    total of ~588,861). Falls back to the old sum/2 heuristic only if no
    party-ledger line is found, so a response shaped unlike the real one
    confirmed this phase still yields a number rather than silently 0.

    Second fix (confirmed live, Complete TallyPrime Data Extraction
    phase, follow-up investigation): <LEDGERENTRIES.LIST> is NOT
    universal across voucher types in this same TallyPrime version —
    Sales/Purchase (invoice-style, GST/inventory-aware) vouchers use it,
    but Receipt/Payment/Journal/Contra (plain accounting vouchers) use
    the OLD <ALLLEDGERENTRIES.LIST> tag instead — confirmed by direct
    inspection of a real Receipt voucher, which had zero
    <LEDGERENTRIES.LIST> elements but a real <ALLLEDGERENTRIES.LIST> one.
    This is why those four voucher types were still returning empty even
    after the LEDGERENTRIES.LIST fix above — real vouchers exist (803
    Receipt / 1,769 Payment / 1,481 Journal / 86 Contra confirmed live
    for just one date range) but every one of them was silently dropped.
    Both tag names are now checked; whichever is actually present on a
    given voucher is used — never both counted together."""
    try:
        root   = ET.fromstring(xml_text)
        rows   = []
        for voucher in root.iter("VOUCHER"):
            vdate  = voucher.findtext("DATE", "")
            vno    = voucher.findtext("VOUCHERNUMBER", "")
            # `or ""` so a present-but-empty <PARTYLEDGERNAME> is an empty
            # string like an absent one -- party is now optional, so this
            # value is used rather than being a drop condition.
            party  = voucher.findtext("PARTYLEDGERNAME", "") or ""
            amount = 0.0
            party_line_amount = None
            fallback_sum = 0.0
            ledger_line_entries = list(voucher.iter("LEDGERENTRIES.LIST")) or list(voucher.iter("ALLLEDGERENTRIES.LIST"))
            for entry in ledger_line_entries:
                amt_txt = entry.findtext("AMOUNT", "0")
                try:
                    amt_val = abs(float(amt_txt))
                except (ValueError, TypeError):
                    continue
                fallback_sum += amt_val
                if entry.findtext("ISPARTYLEDGER", "No") == "Yes" and party_line_amount is None:
                    party_line_amount = amt_val
            amount = party_line_amount if party_line_amount is not None else (fallback_sum / 2)

            # Real bug, measured live 2026-12-09: this used to be
            # `if not party or amount == 0`, which silently DROPPED every
            # voucher with no <PARTYLEDGERNAME>.
            #
            # That condition is correct for the invoice-style types this
            # parser was originally written for (Sales/Purchase always
            # name a party), and it was never revisited when
            # Receipt/Payment/Journal/Contra were routed through the same
            # parser. A Journal is typically ledger-to-ledger with no
            # party at all, so most of them vanished:
            #
            #   Tally FY2026-27 Journal vouchers  : 785
            #   present in the historical store   : 256   (-529, 67% lost)
            #
            # Narrowed window for the same period: Tally has 7 journals
            # over 1-5 Dec 2026, fetch_journal_live() returned 1 -- the
            # only one with a party (Airtel). It is also why the store's
            # journal max_date read 2026-12-01 while Tally's was
            # 2026-12-03: both of the 3-Dec journals are party-less.
            #
            # Dropping a real voucher is never better than recording it
            # with an empty party, so the party requirement is gone. Live
            # impact on the types that DO name a party is nil-to-trivial:
            # Purchase 34 detail rows / 34 parsed (0 dropped), Sales 430 /
            # 429 (1), Contra 71 / 71 (0, already exact against the
            # store) -- so revenue figures do not move materially, while
            # Journal stops losing two thirds of its vouchers.
            #
            # The amount == 0 guard is deliberately KEPT: a summary-level
            # register row with no monetary amount carries nothing this
            # shape can represent, and _parse_voucher_details() (the
            # line-level parser) already preserves those in full.
            if amount == 0:
                continue

            try:
                dt = datetime.strptime(vdate, "%Y%m%d") if vdate else None
            except:
                dt = None

            rows.append({
                "date":       dt,
                "voucher_no": vno,
                "party":      party.strip(),
                "vch_type":   vtype,
                "amount":     amount,
            })

        df = pd.DataFrame(rows)
        if not df.empty:
            df = df[df["amount"] > 0]
            df.reset_index(drop=True, inplace=True)
        return df
    except Exception as e:
        print(f"Voucher parse error: {e}")
        return pd.DataFrame()


def _parse_stock(xml_text: str) -> pd.DataFrame:
    """Parse Tally stock summary XML.

    Fix (confirmed live, Complete TallyPrime Data Extraction phase): this
    TallyPrime version's Stock Summary export has NEITHER the
    <DSPSTOCKITEM> wrapper nor the <DSPSINAME>/<DSPSICLQTY>/<DSPSICRATE>/
    <DSPSICLVAL> field names this function previously looked for — so it
    always returned an empty DataFrame against this real company,
    regardless of date. The real shape (confirmed by direct inspection):
    flat, UNWRAPPED sibling pairs directly under <ENVELOPE> —
    <DSPACCNAME><DSPDISPNAME>name</DSPDISPNAME></DSPACCNAME> immediately
    followed by <DSPSTKINFO><DSPSTKCL><DSPCLQTY>/<DSPCLRATE>/<DSPCLAMTA>
    </DSPSTKCL></DSPSTKINFO> for the same row — one DSPACCNAME/DSPSTKINFO
    pair per row, grouped by STOCK GROUP by default (not stock item),
    e.g. "CTRL", "MAGNA", "OMEGA" — not by individual stock-item name.
    <DSPCLQTY> is also compound text with a unit ("-1 NUMBER"), like the
    stock_item_master's own $OpeningBalance — the raw text is preserved
    verbatim; only a best-effort leading number is parsed numerically.
    Rate/amount can be blank for a row that only has a quantity (or vice
    versa) — a blank is 0.0, never a parse failure."""
    try:
        root = ET.fromstring(xml_text)
        rows = []
        pending_name = None
        for child in root:
            if child.tag == "DSPACCNAME":
                disp = child.find("DSPDISPNAME")
                pending_name = (disp.text or "").strip() if disp is not None and disp.text else None
            elif child.tag == "DSPSTKINFO" and pending_name:
                cl = child.find("DSPSTKCL")
                if cl is not None:
                    qty_display = (cl.findtext("DSPCLQTY") or "").strip()
                    qty_num_match = re.search(r"\d[\d.]*", qty_display)
                    qty = float(qty_num_match.group()) if qty_num_match else 0.0
                    if qty and ("(-)" in qty_display or qty_display.startswith("-")):
                        qty = -qty
                    rate = _safe_float(cl.findtext("DSPCLRATE") or "0")
                    value = _safe_float(cl.findtext("DSPCLAMTA") or "0")
                    if pending_name not in ("", "Total"):
                        rows.append({
                            "product": pending_name, "quantity": qty, "quantity_display": qty_display,
                            "rate": rate, "value": abs(value),
                        })
                pending_name = None
        return pd.DataFrame(rows)
    except Exception as e:
        print(f"Stock parse error: {e}")
        return pd.DataFrame()


def _parse_outstanding(xml_text: str) -> pd.DataFrame:
    """Parse Tally outstanding bills XML.

    MASTER TASK v3, Part 2 — real, confirmed bug fix. The original tag
    names here (DSPBILLSREC/DSPBRPARTY/DSPBRREF/DSPBRAMOUNT/DSPBRDUE,
    DSPBRDUE parsed as "%Y%m%d") are a DIFFERENT, older Tally XML schema
    than what this environment's real, live TallyPrime instance actually
    returns for the "Bills Receivable" report — confirmed by capturing
    and reading the genuine raw response: zero DSPBILLSREC elements
    anywhere in it (hence every call silently returning an empty
    DataFrame, with no exception — nothing before this fix ever even
    LOGGED the real response shape, so this went completely unnoticed),
    but 84 real, correctly-structured bills present under tags this
    function was never looking for. The real shape is a FLAT, repeating
    sibling sequence directly under <ENVELOPE> — <BILLFIXED> (itself
    containing <BILLDATE>/<BILLREF>/<BILLPARTY>), immediately followed by
    three SIBLING elements (not nested inside BILLFIXED): <BILLCL> (the
    closing/pending balance, Tally's own Dr/Cr-signed convention),
    <BILLDUE> (a "D-Mon-YY" display date, e.g. "5-Oct-26" — not
    "%Y%m%d"), and <BILLOVERDUE> (Tally's OWN already-computed days-
    overdue integer, as of the report's SVTODATE — trusted directly
    rather than recomputed from today's date, since Tally itself knows
    the report's true as-of date and this process's `date.today()` could
    legitimately differ from it).

    Verified live before writing this fix: the corrected total (₹20.00L
    ... summed across all 84 real bills) is a genuine, materially
    different figure from the app's own stale Excel-based outstanding
    total — exactly the kind of real discrepancy Part 2's Data Accuracy
    Agent reconciliation is meant to surface, not something this fix
    itself should silently paper over.
    """
    try:
        root = ET.fromstring(xml_text)
        rows: list[dict] = []
        current: dict | None = None
        for child in root:
            if child.tag == "BILLFIXED":
                current = {
                    "party": (child.findtext("BILLPARTY", "") or "").strip(),
                    "ref_no": (child.findtext("BILLREF", "") or "").strip(),
                    "_bill_date_text": (child.findtext("BILLDATE", "") or "").strip(),
                }
            elif current is None:
                # A BILLCL/BILLDUE/BILLOVERDUE with no preceding BILLFIXED
                # in this response would be a genuinely malformed/
                # unexpected shape — skip it rather than guess which bill
                # it might belong to.
                continue
            elif child.tag == "BILLCL":
                current["pending"] = _safe_float(child.text or "0")
            elif child.tag == "BILLDUE":
                due_text = (child.text or "").strip()
                try:
                    current["due_date"] = datetime.strptime(due_text, "%d-%b-%y").date() if due_text else None
                except ValueError:
                    current["due_date"] = None
            elif child.tag == "BILLOVERDUE":
                try:
                    current["overdue_days"] = max(int((child.text or "0").strip()), 0)
                except ValueError:
                    current["overdue_days"] = 0
                pending = current.get("pending", 0.0)
                if current["party"] and abs(pending) > 0:
                    rows.append({
                        "party": current["party"],
                        "ref_no": current["ref_no"],
                        "pending": abs(pending),
                        "due_date": current.get("due_date"),
                        "overdue_days": current.get("overdue_days", 0),
                    })
                current = None  # this bill is complete; the next BILLFIXED starts a new one
        return pd.DataFrame(rows)
    except Exception as e:
        print(f"Outstanding parse error: {e}")
        return pd.DataFrame()


def _safe_float(txt: str) -> float:
    # MASTER TASK v3, Fix 9 (2026-11-05) — thin wrapper. tally_mcp.py's
    # own independent copy of this function also stripped spaces; this
    # one didn't (so e.g. "1 234.56" silently became 0.0 here but parsed
    # correctly there). The shared implementation uses the strictly more
    # capable behavior — never parses a value this function already
    # handled correctly any differently, only fixes that one real gap.
    from utils.tally_xml_utils import safe_float

    return safe_float(txt)


# ════════════════════════════════════════════════════════════
# FULL LIVE SYNC  (replaces Excel exports)
# ════════════════════════════════════════════════════════════

def sync_all_from_tally(from_date: str = "20220401") -> dict:
    """
    Pull all data directly from running Tally.
    Returns same structure as tally_master.load_all_tally_data()
    so it can drop-in replace the Excel-based loader.
    """
    if not is_tally_running():
        return {"error": "Tally is not running or HTTP server not enabled",
                "sales": pd.DataFrame(), "purchases": pd.DataFrame(),
                "stock": pd.DataFrame(), "outstanding": pd.DataFrame()}

    to_date = datetime.now().strftime("%Y%m%d")
    return {
        "sales":       fetch_sales_live(from_date, to_date),
        "purchases":   fetch_purchases_live(from_date, to_date),
        "stock":       fetch_stock_live(to_date),
        "outstanding": fetch_outstanding_live(to_date),
        "loaded_at":   datetime.now().strftime("%d-%b-%Y %H:%M"),
        "source":      "live_tally",
        "files": {
            "sales": True, "purchases": True, "stock": True, "outstanding": True
        }
    }


# ════════════════════════════════════════════════════════════
# TALLY SERVER SETUP INSTRUCTIONS
# ════════════════════════════════════════════════════════════

SETUP_INSTRUCTIONS = """
HOW TO ENABLE DIRECT TALLY CONNECTION
======================================

Step 1 — Enable Tally HTTP Server (one-time setup):
  1. Open TallyPrime
  2. Press F12 (Configure)
  3. Click "Advanced Configuration"
  4. Find "Enable TallyPrime Server" → Set to YES
  5. Port: 9000 (default — do not change)
  6. Press Enter / Accept

Step 2 — Keep Tally open while using the dashboard.
  The dashboard connects to Tally automatically.
  No Excel export needed anymore.

Step 3 — In the dashboard:
  Go to Tally Intelligence → AI Chat
  Click "Connect Live to Tally"
  Data loads in real-time from Tally.

Note: Tally and the dashboard must run on the same computer.
      If Tally is on a different PC, use its IP instead of localhost.
"""


if __name__ == "__main__":
    print("=== Tally Direct Connector Test ===\n")
    if is_tally_running():
        print("Tally is RUNNING")
        company = get_company_name()
        print(f"Company: {company}")

        print("\nFetching sales...")
        df_s = fetch_sales_live()
        print(f"Sales: {len(df_s)} records")
        if not df_s.empty:
            print(df_s.head(3).to_string())

        print("\nFetching stock...")
        df_st = fetch_stock_live()
        print(f"Stock: {len(df_st)} products")
    else:
        print("Tally is NOT running or HTTP server not enabled.")
        print(SETUP_INSTRUCTIONS)
