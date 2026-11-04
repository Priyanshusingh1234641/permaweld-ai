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
    try:
        with open(CONFIG_FILE) as f:
            cfg = json.load(f)
        host = cfg.get("host", "localhost")
        port = cfg.get("port", 9000)
    except:
        host, port = "localhost", 9000
    if not host.startswith("http"):
        host = f"http://{host}"
    return f"{host}:{port}"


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
    try:
        return float(str(txt).replace(",","").replace(" ","").strip())
    except:
        return 0.0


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


# ════════════════════════════════════════════════════════════
# TOOL 1 — SALES REGISTER
# ════════════════════════════════════════════════════════════

def get_sales_register(from_date: str = None, to_date: str = None,
                       party_name: str = None) -> dict:
    """
    Fetch Sales Register from Tally.
    Args:
        from_date: Start date (YYYY-MM-DD or YYYYMMDD). Default: financial year start.
        to_date:   End date. Default: today.
        party_name: Filter by specific party/client name (optional).
    Returns:
        dict with total_revenue, total_invoices, records list, top_clients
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
    <SVFROMDATE>{from_date}</SVFROMDATE>
    <SVTODATE>{to_date}</SVTODATE>
    <VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>
  </STATICVARIABLES>
</REQUESTDESC></EXPORTDATA></BODY>
</ENVELOPE>"""

    try:
        resp  = _post_xml(xml)
        root  = ET.fromstring(resp)
        rows  = []
        for v in root.iter("VOUCHER"):
            vdate  = v.findtext("DATE","")
            vno    = v.findtext("VOUCHERNUMBER","")
            party  = v.findtext("PARTYLEDGERNAME","").strip()
            amount = sum(abs(_safe_float(e.findtext("AMOUNT","0")))
                         for e in v.iter("ALLLEDGERENTRIES.LIST")) / 2
            if party and amount > 0:
                try:
                    dt = datetime.strptime(vdate, "%Y%m%d")
                except:
                    dt = None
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
            "records": rows[:50],
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ════════════════════════════════════════════════════════════
# TOOL 2 — OUTSTANDING BILLS RECEIVABLE
# ════════════════════════════════════════════════════════════

def get_outstanding_bills(as_on_date: str = None, party_name: str = None,
                          min_overdue_days: int = 0) -> dict:
    """
    Fetch outstanding bills receivable from Tally.
    Args:
        as_on_date:       Date to check outstanding as on (default: today).
        party_name:       Filter by specific party (optional).
        min_overdue_days: Only show bills overdue by at least N days (default: 0 = all).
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
        root  = ET.fromstring(resp)
        rows  = []
        today = date.today()

        for bill in root.iter("DSPBILLSREC"):
            party   = bill.findtext("DSPBRPARTY","").strip()
            ref     = bill.findtext("DSPBRREF","").strip()
            amount  = abs(_safe_float(bill.findtext("DSPBRAMOUNT","0")))
            due_txt = bill.findtext("DSPBRDUE","")
            try:
                due_date = datetime.strptime(due_txt, "%Y%m%d").date()
                overdue  = max((today - due_date).days, 0)
            except:
                due_date, overdue = None, 0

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
            "bills": rows[:30],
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
        root = ET.fromstring(resp)
        rows = []
        for item in root.iter("DSPSTOCKITEM"):
            name  = item.findtext("DSPSINAME","").strip()
            qty   = _safe_float(item.findtext("DSPSICLQTY","0"))
            rate  = _safe_float(item.findtext("DSPSICRATE","0"))
            value = abs(_safe_float(item.findtext("DSPSICLVAL","0")))
            if not name or name in ("Total",""):
                continue
            if item_name and item_name.lower() not in name.lower():
                continue
            if not show_zero_stock and qty <= 0:
                continue
            rows.append({"product": name, "quantity": qty,
                         "rate": rate, "value": value})

        rows.sort(key=lambda x: x["value"], reverse=True)
        total_val = sum(r["value"] for r in rows)
        oos  = [r for r in rows if r["quantity"] <= 0]
        low  = [r for r in rows if 0 < r["quantity"] <= 5]

        return {
            "status": "success",
            "as_on_date": as_on_date,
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
        root  = ET.fromstring(resp)
        rows  = []
        for v in root.iter("VOUCHER"):
            vdate  = v.findtext("DATE","")
            vno    = v.findtext("VOUCHERNUMBER","")
            vendor = v.findtext("PARTYLEDGERNAME","").strip()
            amount = sum(abs(_safe_float(e.findtext("AMOUNT","0")))
                         for e in v.iter("ALLLEDGERENTRIES.LIST")) / 2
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
        root = ET.fromstring(resp)

        opening = _safe_float(root.findtext(".//OPENINGBALANCE","0"))
        closing = _safe_float(root.findtext(".//CLOSINGBALANCE","0"))
        debit   = _safe_float(root.findtext(".//DEBITOTAL","0"))
        credit  = _safe_float(root.findtext(".//CREDTOTAL","0"))

        return {
            "status": "success",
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
    Args:
        from_date: Period start (default: financial year start).
        to_date:   Period end (default: today).
    Returns:
        dict with revenue, expenses, gross profit, net profit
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
        resp     = _post_xml(xml)
        root     = ET.fromstring(resp)
        revenue  = abs(_safe_float(root.findtext(".//REVENUE","0")))
        expenses = abs(_safe_float(root.findtext(".//EXPENSE","0")))
        net      = revenue - expenses
        margin   = (net / revenue * 100) if revenue > 0 else 0

        return {
            "status": "success",
            "from_date": from_date, "to_date": to_date,
            "total_revenue": revenue,
            "total_expenses": expenses,
            "net_profit": net,
            "net_margin_pct": margin,
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}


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
