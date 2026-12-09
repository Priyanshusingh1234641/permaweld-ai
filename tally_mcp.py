"""
Permaweld Tally MCP Server
Model Context Protocol style connector for Tally.

Architecture:
  [User Query]
      ↓
  [Claude AI Agent]  (tally_agent.py)
      ↓  tool_call
  [This MCP Server]  (tally_mcp.py)
      ↓  XML over HTTP
  [Tally Port 9000]
      ↓  XML response
  [Parsed clean data]
      ↓
  [Claude synthesizes answer]

Each function here is a "tool" the AI agent can call.
"""
import sys
sys.path.insert(0, "C:\\Users\\rajpu\\Desktop\\permaweld_ai")

import re
import requests
import xml.etree.ElementTree as ET
import pandas as pd
import json
import os
from datetime import datetime, date, timedelta

CONFIG_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_config.json"
TIMEOUT     = 15


# ════════════════════════════════════════════════════════════
# CONNECTION
# ════════════════════════════════════════════════════════════

def _get_url() -> str:
    # MASTER TASK v3, Fix 9 — thin wrapper. See utils/tally_xml_utils.py's
    # own module docstring for why this and utils/tally_connector.py's
    # own _get_url() now share one implementation.
    from utils.tally_xml_utils import get_url

    return get_url()


def _post_xml(xml: str) -> str:
    """MASTER TASK v3 — company-targeting fix. The single chokepoint every
    request in this module goes through — stamped with <SVCURRENTCOMPANY>
    (root .env's TALLY_COMPANY) here, via the SAME shared helper utils/
    tally_connector.py uses, so this module never grows its own,
    independently-drifting copy of that logic (exactly the kind of
    duplication that already let the outstanding-parser schema bug exist
    twice, unnoticed, in both connector modules)."""
    from utils.tally_company import inject_current_company

    r = requests.post(
        _get_url(),
        data=inject_current_company(xml).encode("utf-8"),
        headers={"Content-Type": "text/xml"},
        timeout=TIMEOUT
    )
    r.encoding = "utf-8"
    return r.text


def _safe_float(txt) -> float:
    # MASTER TASK v3, Fix 9 — thin wrapper, see utils/tally_xml_utils.py.
    from utils.tally_xml_utils import safe_float

    return safe_float(txt)


def _fmt_date(d) -> str:
    """Convert date/string to Tally format YYYYMMDD"""
    if isinstance(d, (date, datetime)):
        return d.strftime("%Y%m%d")
    return str(d).replace("-","")


def is_connected() -> bool:
    try:
        r = requests.get(_get_url(), timeout=3)
        return r.status_code == 200
    except:
        return False


# Fix (confirmed live, Complete TallyPrime Data Extraction phase — same
# root cause and same fix as utils/tally_connector.py, a SEPARATE
# connector this file never shared code with): a real voucher's ledger
# lines can be under <LEDGERENTRIES.LIST> (Sales/Purchase-shaped
# invoices) OR the legacy <ALLLEDGERENTRIES.LIST> (Receipt/Payment/
# Journal/Contra, and a few Purchase vouchers too) — never assume only
# one. The sum-all-lines-and-halve heuristic also breaks on a real GST
# voucher (3+ lines: party, tax, rounding) — the party ledger's own line
# (ISPARTYLEDGER=Yes) is the real voucher amount; the old halved-sum is
# kept only as a fallback when no party line is present.


def _sanitize_xml(text: str) -> str:
    # MASTER TASK v3, Fix 9 (2026-11-05) — this and utils/tally_connector.
    # py's own _strip_invalid_xml_char_refs()/_strip_raw_invalid_xml_chars()
    # were the identical algorithm, independently written twice; both now
    # delegate to one shared implementation (see utils/tally_xml_utils.py).
    from utils.tally_xml_utils import sanitize_xml

    return sanitize_xml(text)


def _voucher_amount(voucher_element) -> float:
    """The real voucher amount: the party ledger's own line, from
    whichever of the two real ledger-entry tags is present on THIS
    voucher. Falls back to the old sum/2 heuristic only if no
    ISPARTYLEDGER=Yes line is found at all."""
    entries = list(voucher_element.iter("LEDGERENTRIES.LIST")) or list(voucher_element.iter("ALLLEDGERENTRIES.LIST"))
    party_line_amount = None
    fallback_sum = 0.0
    for entry in entries:
        amt = abs(_safe_float(entry.findtext("AMOUNT", "0")))
        fallback_sum += amt
        if entry.findtext("ISPARTYLEDGER", "No") == "Yes" and party_line_amount is None:
            party_line_amount = amt
    return party_line_amount if party_line_amount is not None else (fallback_sum / 2)


# ════════════════════════════════════════════════════════════
# TOOL 1 — SALES REGISTER
# ════════════════════════════════════════════════════════════

def get_sales_register(from_date: str = None, to_date: str = None,
                       party_name: str = None, limit: int | None = 50) -> dict:
    """
    Fetch Sales Register from Tally.
    Args:
        from_date: Start date (YYYY-MM-DD or YYYYMMDD). Default: financial year start.
        to_date:   End date. Default: today.
        party_name: Filter by specific party/client name (optional).
        limit:     How many RECORD rows to return (default 50, as before).
                   None returns every row. Never affects total_revenue /
                   total_invoices, which cover the whole window.
    Returns:
        dict with total_revenue, total_invoices, records list, top_clients

    REAL BUG FIX, 2026-12-08. Asked for a single day, this returned the
    WHOLE financial year. Measured live: 2026-12-01 and 2026-12-02 each
    correctly gave 0 invoices, but 2026-12-03 through 2026-12-08 each
    returned 414 invoices / Rs 8,31,91,121.63 — the full FY-to-date
    figure, reported as if it were that one day's sales.

    The cause is on Tally's side: asked for a window at or beyond the
    company's own period end, it ignores SVFROMDATE/SVTODATE and answers
    for its default period instead. This function believed it.

    Two changes. The request now sends TYPE="Date" on both variables
    (what TallyPrime documents, and what every other working caller in
    this codebase sends). More importantly the response is no longer
    trusted blindly: every voucher is checked against the window that was
    actually asked for, anything outside it is dropped, and the count of
    dropped rows is returned as `out_of_window_dropped`. That makes the
    totals correct whether or not Tally honours the range — and makes
    the disagreement visible instead of silent.
    """
    if not from_date:
        from_date = f"{datetime.now().year if datetime.now().month >= 4 else datetime.now().year-1}0401"
    if not to_date:
        to_date = datetime.now().strftime("%Y%m%d")
    from_date = _fmt_date(from_date)
    to_date   = _fmt_date(to_date)

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Voucher Register</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVFROMDATE TYPE="Date">{from_date}</SVFROMDATE>
    <SVTODATE TYPE="Date">{to_date}</SVTODATE>
    <VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp  = _post_xml(xml)
        root  = ET.fromstring(_sanitize_xml(resp))
        rows  = []
        dropped = 0
        for v in root.iter("VOUCHER"):
            vdate  = v.findtext("DATE","")
            vno    = v.findtext("VOUCHERNUMBER","")
            party  = v.findtext("PARTYLEDGERNAME","").strip()
            amount = _voucher_amount(v)
            if party and amount > 0:
                try:
                    dt = datetime.strptime(vdate, "%Y%m%d")
                except:
                    dt = None
                # Trust the window that was ASKED for, not the one Tally
                # decided to answer. See this function's own docstring:
                # beyond the company's period end Tally silently answers
                # for its default period, and the whole FY then gets
                # reported as a single day's sales. A voucher with an
                # unparseable date is kept — dropping it would hide a
                # real sale over a formatting problem.
                if dt is not None and not (from_date <= dt.strftime("%Y%m%d") <= to_date):
                    dropped += 1
                    continue
                if party_name and party_name.lower() not in party.lower():
                    continue
                rows.append({"date": dt.strftime("%d-%b-%Y") if dt else vdate,
                             "party": party, "voucher_no": vno, "amount": amount})

        total = sum(r["amount"] for r in rows)
        clients = {}
        for r in rows:
            clients[r["party"]] = clients.get(r["party"], 0) + r["amount"]
        top = sorted(clients.items(), key=lambda x: x[1], reverse=True)[:10]

        return {
            "status": "success",
            "from_date": from_date, "to_date": to_date,
            "total_revenue": total,
            "total_invoices": len(rows),
            "unique_clients": len(clients),
            "top_clients": [{"party": k, "revenue": v} for k,v in top],
            # Display cap, not a data limit — the totals above always
            # cover the whole window. Same opt-out as
            # get_outstanding_bills(): `limit=None` returns every row.
            "records": rows if limit is None else rows[:limit],
            "records_truncated": limit is not None and len(rows) > limit,
            # How many vouchers Tally returned that fall OUTSIDE the
            # window asked for. Anything above zero means Tally ignored
            # the range; the totals here have already excluded them.
            "out_of_window_dropped": dropped,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ════════════════════════════════════════════════════════════
# TOOL 2 — OUTSTANDING BILLS RECEIVABLE
# ════════════════════════════════════════════════════════════

def get_outstanding_bills(as_on_date: str = None, party_name: str = None,
                          min_overdue_days: int = 0, limit: int | None = 30) -> dict:
    """
    Fetch outstanding bills receivable from Tally.
    Args:
        as_on_date:       Date to check outstanding as on (default: today).
        party_name:       Filter by specific party (optional).
        min_overdue_days: Only show bills overdue by at least N days (default: 0 = all).
        limit:            How many bill ROWS to return (default 30, as
                          before). Pass None for every row — needed for a
                          per-customer reconciliation. Never affects
                          `total_outstanding` / `total_bills`, which are
                          always computed over the full set.
    Returns:
        dict with total_outstanding, bills list, overdue analysis
    """
    if not as_on_date:
        as_on_date = datetime.now().strftime("%Y%m%d")
    as_on_date = _fmt_date(as_on_date)

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Bills Receivable</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVTODATE>{as_on_date}</SVTODATE>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp  = _post_xml(xml)
        root  = ET.fromstring(_sanitize_xml(resp))
        rows  = []

        # Fix (Complete TallyPrime Data Extraction phase), corrected under
        # MASTER TASK v3, Part 2: this report was earlier observed to return
        # a bare <ENVELOPE></ENVELOPE> in this TallyPrime configuration, but
        # that was NOT actually "regardless of parameters" — live
        # verification during Part 2 (see the BILLFIXED/BILLCL/BILLDUE/
        # BILLOVERDUE parsing below) found 84 real bills returned for a
        # current as_on_date. A genuinely empty/no-children response is
        # still reported honestly as "unavailable" rather than a fabricated
        # zero, since "success, total_outstanding: 0" would be
        # indistinguishable from "this customer genuinely owes nothing" —
        # but this is a defensive fallback now, not the expected case.
        if len(list(root)) == 0:
            return {
                "status": "unavailable",
                "as_on_date": as_on_date,
                "message": (
                    "The 'Bills Receivable' report returned no data at all for this "
                    "request — this is NOT evidence of zero outstanding bills. Bill-wise "
                    "receivables were not accessible through this report for this call."
                ),
            }

        # MASTER TASK v3, Part 2 — real, confirmed bug fix (same underlying
        # issue independently found and fixed in utils/tally_connector.py's
        # _parse_outstanding(): this is the OTHER, duplicate Tally connector
        # module, with its own separate copy of this parsing logic that had
        # drifted onto the same wrong/legacy schema). The old DSPBILLSREC/
        # DSPBRPARTY/DSPBRREF/DSPBRAMOUNT/DSPBRDUE tags (DSPBRDUE as
        # "%Y%m%d") never match what this environment's live TallyPrime
        # instance actually returns for "Bills Receivable" — confirmed live
        # (84 real bills). The real shape is a flat, repeating sibling
        # sequence directly under <ENVELOPE>: <BILLFIXED> (containing
        # BILLDATE/BILLREF/BILLPARTY) followed by sibling <BILLCL> (signed
        # pending balance), <BILLDUE> ("D-Mon-YY", not "%Y%m%d"), and
        # <BILLOVERDUE> (Tally's own already-computed overdue-days integer,
        # trusted directly rather than recomputed from today's date).
        current = None
        for child in root:
            if child.tag == "BILLFIXED":
                current = {
                    "party": (child.findtext("BILLPARTY", "") or "").strip(),
                    "ref_no": (child.findtext("BILLREF", "") or "").strip(),
                }
            elif current is None:
                continue
            elif child.tag == "BILLCL":
                current["amount"] = abs(_safe_float(child.text or "0"))
            elif child.tag == "BILLDUE":
                due_txt = (child.text or "").strip()
                try:
                    current["due_date"] = datetime.strptime(due_txt, "%d-%b-%y").date() if due_txt else None
                except ValueError:
                    current["due_date"] = None
            elif child.tag == "BILLOVERDUE":
                try:
                    overdue = max(int((child.text or "0").strip()), 0)
                except ValueError:
                    overdue = 0

                party    = current["party"]
                ref      = current["ref_no"]
                amount   = current.get("amount", 0.0)
                due_date = current.get("due_date")
                current = None  # this bill is complete; the next BILLFIXED starts a new one

                if not party or amount == 0:
                    continue
                if party_name and party_name.lower() not in party.lower():
                    continue
                if overdue < min_overdue_days:
                    continue

                rows.append({
                    "party": party, "ref_no": ref, "amount": amount,
                    "due_date": due_date.strftime("%d-%b-%Y") if due_date else "N/A",
                    "overdue_days": overdue,
                    "risk": "Critical" if overdue > 90 else
                            "High" if overdue > 45 else
                            "Medium" if overdue > 30 else "Normal"
                })

        rows.sort(key=lambda x: x["overdue_days"], reverse=True)
        total = sum(r["amount"] for r in rows)
        critical = [r for r in rows if r["overdue_days"] > 90]
        high     = [r for r in rows if 45 < r["overdue_days"] <= 90]

        return {
            "status": "success",
            "as_on_date": as_on_date,
            "total_outstanding": total,
            "total_bills": len(rows),
            "critical_count": len(critical),
            "critical_amount": sum(r["amount"] for r in critical),
            "high_risk_count": len(high),
            # Display cap, not a data limit — `total_outstanding` and
            # `total_bills` above are always the full figures.
            #
            # 2026-12-08: made opt-out. A per-customer reconciliation
            # against Tally cannot be done through a 30-row window, and
            # comparing the app's full party list against this truncated
            # one produces 39 phantom "mismatches" that are really just
            # the rows this cap withheld. `limit=None` returns every row;
            # the default stays 30 so every existing caller is unchanged.
            "bills": rows if limit is None else rows[:limit],
            "bills_truncated": limit is not None and len(rows) > limit,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ════════════════════════════════════════════════════════════
# TOOL 3 — STOCK SUMMARY
# ════════════════════════════════════════════════════════════

def get_stock_summary(as_on_date: str = None, item_name: str = None,
                      show_zero_stock: bool = False) -> dict:
    """
    Fetch stock summary from Tally.
    Args:
        as_on_date:      As on date (default: today).
        item_name:       Search for specific item (optional).
        show_zero_stock: Include zero-quantity items (default: False).
    Returns:
        dict with total products, total value, items list
    """
    if not as_on_date:
        as_on_date = datetime.now().strftime("%Y%m%d")
    as_on_date = _fmt_date(as_on_date)

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Stock Summary</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVTODATE>{as_on_date}</SVTODATE>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp = _post_xml(xml)
        root = ET.fromstring(_sanitize_xml(resp))
        rows = []
        # Fix (confirmed live, Complete TallyPrime Data Extraction phase):
        # this TallyPrime version's Stock Summary response has NEITHER the
        # <DSPSTOCKITEM> wrapper nor the DSPSINAME/DSPSICLQTY/DSPSICRATE/
        # DSPSICLVAL field names this used to look for — it was always
        # silently returning zero rows. The real shape: flat, unwrapped
        # sibling pairs directly under <ENVELOPE> — <DSPACCNAME><DSPDISPNAME>
        # name</DSPDISPNAME></DSPACCNAME> immediately followed by
        # <DSPSTKINFO><DSPSTKCL><DSPCLQTY>/<DSPCLRATE>/<DSPCLAMTA></DSPSTKCL>
        # </DSPSTKINFO> — one pair per row, and this report is configured
        # to summarize by STOCK GROUP here (e.g. "OMEGA", "MAGNA"), not by
        # individual stock item — a real limitation of this report/
        # configuration, disclosed via "granularity" below rather than
        # silently presented as item-level.
        pending_name = None
        for child in root:
            if child.tag == "DSPACCNAME":
                disp = child.find("DSPDISPNAME")
                pending_name = (disp.text or "").strip() if disp is not None and disp.text else None
            elif child.tag == "DSPSTKINFO" and pending_name:
                cl = child.find("DSPSTKCL")
                if cl is not None:
                    qty_display = (cl.findtext("DSPCLQTY") or "").strip()
                    qty_match = re.search(r"\d[\d.]*", qty_display)
                    qty = float(qty_match.group()) if qty_match else 0.0
                    if qty and ("(-)" in qty_display or qty_display.startswith("-")):
                        qty = -qty
                    rate = _safe_float(cl.findtext("DSPCLRATE") or "0")
                    value = abs(_safe_float(cl.findtext("DSPCLAMTA") or "0"))
                    name = pending_name
                    if name not in ("", "Total") and (not item_name or item_name.lower() in name.lower()) and (show_zero_stock or qty > 0):
                        rows.append({"product": name, "quantity": qty, "quantity_display": qty_display, "rate": rate, "value": value})
                pending_name = None

        rows.sort(key=lambda x: x["value"], reverse=True)
        total_val = sum(r["value"] for r in rows)
        oos  = [r for r in rows if r["quantity"] <= 0]
        low  = [r for r in rows if 0 < r["quantity"] <= 5]

        return {
            "status": "success",
            "as_on_date": as_on_date,
            "granularity": "stock_group",  # NOT individual stock item — see comment above
            "total_products": len(rows),
            "total_stock_value": total_val,
            "out_of_stock_count": len(oos),
            "low_stock_count": len(low),
            "out_of_stock": [r["product"] for r in oos[:10]],
            "low_stock": [{"product": r["product"], "qty": r["quantity"]} for r in low[:10]],
            "top_by_value": rows[:20],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ════════════════════════════════════════════════════════════
# TOOL 4 — PURCHASE REGISTER
# ════════════════════════════════════════════════════════════

def get_purchase_register(from_date: str = None, to_date: str = None,
                          vendor_name: str = None) -> dict:
    """
    Fetch Purchase Register from Tally.
    Args:
        from_date:   Start date (default: financial year start).
        to_date:     End date (default: today).
        vendor_name: Filter by specific vendor (optional).
    Returns:
        dict with total purchases, vendors, records
    """
    if not from_date:
        yr = datetime.now().year if datetime.now().month >= 4 else datetime.now().year - 1
        from_date = f"{yr}0401"
    if not to_date:
        to_date = datetime.now().strftime("%Y%m%d")
    from_date = _fmt_date(from_date)
    to_date   = _fmt_date(to_date)

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Voucher Register</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVFROMDATE>{from_date}</SVFROMDATE>
    <SVTODATE>{to_date}</SVTODATE>
    <VOUCHERTYPENAME>Purchase</VOUCHERTYPENAME>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp  = _post_xml(xml)
        root  = ET.fromstring(_sanitize_xml(resp))
        rows  = []
        for v in root.iter("VOUCHER"):
            vdate  = v.findtext("DATE","")
            vno    = v.findtext("VOUCHERNUMBER","")
            vendor = v.findtext("PARTYLEDGERNAME","").strip()
            amount = _voucher_amount(v)
            if vendor and amount > 0:
                if vendor_name and vendor_name.lower() not in vendor.lower():
                    continue
                try:
                    dt = datetime.strptime(vdate, "%Y%m%d").strftime("%d-%b-%Y")
                except:
                    dt = vdate
                rows.append({"date": dt, "vendor": vendor,
                             "voucher_no": vno, "amount": amount})

        total   = sum(r["amount"] for r in rows)
        vendors = {}
        for r in rows:
            vendors[r["vendor"]] = vendors.get(r["vendor"], 0) + r["amount"]
        top = sorted(vendors.items(), key=lambda x: x[1], reverse=True)[:10]

        return {
            "status": "success",
            "from_date": from_date, "to_date": to_date,
            "total_purchases": total,
            "total_bills": len(rows),
            "unique_vendors": len(vendors),
            "top_vendors": [{"vendor": k, "amount": v} for k,v in top],
            "records": rows[:50],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ════════════════════════════════════════════════════════════
# TOOL 5 — LEDGER BALANCE
# ════════════════════════════════════════════════════════════

def get_ledger_balance(ledger_name: str, from_date: str = None,
                       to_date: str = None) -> dict:
    """
    Fetch balance of a specific ledger from Tally.
    Args:
        ledger_name: Name of the ledger (e.g. "Cash", "Bank", "Capital Account").
        from_date:   Period start (default: financial year start).
        to_date:     Period end (default: today).
    Returns:
        dict with opening balance, closing balance, debit/credit totals
    """
    if not from_date:
        yr = datetime.now().year if datetime.now().month >= 4 else datetime.now().year - 1
        from_date = f"{yr}0401"
    if not to_date:
        to_date = datetime.now().strftime("%Y%m%d")

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Ledger</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVFROMDATE>{_fmt_date(from_date)}</SVFROMDATE>
    <SVTODATE>{_fmt_date(to_date)}</SVTODATE>
    <LEDGERNAME>{ledger_name}</LEDGERNAME>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp = _post_xml(xml)
        root = ET.fromstring(_sanitize_xml(resp))

        # NOTE — not yet live-verified this phase (Tally was unreachable
        # when this file was audited): REPORTNAME "Ledger" and the field
        # names OPENINGBALANCE/CLOSINGBALANCE/DEBITOTAL/CREDTOTAL below
        # were never confirmed against a real response in this TallyPrime
        # version, unlike every tag name fixed elsewhere in this file this
        # phase (which WAS confirmed live). Given this version's track
        # record (List of Companies, Bills Receivable, and the old Stock
        # Summary tags all turned out wrong), treat a result here as
        # unverified until re-checked live.
        opening = _safe_float(root.findtext(".//OPENINGBALANCE","0"))
        closing = _safe_float(root.findtext(".//CLOSINGBALANCE","0"))
        debit   = _safe_float(root.findtext(".//DEBITOTAL","0"))
        credit  = _safe_float(root.findtext(".//CREDTOTAL","0"))

        return {
            "status": "success",
            "_unverified_tag_names": True,  # see NOTE above — confirm live before trusting these figures
            "ledger_name": ledger_name,
            "from_date": from_date, "to_date": to_date,
            "opening_balance": opening,
            "closing_balance": closing,
            "total_debit": debit,
            "total_credit": credit,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ════════════════════════════════════════════════════════════
# TOOL 6 — PROFIT & LOSS
# ════════════════════════════════════════════════════════════

def get_profit_loss(from_date: str = None, to_date: str = None) -> dict:
    """
    Fetch Profit & Loss statement from Tally.

    MASTER TASK v3, Fix 4 (2026-11-05) — real, confirmed schema fix. The
    previous version assumed REVENUE/EXPENSE tags that do not exist
    anywhere in this TallyPrime version's real response for REPORTNAME
    "Profit and Loss" — the exact same class of wrong-schema bug Part 2
    already fixed for "Bills Receivable" (utils/tally_connector.py::
    _parse_outstanding()). Because _safe_float()'s except-clause returns
    0.0 on a missing tag, every previous call silently returned
    "status": "success", "net_profit": 0 — a fabricated-looking zero,
    not a real figure.

    Real shape (confirmed live, company "Permaweld Private Limited
    2025-2026", two real periods): a flat, repeating sibling sequence
    directly under <ENVELOPE> — <DSPACCNAME><DSPDISPNAME>name</
    DSPDISPNAME></DSPACCNAME> immediately followed by a sibling <PLAMT>
    <PLSUBAMT>...</PLSUBAMT><BSMAINAMT>...</BSMAINAMT></PLAMT>. The
    PLSUBAMT tag is non-blank ONLY for a detail/sub-line (e.g. "Opening
    Stock", "Add: Purchase Accounts" under "Cost of Sales :") — a
    TOP-LEVEL P&L category (Sales Accounts, Cost of Sales, Indirect
    Incomes, Indirect Expenses, Tax Expenses, ...) always has a BLANK
    PLSUBAMT, with its own total in BSMAINAMT. A category's BSMAINAMT
    being blank is a real, Tally-reported ZERO for that category this
    period (confirmed: "Tax Expenses" reports blank/blank when there are
    no tax-expense postings) — not a missing value — and is read as
    0.0, same as elsewhere in this module. Sign convention is Tally's
    own: income-side categories are positive, expense/cost-side
    categories are negative (confirmed: "Cost of Sales :"'s own
    BSMAINAMT exactly equals the sum of its Opening Stock/Purchase
    Accounts/Closing Stock/Direct Expenses sub-lines' PLSUBAMT values,
    all same-signed).

    gross_profit/net_profit below are NOT a separate calculation this
    app invents — they are exactly Tally's own category totals added
    together the same way Tally's own printed P&L report rolls them up
    (Gross Profit = Sales Accounts + Cost of Sales; Net Profit = Gross
    Profit + Indirect Incomes + Indirect Expenses + Tax Expenses). This
    export shape has no separate pre-computed "Gross Profit"/"Net
    Profit" tag of its own — every other total Tally reports for this
    report is already a roll-up of finer sub-lines the identical way.
    gross_profit/net_profit are returned as None (never 0) if the
    categories required to compute them were not present in Tally's
    response at all — see categories_found below for exactly which
    standard categories this call actually saw.

    Args:
        from_date: Period start (default: financial year start).
        to_date:   Period end (default: today).
    Returns:
        dict — see categories (every raw Tally line, unmodified) plus
        the named fields below for convenience. "status": "error" on a
        fetch/parse failure, "unavailable" if Tally returned a bare
        empty envelope (no evidence of zero — just no data at all).
    """
    if not from_date:
        yr = datetime.now().year if datetime.now().month >= 4 else datetime.now().year - 1
        from_date = f"{yr}-04-01"
    if not to_date:
        to_date = datetime.now().strftime("%Y-%m-%d")

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Profit and Loss</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVFROMDATE>{_fmt_date(from_date)}</SVFROMDATE>
    <SVTODATE>{_fmt_date(to_date)}</SVTODATE>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp = _post_xml(xml)
        root = ET.fromstring(_sanitize_xml(resp))
    except Exception as e:
        return {"status": "error", "message": str(e), "from_date": from_date, "to_date": to_date}

    children = list(root)
    if not children:
        return {
            "status": "unavailable",
            "from_date": from_date, "to_date": to_date,
            "message": "The 'Profit and Loss' report returned no data at all for this period — not evidence of zero revenue/expenses.",
        }

    categories: list[dict] = []
    current = None
    pending_name = None
    for child in children:
        if child.tag == "DSPACCNAME":
            pending_name = (child.findtext("DSPDISPNAME", "") or "").strip()
        elif child.tag == "PLAMT":
            pl_text = (child.findtext("PLSUBAMT", "") or "").strip()
            bs_text = (child.findtext("BSMAINAMT", "") or "").strip()
            if pl_text != "":
                # A detail/sub-line of the current top-level category.
                if current is not None:
                    current["details"].append({"name": pending_name, "amount": _safe_float(pl_text)})
            else:
                # A new top-level category — blank BSMAINAMT is a real,
                # Tally-reported zero for this category this period.
                current = {"name": pending_name, "amount": _safe_float(bs_text), "details": []}
                categories.append(current)
            pending_name = None

    def _lookup(name: str) -> float | None:
        for cat in categories:
            if cat["name"].rstrip(" :").strip().casefold() == name.casefold():
                return cat["amount"]
        return None

    sales = _lookup("Sales Accounts")
    cost_of_sales = _lookup("Cost of Sales")
    indirect_income = _lookup("Indirect Incomes")
    indirect_expenses = _lookup("Indirect Expenses")
    tax_expenses = _lookup("Tax Expenses")

    gross_profit = (sales + cost_of_sales) if sales is not None and cost_of_sales is not None else None
    net_profit = (
        gross_profit + (indirect_income or 0.0) + (indirect_expenses or 0.0) + (tax_expenses or 0.0)
        if gross_profit is not None
        else None
    )

    return {
        "status": "success",
        "from_date": from_date, "to_date": to_date,
        "categories": categories,  # every raw Tally category + its detail lines, unmodified
        "sales": sales,
        "cost_of_sales": cost_of_sales,
        "indirect_income": indirect_income,
        "indirect_expenses": indirect_expenses,
        "tax_expenses": tax_expenses,
        "gross_profit": gross_profit,
        "net_profit": net_profit,
        "profit_note": (
            "gross_profit/net_profit are Tally's own category totals added together exactly as "
            "Tally's own P&L report structures them (Gross Profit = Sales Accounts + Cost of Sales; "
            "Net Profit = Gross Profit + Indirect Incomes + Indirect Expenses + Tax Expenses) — this "
            "export has no separate pre-computed profit tag of its own. None (not 0) means the "
            "categories needed were not present in Tally's response for this period."
        ),
    }


def get_balance_sheet_group_totals(from_date: str = None, to_date: str = None) -> dict:
    """
    Fetch Balance Sheet group totals DIRECTLY from Tally's own Balance
    Sheet report — one level exploded (so named sub-groups like "Sundry
    Debtors"/"Sundry Creditors", nested one level under "Current Assets"/
    "Current Liabilities", appear as their own line).

    Owner decision (2026-11-05) — STEP 2 verification found that rebuilding
    a group total by summing individual ledgers (agent_core/tally_history/
    outstanding_rollup.py's ledger-level approach) does not reliably tie
    back to Tally's own Balance Sheet: this company's chart of accounts
    nests ledgers into named industry sub-groups (fixed, see
    resolve_debtor_creditor_bucket()), and Tally's $ClosingBalance field
    returns an unsigned magnitude whose Dr/Cr direction needs a separate
    $$IsDebit check — and even after both of those, a residual,
    unexplained gap against Tally's own group total remained (confirmed
    live: ~Rs 1.0 Cr short on Sundry Debtors, ~Rs 7.2 lakh over on Sundry
    Creditors). The owner's explicit direction: stop rebuilding the group
    total from ledgers — read it directly from Tally's own report instead,
    and use ledger-level data only for party-wise detail (top parties,
    ageing), never as the total.

    Real shape (confirmed live, same report family as get_profit_loss()
    above): a flat, repeating sibling sequence directly under <ENVELOPE> —
    <BSNAME><DSPACCNAME><DSPDISPNAME>name</DSPDISPNAME></DSPACCNAME>
    </BSNAME> immediately followed by a sibling <BSAMT><BSSUBAMT>...</
    BSSUBAMT><BSMAINAMT>...</BSMAINAMT></BSAMT>. With EXPLODEFLAG=Yes, a
    TOP-LEVEL primary group (Capital Account, Current Assets, ...) has a
    non-blank BSMAINAMT; one level BELOW it (e.g. "Sundry Debtors" under
    "Current Assets") has a non-blank BSSUBAMT instead. Sign is whatever
    Tally's own schedule presentation reports for that line (confirmed to
    flip between periods for the same named group) — this function
    returns the absolute value, since every group this function is meant
    for (Sundry Debtors/Creditors) has only one economically sensible
    sign for display purposes; `raw_amount` carries the untouched signed
    value for any caller that needs it.

    Args:
        from_date: Period start (default: financial year start).
        to_date:   Period end (default: today).
    Returns:
        dict with "status" ("success"/"error"/"unavailable") and
        "groups": {display_name: {"amount": abs float, "raw_amount": signed float}}
        for every exploded line Tally returned (not just Debtors/
        Creditors) — callers pick the name(s) they need.
    """
    if not from_date:
        yr = datetime.now().year if datetime.now().month >= 4 else datetime.now().year - 1
        from_date = f"{yr}-04-01"
    if not to_date:
        to_date = datetime.now().strftime("%Y-%m-%d")

    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Balance Sheet</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVFROMDATE>{_fmt_date(from_date)}</SVFROMDATE>
    <SVTODATE>{_fmt_date(to_date)}</SVTODATE>
    <EXPLODEFLAG>Yes</EXPLODEFLAG>
    <SVISSCHEDULEDATE>No</SVISSCHEDULEDATE>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp = _post_xml(xml)
        root = ET.fromstring(_sanitize_xml(resp))
    except Exception as e:
        return {"status": "error", "message": str(e), "from_date": from_date, "to_date": to_date}

    children = list(root)
    if not children:
        return {
            "status": "unavailable",
            "from_date": from_date, "to_date": to_date,
            "message": "The 'Balance Sheet' report returned no data at all for this period — not evidence of a zero balance sheet.",
        }

    groups: dict[str, dict] = {}
    pending_name = None
    for child in children:
        if child.tag == "BSNAME":
            dispname = child.find("DSPACCNAME")
            pending_name = (dispname.findtext("DSPDISPNAME", "") if dispname is not None else "") or ""
            pending_name = pending_name.strip()
        elif child.tag == "BSAMT" and pending_name:
            sub_text = (child.findtext("BSSUBAMT", "") or "").strip()
            main_text = (child.findtext("BSMAINAMT", "") or "").strip()
            raw = _safe_float(sub_text) if sub_text != "" else _safe_float(main_text)
            groups[pending_name] = {"amount": abs(raw), "raw_amount": raw}
            pending_name = None

    return {
        "status": "success",
        "from_date": from_date, "to_date": to_date,
        "groups": groups,
    }


def get_stock_summary_total_value(from_date: str, to_date: str) -> dict:
    """
    Fetch the TOTAL stock-in-hand closing value AS OF `to_date`, directly
    from Tally's own plain "Stock Summary" report (NOT the Balance
    Sheet's exploded "Closing Stock" line — see STEP 3 finding below).

    Owner decision (2026-11-05) — STEP 3: confirmed live that the
    Balance Sheet/P&L "Closing Stock" figure does NOT respect SVTODATE —
    it returns the SAME value for 31-Mar-2026 and for today regardless
    of the period requested, which silently zeroes out the real stock-
    movement contribution to Cost of Sales for any period that doesn't
    end today. The plain "Stock Summary" REPORTNAME, by contrast, DOES
    change correctly with SVTODATE (confirmed: ₹1,81,29,429.20 as of
    31-Mar-2026 vs ₹54,33,694.46 as of 9-Oct-2026 — a real, large,
    date-dependent difference) — this is the one used here specifically
    BECAUSE it is reliably date-scoped, unlike the BS/P&L line.

    Real shape: a flat, repeating sibling sequence of <DSPACCNAME>
    <DSPDISPNAME>group name</DSPDISPNAME></DSPACCNAME> followed by
    <DSPSTKINFO><DSPSTKCL><DSPCLQTY/><DSPCLRATE/><DSPCLAMTA>signed
    amount</DSPCLAMTA></DSPSTKCL></DSPSTKINFO> — one row per TOP-LEVEL
    stock group (no EXPLODEFLAG here; this call deliberately stays at
    the top-level group total, never drilled to item level, since only
    the grand total is needed).

    SIGN BUG, fixed 2026-12-09 — this is the real cause of the ~Rs 39.4 L
    stock gap in the 7 PM Daily Business Report.

    This function used to compute abs(sum(amounts)): it summed Tally's
    SIGNED group amounts first and took the absolute value of the total.
    The old docstring justified that with "sign is Tally's own (confirmed
    negative here)" — one group's sign was checked and generalised to
    all. That does not hold. Measured live on 2026-12-09, seven of the
    eight stock groups come back negative and "Services" comes back
    POSITIVE:

        Finalloy    -3,65,600.00     Services   +39,44,564.20
        MAGNA      -19,28,906.78     TLV Traps  -29,85,766.37
        OMEGA      -60,97,249.75     VALVES      -8,96,856.30
        VELPLEX       -59,940.00     ZETA LUBE     -90,587.83

    so Services was SUBTRACTED instead of added:

        abs(sum(...)) = 84,80,342.83   <- what the app reported
        sum(abs(...)) = 1,63,69,471.23 <- correct
        error         =   78,89,128.40 = 2 x Services (39,44,564.20)

    sum(abs(...)) is independently corroborated: it equals the EXPLODED
    report's own item-level total to the paisa (135 items summing exactly
    to their 8 group headers, 1,63,69,471.23), and the StockItem object
    field agrees item-for-item as well.

    NOTE for callers deciding what "stock" means: `total_value` is every
    stock group including "Services" (Rs 39,44,564.20), because that is
    what Tally's own Stock Summary totals. A caller that wants PHYSICAL
    stock only must exclude it explicitly — `by_group` is returned for
    exactly that purpose rather than this function guessing. Physical-only
    is 1,24,24,907.03. Tally's Balance Sheet "Closing Stock" line is a
    third, still-unreconciled figure (1,09,90,460.93) — see
    reference/TALLY_TRUTH_2026-12-09.md; it is not computed here.

    Returns {"status": "success"/"error"/"unavailable", "total_value":
    float, "by_group": {name: {"amount": abs, "raw_amount": signed}}}.
    """
    xml = f"""<ENVELOPE>
<HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
<BODY><EXPORTDATA><REQUESTDESC>
  <REPORTNAME>Stock Summary</REPORTNAME>
  <STATICVARIABLES>
    <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
    <SVFROMDATE>{_fmt_date(from_date)}</SVFROMDATE>
    <SVTODATE>{_fmt_date(to_date)}</SVTODATE>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp = _post_xml(xml)
        root = ET.fromstring(_sanitize_xml(resp))
    except Exception as e:
        return {"status": "error", "message": str(e), "from_date": from_date, "to_date": to_date}

    # Walk name/amount in pairs so each group's own signed amount can be
    # reported in `by_group` -- the old code iterated DSPCLAMTA alone and
    # so could not tell which group a sign belonged to, which is how the
    # sign bug above stayed invisible.
    by_group: dict[str, dict] = {}
    amounts: list[float] = []
    pending_name = None
    for child in root:
        if child.tag == "DSPACCNAME":
            disp = child.find("DSPDISPNAME")
            pending_name = (disp.text or "").strip() if disp is not None and disp.text else None
        elif child.tag == "DSPSTKINFO" and pending_name:
            closing = child.find("DSPSTKCL")
            if closing is not None:
                text = (closing.findtext("DSPCLAMTA") or "").strip()
                if text != "":
                    raw = _safe_float(text)
                    amounts.append(raw)
                    by_group[pending_name] = {"amount": abs(raw), "raw_amount": raw}
            pending_name = None

    if not amounts:
        return {
            "status": "unavailable",
            "from_date": from_date, "to_date": to_date,
            "message": "The 'Stock Summary' report returned no group totals for this period.",
        }

    return {
        "status": "success",
        "from_date": from_date, "to_date": to_date,
        # sum of ABSOLUTE values, not abs() of the sum -- see the sign-bug
        # note in this function's docstring.
        "total_value": sum(abs(a) for a in amounts),
        "by_group": by_group,
    }


# ════════════════════════════════════════════════════════════
# TOOL REGISTRY — for AI Agent
# ════════════════════════════════════════════════════════════

TOOLS = [
    {
        "name": "get_sales_register",
        "description": (
            "Fetch sales data from Tally. Use when asked about: revenue, sales, "
            "invoices, client-wise sales, monthly sales, top customers, "
            "how much a specific client bought."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "from_date": {"type": "string",
                              "description": "Start date in YYYY-MM-DD format"},
                "to_date":   {"type": "string",
                              "description": "End date in YYYY-MM-DD format"},
                "party_name":{"type": "string",
                              "description": "Filter by client name (optional)"},
            }
        }
    },
    {
        "name": "get_outstanding_bills",
        "description": (
            "Fetch outstanding receivable bills from Tally. Use when asked about: "
            "who owes money, overdue payments, pending collection, bills receivable, "
            "which debtors are overdue, sundry debtors."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "as_on_date":       {"type": "string",
                                     "description": "As on date YYYY-MM-DD"},
                "party_name":       {"type": "string",
                                     "description": "Filter by party name (optional)"},
                "min_overdue_days": {"type": "integer",
                                     "description": "Minimum overdue days filter (e.g. 90)"},
            }
        }
    },
    {
        "name": "get_stock_summary",
        "description": (
            "Fetch current stock / inventory from Tally. Use when asked about: "
            "stock levels, inventory, which products are available, "
            "out of stock items, stock value, closing stock."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "as_on_date":      {"type": "string",
                                    "description": "As on date YYYY-MM-DD"},
                "item_name":       {"type": "string",
                                    "description": "Search for specific item (optional)"},
                "show_zero_stock": {"type": "boolean",
                                    "description": "Include zero stock items"},
            }
        }
    },
    {
        "name": "get_purchase_register",
        "description": (
            "Fetch purchase data from Tally. Use when asked about: purchases, "
            "vendor bills, supplier payments, what was bought, "
            "vendor-wise purchases, monthly purchases."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "from_date":   {"type": "string",
                                "description": "Start date YYYY-MM-DD"},
                "to_date":     {"type": "string",
                                "description": "End date YYYY-MM-DD"},
                "vendor_name": {"type": "string",
                                "description": "Filter by vendor name (optional)"},
            }
        }
    },
    {
        "name": "get_ledger_balance",
        "description": (
            "Fetch balance of a specific ledger/account from Tally. "
            "Use when asked about: bank balance, cash balance, "
            "a specific account balance, capital, loans."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ledger_name": {"type": "string",
                                "description": "Exact ledger name in Tally"},
                "from_date":   {"type": "string",
                                "description": "Period start YYYY-MM-DD"},
                "to_date":     {"type": "string",
                                "description": "Period end YYYY-MM-DD"},
            },
            "required": ["ledger_name"]
        }
    },
    {
        "name": "get_profit_loss",
        "description": (
            "Fetch Profit & Loss statement from Tally. Use when asked about: "
            "profit, loss, revenue vs expenses, net profit, gross profit, "
            "how much profit this year."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "from_date": {"type": "string",
                              "description": "Period start YYYY-MM-DD"},
                "to_date":   {"type": "string",
                              "description": "Period end YYYY-MM-DD"},
            }
        }
    },
]

TOOL_MAP = {
    "get_sales_register":   get_sales_register,
    "get_outstanding_bills": get_outstanding_bills,
    "get_stock_summary":    get_stock_summary,
    "get_purchase_register": get_purchase_register,
    "get_ledger_balance":   get_ledger_balance,
    "get_profit_loss":      get_profit_loss,
}


def execute_tool(name: str, inputs: dict) -> str:
    """Execute a tool call and return result as JSON string"""
    fn = TOOL_MAP.get(name)
    if not fn:
        return json.dumps({"status": "error", "message": f"Unknown tool: {name}"})
    try:
        result = fn(**inputs)
        return json.dumps(result, default=str)
    except Exception as e:
        return json.dumps({"status": "error", "message": str(e)})


if __name__ == "__main__":
    print("=== Tally MCP Server Test ===")
    if is_connected():
        print("Tally: CONNECTED")
        r = get_outstanding_bills(min_overdue_days=30)
        print(json.dumps(r, indent=2, default=str))
    else:
        print("Tally: NOT connected — enable server in Tally F12 settings")
