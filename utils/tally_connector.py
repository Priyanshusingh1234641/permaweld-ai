"""
Permaweld Direct Tally Connector
Connects live to Tally via its built-in HTTP XML server (no Excel export needed).

SETUP (one-time in Tally):
  TallyPrime → F12 (Configure) → Advanced Configuration
  → Enable TallyPrime Server → Port: 9000 → Accept

Then this module pulls data directly from running Tally.
"""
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
    cfg = _load_config()
    host = cfg.get("host", "localhost")
    port = cfg.get("port", 9000)
    if not host.startswith("http"):
        host = f"http://{host}"
    return f"{host}:{port}"

TIMEOUT = 10  # seconds


# ════════════════════════════════════════════════════════════
# CONNECTION CHECK
# ════════════════════════════════════════════════════════════

def is_tally_running(host: str = None, port: int = None) -> bool:
    """Check if Tally HTTP server is active"""
    try:
        if host:
            h = host if host.startswith("http") else f"http://{host}"
            url = f"{h}:{port or 9000}"
        else:
            url = _get_url()
        r = requests.get(url, timeout=3)
        return r.status_code == 200
    except Exception:
        return False


def _post(xml_body: str) -> str:
    """Send XML request to Tally and return raw response"""
    r = requests.post(_get_url(), data=xml_body.encode("utf-8"),
                      headers={"Content-Type": "text/xml"},
                      timeout=TIMEOUT)
    r.encoding = "utf-8"
    return r.text


def get_current_config() -> dict:
    return _load_config()


# ════════════════════════════════════════════════════════════
# COMPANY INFO
# ════════════════════════════════════════════════════════════

def get_company_name() -> str:
    """Get currently open company name from Tally"""
    xml = """<ENVELOPE>
  <HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
  <BODY>
    <EXPORTDATA>
      <REQUESTDESC>
        <REPORTNAME>List of Companies</REPORTNAME>
        <STATICVARIABLES><SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT></STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""
    try:
        resp = _post(xml)
        root = ET.fromstring(resp)
        company = root.find(".//BASICOFFICIALNAME")
        return company.text.strip() if company is not None else "Unknown Company"
    except Exception:
        return "Unknown Company"


# ════════════════════════════════════════════════════════════
# SALES REGISTER (LIVE)
# ════════════════════════════════════════════════════════════

def fetch_sales_live(from_date: str = "20220401", to_date: str = None) -> pd.DataFrame:
    """
    Fetch Sales Register directly from running Tally.
    from_date / to_date format: YYYYMMDD
    """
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
          <VOUCHERTYPENAME>Sales</VOUCHERTYPENAME>
        </STATICVARIABLES>
      </REQUESTDESC>
    </EXPORTDATA>
  </BODY>
</ENVELOPE>"""

    try:
        resp = _post(xml)
        return _parse_vouchers(resp, vtype="Sales")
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
        resp = _post(xml)
        return _parse_vouchers(resp, vtype="Purchase")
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
        resp = _post(xml)
        return _parse_vouchers(resp, vtype=result_vtype)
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
        resp = _post(xml)
        return _parse_stock(resp)
    except Exception as e:
        print(f"Stock fetch error: {e}")
        return pd.DataFrame()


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
        resp = _post(xml)
        return _parse_outstanding(resp)
    except Exception as e:
        print(f"Outstanding fetch error: {e}")
        return pd.DataFrame()


# ════════════════════════════════════════════════════════════
# XML PARSERS
# ════════════════════════════════════════════════════════════

def _parse_vouchers(xml_text: str, vtype: str) -> pd.DataFrame:
    """Parse Tally voucher XML into DataFrame"""
    try:
        root   = ET.fromstring(xml_text)
        rows   = []
        for voucher in root.iter("VOUCHER"):
            vdate  = voucher.findtext("DATE", "")
            vno    = voucher.findtext("VOUCHERNUMBER", "")
            party  = voucher.findtext("PARTYLEDGERNAME", "")
            amount = 0.0
            # Sum ledger entries
            for entry in voucher.iter("ALLLEDGERENTRIES.LIST"):
                amt_txt = entry.findtext("AMOUNT", "0")
                try:
                    amount += abs(float(amt_txt))
                except:
                    pass

            if not party or amount == 0:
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
                "amount":     amount / 2,  # each entry appears twice (debit+credit)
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
    """Parse Tally stock summary XML"""
    try:
        root = ET.fromstring(xml_text)
        rows = []
        for item in root.iter("DSPSTOCKITEM"):
            name  = item.findtext("DSPSINAME", "").strip()
            qty   = _safe_float(item.findtext("DSPSICLQTY", "0"))
            rate  = _safe_float(item.findtext("DSPSICRATE", "0"))
            value = _safe_float(item.findtext("DSPSICLVAL", "0"))
            if name and name not in ("", "Total"):
                rows.append({"product": name, "quantity": qty, "rate": rate, "value": abs(value)})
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
    try:
        return float(str(txt).replace(",", "").strip())
    except:
        return 0.0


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
