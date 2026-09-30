"""
Permaweld AI Dashboard — Final Merged Version
Real Billing Data + Database + Forms + Finance
Run: streamlit run login_dashboard.py --server.address 0.0.0.0 --server.port 8501
"""
import sys
sys.path.insert(0, 'C:\\Users\\rajpu\\Desktop\\permaweld_ai')

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import base64, os
from datetime import timedelta, datetime

st.set_page_config(
    page_title="Permaweld AI",
    page_icon="🔧",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Speed: Pre-load data into session state ───────────────
def _preload_data():
    """Load heavy data once into session state"""
    if "preloaded" not in st.session_state:
        try:
            from utils.sales_loader import get_available_years, load_register_by_year
            yrs = get_available_years()
            if yrs and "sales_data" not in st.session_state:
                st.session_state["sales_data_years"] = yrs
                st.session_state["sales_data_latest"] = load_register_by_year(yrs[-1])
        except: pass
        try:
            from utils.stock_loader import load_stock_data
            if "stock_data" not in st.session_state:
                st.session_state["stock_data"] = load_stock_data()
        except: pass
        st.session_state["preloaded"] = True

@st.cache_data
def get_logo_b64():
    for path in ["C:/Users/rajpu/Desktop/permaweld_ai/permaweld_logo.png","C:/Users/rajpu/Desktop/permaweld_ai/assets/permaweld_logo.png"]:
        if os.path.exists(path):
            with open(path,"rb") as f:
                return base64.b64encode(f.read()).decode()
    return None

LOGO_B64 = get_logo_b64()

st.markdown(
    '<link rel="preconnect" href="https://fonts.googleapis.com">'
    '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
    '<link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@300;400;500;600;700'
    '&family=Space+Grotesk:wght@400;500;600;700&display=swap" rel="stylesheet">',
    unsafe_allow_html=True
)
st.markdown("""<style>
html,body,[class*="css"]{font-family:'DM Sans',sans-serif;}
#MainMenu,footer,header{visibility:hidden;}
.block-container{padding-top:1.2rem !important;padding-bottom:1rem !important;}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#051A0C 0%,#0A2E1A 40%,#051A0C 100%) !important;border-right:1px solid #1B5E20 !important;}
[data-testid="stSidebarContent"]{padding:0.8rem !important;}
.sidebar-logo{text-align:center;padding:0.5rem 0 1rem 0;border-bottom:1px solid rgba(46,125,50,0.5);margin-bottom:1rem;}
.sidebar-logo img{width:100px;height:100px;object-fit:contain;border-radius:50%;border:2px solid rgba(74,222,128,0.3);}
.sidebar-logo h1{font-family:'Space Grotesk',sans-serif !important;font-size:1.15rem !important;font-weight:700 !important;color:#69F0AE !important;margin:0.3rem 0 0 0 !important;}
.sidebar-logo p{font-size:0.6rem !important;color:#81C784 !important;margin:2px 0 0 0 !important;letter-spacing:1.5px;text-transform:uppercase;}
.user-card{background:rgba(46,125,50,0.2);border:1px solid rgba(46,125,50,0.4);border-radius:12px;padding:0.7rem;margin:0.5rem 0 0.8rem 0;text-align:center;}
.user-card .uname{font-size:0.88rem;font-weight:600;color:#69F0AE;}
.user-card .urole{font-size:0.62rem;color:#A5D6A7;letter-spacing:1px;text-transform:uppercase;}
.nav-label{font-size:0.6rem;color:#4CAF50;letter-spacing:2px;text-transform:uppercase;font-weight:600;padding:0.3rem 0.2rem 0.4rem 0.2rem;}
[data-testid="stSidebar"] [data-testid="stButton"]>button{background:rgba(255,255,255,0.05) !important;color:#C8E6C9 !important;border:1px solid rgba(46,125,50,0.3) !important;border-radius:8px !important;font-weight:500 !important;font-size:0.84rem !important;padding:0.42rem 0.8rem !important;width:100% !important;text-align:left !important;margin-bottom:3px !important;transition:all 0.15s !important;}
[data-testid="stSidebar"] [data-testid="stButton"]>button:hover{background:rgba(46,125,50,0.35) !important;color:#FFFFFF !important;border-color:#43A047 !important;}
[data-testid="stSidebar"] [data-testid="stButton"]>button[kind="primary"]{background:linear-gradient(135deg,#1B5E20,#2E7D32) !important;color:#FFFFFF !important;border:1px solid #43A047 !important;font-weight:700 !important;box-shadow:0 2px 10px rgba(46,125,50,0.4) !important;}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label,[data-testid="stSidebar"] span{color:#C8E6C9 !important;}
[data-testid="stSidebar"] [data-testid="stMetricValue"]{color:#69F0AE !important;font-size:1.1rem !important;}
[data-testid="stSidebar"] [data-testid="stMetricLabel"]{color:#81C784 !important;font-size:0.68rem !important;}
[data-testid="stSidebar"] [data-testid="metric-container"]{background:rgba(46,125,50,0.15) !important;border:1px solid rgba(46,125,50,0.3) !important;border-radius:8px !important;padding:0.5rem !important;}
[data-testid="metric-container"]{background:linear-gradient(135deg,#FFFFFF,#F1F8E9) !important;border:1px solid #C8E6C9 !important;border-radius:16px !important;padding:1.2rem 1.5rem !important;box-shadow:0 4px 15px rgba(46,125,50,0.1) !important;transition:transform 0.2s,box-shadow 0.2s !important;}
[data-testid="metric-container"]:hover{transform:translateY(-3px) !important;box-shadow:0 8px 25px rgba(46,125,50,0.2) !important;}
[data-testid="metric-container"] label{color:#558B2F !important;font-size:0.74rem !important;font-weight:600 !important;text-transform:uppercase;letter-spacing:0.5px;}
[data-testid="metric-container"] [data-testid="stMetricValue"]{color:#1B5E20 !important;font-family:'Space Grotesk',sans-serif !important;font-weight:700 !important;}
.alert-red{background:linear-gradient(135deg,#FFEBEE,#FFCDD2);border-left:4px solid #C62828;padding:10px 14px;border-radius:8px;margin:5px 0;font-weight:500;color:#B71C1C;}
.alert-amber{background:linear-gradient(135deg,#FFF8E1,#FFECB3);border-left:4px solid #F57F17;padding:10px 14px;border-radius:8px;margin:5px 0;font-weight:500;color:#E65100;}
.alert-green{background:linear-gradient(135deg,#E8F5E9,#C8E6C9);border-left:4px solid #2E7D32;padding:10px 14px;border-radius:8px;margin:5px 0;font-weight:500;color:#1B5E20;}
.pred-box{background:linear-gradient(135deg,#E8F5E9,#F1F8E9);border-left:4px solid #2E7D32;padding:16px 18px;border-radius:10px;margin:10px 0;line-height:1.7;}
.section-header{font-family:'Space Grotesk',sans-serif;font-size:1.1rem;font-weight:700;color:#1B5E20;border-bottom:2px solid #A5D6A7;padding-bottom:0.4rem;margin-bottom:1rem;}
.main-header{background:linear-gradient(135deg,#0A2E1A 0%,#1B5E20 50%,#2E7D32 100%);border-radius:16px;padding:1.2rem 1.8rem;margin-bottom:1.2rem;display:flex;align-items:center;justify-content:space-between;box-shadow:0 4px 20px rgba(0,0,0,0.15);}
.main-header h1{font-family:'Space Grotesk',sans-serif !important;font-size:1.6rem !important;font-weight:700 !important;color:#FFFFFF !important;margin:0 !important;}
.main-header p{color:#A5D6A7 !important;margin:0.2rem 0 0 0 !important;font-size:0.82rem !important;}
[data-testid="stTabs"] [data-baseweb="tab-list"]{background:#F1F8E9 !important;border-radius:10px !important;padding:3px !important;border:1px solid #C8E6C9 !important;}
[data-testid="stTabs"] [data-baseweb="tab"]{border-radius:7px !important;color:#558B2F !important;font-weight:500 !important;font-size:0.83rem !important;padding:5px 12px !important;}
[data-testid="stTabs"] [aria-selected="true"]{background:linear-gradient(135deg,#2E7D32,#43A047) !important;color:#FFFFFF !important;font-weight:600 !important;}
.stButton>button{background:linear-gradient(135deg,#2E7D32,#43A047) !important;color:white !important;border:none !important;border-radius:8px !important;font-weight:600 !important;box-shadow:0 2px 8px rgba(46,125,50,0.25) !important;transition:all 0.2s !important;}
.stButton>button:hover{background:linear-gradient(135deg,#1B5E20,#2E7D32) !important;transform:translateY(-1px) !important;}
[data-testid="stDataFrame"]{border:1px solid #C8E6C9 !important;border-radius:10px !important;}
hr{border-color:#C8E6C9 !important;}
[data-testid="collapsedControl"]{background:linear-gradient(135deg,#1B5E20,#2E7D32) !important;border-radius:0 10px 10px 0 !important;width:26px !important;height:64px !important;top:45% !important;display:flex !important;align-items:center !important;justify-content:center !important;box-shadow:3px 0 10px rgba(46,125,50,0.5) !important;border:1px solid #43A047 !important;}
[data-testid="collapsedControl"] svg{color:white !important;fill:white !important;}
section[data-testid="stSidebarContent"]{display:block !important;}
.block-container{padding-top:1rem !important;}
</style>
""", unsafe_allow_html=True)

import hashlib
import json

USERS_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\users.json"

def _hash(pwd: str) -> str:
    return hashlib.sha256(pwd.encode()).hexdigest()


@st.cache_data(ttl=60)
def _load_tender_sub_cached():
    """Cached loader for tender submission Excel — avoids re-reading on every rerun."""
    try:
        if os.path.exists(TENDER_SUBMISSION_FILE):
            return pd.read_excel(TENDER_SUBMISSION_FILE)
    except: pass
    return pd.DataFrame()

@st.cache_data(ttl=30)
def _load_users() -> dict:
    """Load users from JSON file"""
    try:
        if os.path.exists(USERS_FILE):
            with open(USERS_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
    except: pass
    # Default users if file not found
    return {
        "md":    {"password": _hash("md@123"),    "role":"md",    "name":"Demo Person 02",    "desk":"All Desks"},
        "desk1": {"password": _hash("desk1@123"), "role":"desk1", "name":"Sales Team",    "desk":"Sales & Operations"},
        "desk2": {"password": _hash("desk2@123"), "role":"desk2", "name":"Tender Team",   "desk":"Tender Management"},
        "desk3": {"password": _hash("desk3@123"), "role":"desk3", "name":"Accounts Team", "desk":"Accounts"},
        "desk4": {"password": _hash("desk4@123"), "role":"desk4", "name":"Stock Manager", "desk":"Stock & Inventory"},
    }

def _save_users(users: dict):
    """Save users to JSON file"""
    try:
        with open(USERS_FILE, "w", encoding='utf-8') as f:
            json.dump(users, f, indent=4)
        return True
    except Exception as e:
        print(f"Save users error: {e}")
        return False

# ── Login History ─────────────────────────────────────────────
LOGIN_HISTORY_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\login_history.json"

def _save_login(username: str, role: str, name: str, status: str = "success"):
    """Save login attempt to history file"""
    try:
        history = []
        if os.path.exists(LOGIN_HISTORY_FILE):
            with open(LOGIN_HISTORY_FILE, "r", encoding='utf-8') as f:
                history = json.load(f)

        # Add new entry
        history.append({
            "timestamp":  datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "date":       datetime.now().strftime("%d-%b-%Y"),
            "time":       datetime.now().strftime("%I:%M:%S %p"),
            "username":   username,
            "name":       name,
            "role":       role,
            "status":     status,  # success / failed
        })

        # Keep last 500 entries only
        history = history[-500:]

        with open(LOGIN_HISTORY_FILE, "w", encoding='utf-8') as f:
            json.dump(history, f, indent=2)
    except Exception as e:
        print(f"Login history save error: {e}")

@st.cache_data(ttl=60)
def _load_login_history() -> list:
    """Load login history"""
    try:
        if os.path.exists(LOGIN_HISTORY_FILE):
            with open(LOGIN_HISTORY_FILE, "r", encoding='utf-8') as f:
                return json.load(f)
    except: pass
    return []

# Load users at startup
USERS = _load_users()
ROLE_ICONS = {"md":"👑","desk1":"📦","desk2":"📝","desk3":"💳","desk4":"🏭"}
GC = ["#2E7D32","#43A047","#66BB6A","#81C784","#A5D6A7"]
PL = dict(
    plot_bgcolor  = "rgba(0,0,0,0)",
    paper_bgcolor = "rgba(0,0,0,0)",
    font          = dict(family="DM Sans", color="#1B5E20"),
    title_font    = dict(family="Space Grotesk", size=14, color="#1B5E20"),
    legend        = dict(bgcolor="rgba(255,255,255,0.8)", bordercolor="#C8E6C9", borderwidth=1),
    margin        = dict(t=35, b=15, l=5, r=5),
)

SALES_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales\sales_data.xlsx"

def _dedup_df(df):
    """Remove duplicate columns from DataFrame"""
    if df is None or df.empty: return df
    return df.loc[:, ~df.columns.duplicated()].reset_index(drop=True)

SP_SHEETS  = ["CM","PMB","Venu","Vijay","Sathya","Krishna","Surender","Sarma","CTRL"]

for k,v in [("logged_in",False),("user",None),("role",None),("active_page",None)]:
    if k not in st.session_state: st.session_state[k] = v

# ── DATA LOADING ──────────────────────────────────────────────
@st.cache_data(ttl=3600)
def load_data():
    """Sidebar only — returns lightweight empty DataFrames"""
    return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

@st.cache_data(ttl=3600)
def load_billing():
    try:
        from agents.accounts_agent import _load_billing
        df = _load_billing()
        if df is not None and not df.empty:
            return df
    except: pass
    return pd.DataFrame()

# ── SALES DATA — Direct Excel Load ───────────────────────────
SALES_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk1_sales"

# File → Sheet name mapping — exact sheet names from Excel
SALES_FILE_SHEETS = {
    SALES_FILE: ["sales 2022-23", "sales 2023-24", "sales 2024-25",
                 "Sales 22-23", "Sales 23-24", "Sales 24-25",
                 "Sales 2022-23", "Sales 2023-24", "Sales 2024-25"],
}

# Year label mapping
SHEET_YEAR_MAP = {
    "sales 2022-23": "2022-23",
    "sales 2023-24": "2023-24",
    "sales 2024-25": "2024-25",
    "Sales 22-23":   "2022-23",
    "Sales 23-24":   "2023-24",
    "Sales 24-25":   "2024-25",
    "Sales 2022-23": "2022-23",
    "Sales 2023-24": "2023-24",
    "Sales 2024-25": "2024-25",
}

@st.cache_data(ttl=300)
def _get_available_years() -> list:
    """Get all available year sheets from sales_data.xlsx"""
    year_sheets = []

    try:
        xl = pd.ExcelFile(SALES_FILE)
        for s in xl.sheet_names:
            mapped = SHEET_YEAR_MAP.get(s)
            if mapped and mapped not in year_sheets:
                year_sheets.append(mapped)
    except: pass

    if not year_sheets:
        year_sheets = ["2023-24"]

    return sorted(year_sheets)


@st.cache_data(ttl=3600)
def _load_register(sheet_name: str = "2023-24"):
    """Load sales sheet by year label"""
    import glob

    # Find exact sheet name in file
    def find_sheet(xl, year_label):
        for s in xl.sheet_names:
            if SHEET_YEAR_MAP.get(s) == year_label:
                return s
            # Direct match
            if s == year_label:
                return s
        return None

    # Try main file first
    try:
        xl = pd.ExcelFile(SALES_FILE)
        sheet = find_sheet(xl, sheet_name)
        if sheet:
            df = xl.parse(sheet, header=3)
            df.columns = [str(c).strip() for c in df.columns]
            df.dropna(how="all", inplace=True)

            # Rename columns
            rename = {}
            for c in df.columns:
                cl = c.lower().strip()
                if cl == "client name":   rename[c] = "client_name"
                elif cl == "consignee":   rename[c] = "product"
                elif cl == "gross total": rename[c] = "gross_total"
                elif cl == "value":       rename[c] = "gross_total"
                elif cl == "product":     rename[c] = "product"
                elif cl == "date":        rename[c] = "date"
                elif cl == "voucher no.": rename[c] = "voucher_no"
                elif cl == "narration":   rename[c] = "narration"
                elif cl == "quantity":    rename[c] = "quantity"
                elif cl == "rate":        rename[c] = "rate"
                elif cl in ["sales person"," sales person","salesperson"]:
                    rename[c] = "salesperson"
            df.rename(columns=rename, inplace=True)

            # Force fix if still missing
            if "client_name" not in df.columns:
                for c in df.columns:
                    if "client" in c.lower():
                        df.rename(columns={c:"client_name"}, inplace=True)
                        break
            if "gross_total" not in df.columns:
                for c in df.columns:
                    if c.lower() in ["value","gross total","total","net amount"]:
                        df.rename(columns={c:"gross_total"}, inplace=True)
                        break

            # Clean rows
            if "client_name" in df.columns:
                df = df[df["client_name"].notna()]
                df = df[~df["client_name"].astype(str).str.lower().str.strip().isin(
                    ["grand total","total","date","client name","consignee",""]
                )]
            if "date" in df.columns:
                df["date"] = pd.to_datetime(df["date"], errors="coerce")
            for col in ["gross_total","quantity","rate"]:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors="coerce")

            df["sheet_name"] = sheet_name
            # Fix duplicate columns
            df = df.loc[:, ~df.columns.duplicated()]
            df.reset_index(drop=True, inplace=True)
            print(f"✅ Loaded {sheet} ({sheet_name}): {len(df)} rows")
            return df
    except Exception as e:
        print(f"Load error: {e}")

    # Try other files
    try:
        pattern = os.path.join(SALES_DIR, "sales_data*.xlsx")
        for f in sorted(glob.glob(pattern)):
            if f == SALES_FILE: continue
            xl2 = pd.ExcelFile(f)
            sheet = find_sheet(xl2, sheet_name)
            if sheet:
                df = xl2.parse(sheet, header=3)
                df.columns = [str(c).strip() for c in df.columns]
                df.dropna(how="all", inplace=True)
                rename = {}
                for c in df.columns:
                    cl = c.lower().strip()
                    if cl == "client name":   rename[c] = "client_name"
                    elif cl == "value":       rename[c] = "gross_total"
                    elif cl == "gross total": rename[c] = "gross_total"
                    elif cl in ["sales person"," sales person"]: rename[c] = "salesperson"
                df.rename(columns=rename, inplace=True)
                if "client_name" in df.columns:
                    df = df[df["client_name"].notna()]
                df["sheet_name"] = sheet_name
                return df
    except: pass

    return pd.DataFrame()

@st.cache_data(ttl=3600)
def _get_available_years() -> list:
    """Get all available year sheets from all sales files"""
    import glob
    year_sheets = []

    # Check each known file
    for filepath, sheet_name in SALES_FILE_SHEETS.items():
        if os.path.exists(filepath):
            year_sheets.append(sheet_name)

    # Also auto-detect any new files
    pattern = os.path.join(SALES_DIR, "sales_data*.xlsx")
    for f in sorted(glob.glob(pattern)):
        if f in SALES_FILE_SHEETS: continue
        try:
            xl = pd.ExcelFile(f)
            for s in xl.sheet_names:
                if s.lower().startswith("sales") and "-" in s and s not in year_sheets:
                    year_sheets.append(s)
        except: pass

    if not year_sheets:
        year_sheets = ["Sales 23-24"]

    return sorted(year_sheets)


@st.cache_data(ttl=3600)
def _load_salesperson():
    """Load CM, PMB, Venu, Vijay, Sathya, Krishna, Surender, Sarma, CTRL sheets."""
    frames = []
    try:
        xl = pd.ExcelFile(SALES_FILE)
        for sp in SP_SHEETS:
            if sp not in xl.sheet_names:
                continue
            try:
                # Find header row
                raw = xl.parse(sp, header=None, nrows=8)
                hr, best = 0, 0
                for i, row in raw.iterrows():
                    sc = sum(1 for v in row.dropna() if isinstance(v, str) and len(v.strip()) > 1)
                    if sc > best: best, hr = sc, i
                df = xl.parse(sp, header=hr)
                df.columns = [str(c).strip() for c in df.columns]
                df.dropna(how="all", inplace=True)
                rename = {}
                for c in df.columns:
                    cl = c.lower().strip()
                    if   cl in ["client name","consignee","particulars","party name","party","customer"]:
                        rename[c] = "client_name"
                    elif cl == "date":          rename[c] = "date"
                    elif cl == "gross total":   rename[c] = "gross_total"
                    elif cl == "quantity":      rename[c] = "quantity"
                    elif cl == "rate":          rename[c] = "rate"
                    elif cl == "narration":     rename[c] = "narration"
                    elif cl == "voucher no.":   rename[c] = "voucher_no"
                    elif cl == "value":         rename[c] = "value"
                df.rename(columns=rename, inplace=True)
                if "client_name" in df.columns:
                    df = df[df["client_name"].notna()]
                    df = df[~df["client_name"].astype(str).str.lower().str.strip().isin(
                        ["grand total","total","date","client name","consignee","particulars",""]
                    )]
                if "date" in df.columns:
                    df["date"] = pd.to_datetime(df["date"], errors="coerce")
                for col in ["gross_total","quantity","rate","value"]:
                    if col in df.columns:
                        df[col] = pd.to_numeric(df[col], errors="coerce")
                df["salesperson"] = sp
                df["sheet_name"]  = sp
                df.reset_index(drop=True, inplace=True)
                frames.append(df)
            except:
                pass
    except:
        pass
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

@st.cache_data(ttl=3600)
def _load_group():
    """Load Group Sales sheet."""
    try:
        xl = pd.ExcelFile(SALES_FILE)
        if "Group Sales" not in xl.sheet_names:
            return pd.DataFrame()
        raw = xl.parse("Group Sales", header=None, nrows=8)
        hr, best = 0, 0
        for i, row in raw.iterrows():
            sc = sum(1 for v in row.dropna() if isinstance(v, str) and len(v.strip()) > 1)
            if sc > best: best, hr = sc, i
        df = xl.parse("Group Sales", header=hr)
        df.columns = [str(c).strip() for c in df.columns]
        df.dropna(how="all", inplace=True)
        df.dropna(axis=1, how="all", inplace=True)
        fc = df.columns[0]
        df = df[df[fc].notna()]
        df = df[~df[fc].astype(str).str.lower().str.contains("grand total|nan", na=True)]
        df.reset_index(drop=True, inplace=True)
        return df
    except:
        return pd.DataFrame()

# Agents — lazy load (only when needed)
def get_sales_agent():
    from agents.sales_agent import SalesAgent
    return SalesAgent()

def get_tender_agent():
    from agents.tender_agent import TenderAgent
    return TenderAgent()

def get_accounts_agent():
    from agents.accounts_agent import AccountsAgent
    return AccountsAgent()

def get_data_analysis_agent():
    from agents.data_analysis_agent import DataAnalysisAgent
    return DataAnalysisAgent()

@st.cache_data(ttl=300)
def count_alerts(od_pct, overdue_count, oos_count, upcoming_count):
    return (1 if od_pct>80 else 0) + overdue_count + oos_count + upcoming_count

def fmt_inr(amount: float, exact: bool = False) -> str:
    """Format amount in Indian system — Lakhs/Crores"""
    try:
        amount = float(amount)
        # Always show exact Indian format: 1,23,45,678
        n = int(amount)
        s = str(n)
        if len(s) <= 3:
            return f"Rs {s}"
        last3  = s[-3:]
        rest   = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        groups.reverse()
        return f"Rs {','.join(groups)},{last3}"
    except:
        return "Rs 0"


def ph(title, sub=""):
    st.markdown(f'<div class="main-header"><div><h1>{title}</h1><p>{sub}</p></div><div style="font-size:2rem;opacity:0.2">🔧</div></div>', unsafe_allow_html=True)


@st.cache_data(ttl=300)
def get_client_list() -> list:
    """Aggregate unique client names from Sales, Tender, Outstanding, Quotation logs."""
    clients = set()
    try:
        from utils.sales_loader import load_register_by_year, get_available_years
        for yr in get_available_years():
            df = load_register_by_year(yr)
            if not df.empty and "client_name" in df.columns:
                clients.update(df["client_name"].dropna().unique().tolist())
    except: pass
    try:
        from modules_data import load_tenders
        for t in load_tenders():
            if t.get("client_name"): clients.add(t["client_name"])
    except: pass
    try:
        from smart_accounts import load_outstanding
        df_out = load_outstanding()
        if not df_out.empty and "client_name" in df_out.columns:
            clients.update(df_out["client_name"].dropna().unique().tolist())
    except: pass
    try:
        import json, os
        QUOTE_LOG = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations\quote_log.json"
        if os.path.exists(QUOTE_LOG):
            with open(QUOTE_LOG, encoding='utf-8') as f:
                for q in json.load(f):
                    if q.get("client"): clients.add(q["client"])
    except: pass
    return sorted([c for c in clients if c and str(c).strip() not in ("nan","None","")])


# ══════════════════════════════════════════════════════════════
# CROSS-DESK NOTIFICATION SYSTEM
# ══════════════════════════════════════════════════════════════
_CDN_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\cross_desk_notifications.json"

def _cdn_load() -> list:
    try:
        if os.path.exists(_CDN_FILE):
            with open(_CDN_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except: pass
    return []

def _cdn_save(notifs: list):
    try:
        os.makedirs(os.path.dirname(_CDN_FILE), exist_ok=True)
        with open(_CDN_FILE, "w", encoding="utf-8") as f:
            json.dump(notifs, f, indent=2, ensure_ascii=False, default=str)
    except: pass

def add_cross_notif(from_desk: str, to_desks: list, ntype: str, title: str, message: str, data: dict = {}):
    """Write a cross-desk notification."""
    notifs = _cdn_load()
    nid = f"CDN_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{len(notifs):03d}"
    notifs.append({
        "id":         nid,
        "from_desk":  from_desk,
        "to_desks":   to_desks,
        "type":       ntype,
        "title":      title,
        "message":    message,
        "data":       data,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "read_by":    [],
    })
    _cdn_save(notifs)

def get_unread_notifs(role: str) -> list:
    """Return unread notifications for this role."""
    return [n for n in _cdn_load()
            if role in n.get("to_desks", []) and role not in n.get("read_by", [])]

def mark_notif_read(nid: str, role: str):
    notifs = _cdn_load()
    for n in notifs:
        if n["id"] == nid and role not in n.get("read_by", []):
            n.setdefault("read_by", []).append(role)
    _cdn_save(notifs)


def client_selectbox(label: str, key: str, default: str = "", col=None) -> str:
    """
    Dropdown of known clients + 'Add New' option (outside forms — dynamic).
    Returns the selected or typed client name.
    """
    container = col if col else st
    clients   = get_client_list()
    opts      = ["-- Select Client --"] + clients + ["➕ Add New Client"]
    idx = 0
    if default and default in clients:
        idx = clients.index(default) + 1
    sel = container.selectbox(label, opts, index=idx, key=f"{key}_dd")
    if sel in ("-- Select Client --", "➕ Add New Client"):
        typed = container.text_input(
            "Type new client name:" if sel == "➕ Add New Client" else "Or type name:",
            value=default if sel == "-- Select Client --" else "",
            placeholder="Enter client name...",
            key=f"{key}_new",
        )
        return typed
    return sel


def client_selectbox_form(label: str, key: str, default: str = "", container=None) -> str:
    """
    Client dropdown for use inside st.form — always shows both selectbox and text input.
    Text input takes priority if filled; otherwise selectbox value is used.
    """
    c = container if container else st
    clients = get_client_list()
    opts = ["-- Select Client --"] + clients
    idx = 0
    if default and default in clients:
        idx = clients.index(default) + 1
    sel     = c.selectbox(label, opts, index=idx, key=f"{key}_dd")
    typed   = c.text_input("Or type new client name:", key=f"{key}_new",
                            placeholder="Leave blank to use dropdown selection above")
    return typed.strip() if typed.strip() else (sel if sel != "-- Select Client --" else "")

def get_upcoming_tenders(df2):
    if df2.empty or "deadline" not in df2.columns: return pd.DataFrame()
    df2c = df2.copy()
    df2c["deadline"] = pd.to_datetime(df2c["deadline"], errors="coerce")
    today = pd.Timestamp("today").normalize()
    return df2c[(df2c["deadline"]>=today)&(df2c["deadline"]<=today+timedelta(days=3))&(df2c.get("po_received",False)==False)]

# ── LOGIN ─────────────────────────────────────────────────────
def show_login():
    st.markdown("""
    <style>
    [data-testid="stAppViewContainer"]{background:linear-gradient(135deg,#052e16 0%,#14532d 40%,#166534 70%,#052e16 100%) !important;}
    [data-testid="stHeader"]{display:none !important;}
    .login-box{background:rgba(255,255,255,0.05);backdrop-filter:blur(20px);border:1px solid rgba(255,255,255,0.1);border-radius:24px;padding:2.5rem 2.8rem;width:100%;max-width:420px;}
    .login-brand{text-align:center;margin-bottom:1.5rem;}
    .login-brand h1{color:#fff;font-size:1.8rem;font-weight:500;margin:0.5rem 0 0.2rem;}
    .login-brand p{color:#86efac;font-size:0.75rem;letter-spacing:2px;text-transform:uppercase;margin:0;}
    .login-divider{height:1px;background:rgba(255,255,255,0.1);margin:1.2rem 0;}
    .login-features{display:flex;justify-content:center;gap:1.5rem;margin-top:1.5rem;}
    .lf-item{text-align:center;color:rgba(255,255,255,0.4);font-size:0.7rem;}
    .lf-icon{font-size:1.2rem;display:block;margin-bottom:3px;}
    </style>
    """, unsafe_allow_html=True)

    _,col,_ = st.columns([1,1.2,1])
    with col:
        st.markdown('<div class="login-box">', unsafe_allow_html=True)
        if LOGO_B64:
            st.markdown(f"""<div class="login-brand">
                <img src="data:image/png;base64,{LOGO_B64}" style="width:80px;height:80px;object-fit:contain;border-radius:50%;border:2px solid rgba(74,222,128,0.3);">
                <h1>Permaweld AI</h1><p>Intelligence Dashboard</p></div>""", unsafe_allow_html=True)
        else:
            st.markdown("""<div class="login-brand">
                <div style="font-size:3rem;">⚙️</div>
                <h1>Permaweld AI</h1><p>Intelligence Dashboard</p></div>""", unsafe_allow_html=True)

        st.markdown('<div class="login-divider"></div>', unsafe_allow_html=True)
        username = st.text_input("Username", placeholder="Enter username", label_visibility="collapsed", key="li_user")
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        password = st.text_input("Password", type="password", placeholder="Enter password", label_visibility="collapsed", key="li_pass")
        st.markdown("<div style='height:14px'></div>", unsafe_allow_html=True)

        if st.button("Sign In →", use_container_width=True, type="primary", key="li_btn"):
            if username in USERS and USERS[username]["password"] == _hash(password):
                role_defaults = {"md":"overview","desk1":"sales","desk2":"tender","desk3":"accounts","desk4":"stock"}
                user_role    = USERS[username]["role"]
                default_page = role_defaults.get(user_role, "overview")
                _save_login(username, user_role, USERS[username].get("name",""), "success")
                st.session_state.update({"logged_in":True,"user":USERS[username],"role":user_role,"active_page":default_page})
                st.rerun()
            else:
                name = USERS[username].get("name","Unknown") if username in USERS else "Unknown"
                role = USERS[username].get("role","unknown") if username in USERS else "unknown"
                _save_login(username, role, name, "failed")
                st.error("Invalid credentials")

        st.markdown("""<div class="login-features">
            <div class="lf-item"><span class="lf-icon">🤖</span>AI Agents</div>
            <div class="lf-item"><span class="lf-icon">📊</span>Analytics</div>
            <div class="lf-item"><span class="lf-icon">🔒</span>Secure</div>
            <div class="lf-item"><span class="lf-icon">⚡</span>Live Data</div>
        </div>""", unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

# ── SIDEBAR ───────────────────────────────────────────────────
def show_sidebar(user, role, df1, df2, df3):
    od_pct      = df3["od_used"].sum()/df3["od_limit"].sum()*100 if not df3.empty and "od_limit" in df3.columns and df3["od_limit"].sum()>0 else 0
    overdue_cnt = len(df3[df3["payment_status"]=="overdue"]) if not df3.empty and "payment_status" in df3.columns else 0
    oos_cnt     = len(df1[df1["stock_status"]=="out_of_stock"]) if not df1.empty and "stock_status" in df1.columns else 0
    upcoming    = get_upcoming_tenders(df2) if not df2.empty else pd.DataFrame()
    alert_n     = count_alerts(od_pct, overdue_cnt, oos_cnt, len(upcoming))
    alert_n    += len(get_unread_notifs(role))
    alert_lbl   = f"🔔 Alerts {'🔴' if alert_n>0 else '✅'} ({alert_n})"
    with st.sidebar:
        if LOGO_B64:
            st.markdown(f'<div class="sidebar-logo"><img src="data:image/png;base64,{LOGO_B64}" alt="Permaweld"><h1>Permaweld AI</h1><p>Intelligence Dashboard</p></div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="sidebar-logo"><div style="font-size:2rem">🔧</div><h1>Permaweld AI</h1><p>Intelligence Dashboard</p></div>', unsafe_allow_html=True)
        icon = ROLE_ICONS.get(role,"👤")
        st.markdown(f'<div class="user-card"><div style="font-size:1.5rem">{icon}</div><div class="uname">{user["name"]}</div><div class="urole">{user["desk"]}</div></div>', unsafe_allow_html=True)
        st.markdown('<div class="nav-label">Navigation</div>', unsafe_allow_html=True)
        pages_map = {
            "md":    [("🏠","Overview","overview"),("📦","Sales","sales"),("📝","Tender","tender"),
                      ("💳","Accounts","accounts"),("📊","Stock","stock"),("💹","Finance","finance"),
                      ("📈","Analytics","analytics"),("🔍","Global Search","search"),
                      ("👤","Client Profile","client_profile"),
                      ("🗓️","Visit Tracker","visit_tracker"),
                      ("📋","Quotation","quotation"),
                      ("📄","Doc Reader","doc_reader"),
                      ("🧠","AI Command Center","ai_command"),
                      ("🎨","Presentation","presentation"),
                      ("🔌","Tally Connect","tally_connect"),
                      ("🏢","Tally Intelligence","tally"),
                      ("💡","Financial AI","financial_ai"),
                      ("📊","Quarter Analysis","quarter"),
                      ("🚢","Import Planning","import_plan"),
                      ("🔴","Live Sync","live_sync"),
                      ("🔮","AI Forecasting","forecasting"),
                      ("➕","Data Entry","data_entry"),("🤖","AI Analysis","ai_analysis"),
                      ("🔮","AI Predictions","ai_predictions"),("📧","Gmail","gmail"),
                      (alert_lbl,"","alerts"),("📄","PDF Reports","pdf"),
                      ("💾","Backup","backup"),("👥","Users","users")],
            "desk1": [("📦","Sales","sales"),("🔍","Search","search"),("🗓️","Visit Tracker","visit_tracker"),("📋","Quotation","quotation"),("📄","Doc Reader","doc_reader"),("➕","Data Entry","data_entry"),("📧","Gmail","gmail"),("🤖","AI Analysis","ai_analysis"),(alert_lbl,"","alerts")],
            "desk2": [("📝","Tender","tender"),("🔍","Search","search"),("📋","Quotation","quotation"),("📄","Doc Reader","doc_reader"),("➕","Data Entry","data_entry"),("📧","Gmail","gmail"),("🤖","AI Analysis","ai_analysis"),(alert_lbl,"","alerts")],
            "desk3": [("💳","Accounts","accounts"),("🔍","Search","search"),("📄","Doc Reader","doc_reader"),("➕","Data Entry","data_entry"),("📧","Gmail","gmail"),("💰","Finance Update","finance_update"),("💹","Finance","finance"),("🤖","AI Analysis","ai_analysis"),(alert_lbl,"","alerts")],
            "desk4": [("📊","Stock","stock"),("➕","Data Entry","data_entry"),(alert_lbl,"","alerts")],
        }
        for ic,label,pk in pages_map.get(role,[]):
            btn_label = ic if not label else f"{ic}  {label}"
            is_active = st.session_state.active_page == pk
            if st.button(btn_label, key=f"nav_{pk}", use_container_width=True, type="primary" if is_active else "secondary"):
                st.session_state.active_page = pk
                st.rerun()
        if role == "md":
            st.markdown("---")
            st.markdown('<div class="nav-label">Quick Stats</div>', unsafe_allow_html=True)
            won=len(df1[df1["status"]=="won"]) if not df1.empty and "status" in df1.columns else 0
            total=len(df1) or 1
            out=df3["outstanding_amount"].sum() if not df3.empty and "outstanding_amount" in df3.columns else 0
            c1,c2=st.columns(2)
            c1.metric("Win",f"{won/total*100:.0f}%")
            c2.metric("Due",f"Rs{out/100000:.1f}L")
        st.markdown("---")

        # ── Change Password ───────────────────────────────────
        with st.expander("🔐 Change Password"):
            old_pwd  = st.text_input("Current Password:", type="password", key="old_pwd")
            new_pwd  = st.text_input("New Password:",     type="password", key="new_pwd")
            conf_pwd = st.text_input("Confirm Password:", type="password", key="conf_pwd")
            if st.button("✅ Update Password", use_container_width=True, key="change_pwd_btn"):
                if not old_pwd or not new_pwd or not conf_pwd:
                    st.error("⚠️ Please fill all fields!")
                elif USERS[st.session_state.user.get("role","md")]["password"] != _hash(old_pwd):
                    st.error("❌ Current password is incorrect!")
                elif new_pwd != conf_pwd:
                    st.error("❌ Passwords do not match!")
                elif len(new_pwd) < 6:
                    st.error("⚠️ Password must be at least 6 characters!")
                else:
                    # Update in session only (edit the file for permanent change)
                    current_role = st.session_state.user.get("role","md")
                    USERS[current_role]["password"] = _hash(new_pwd)
                    st.success("✅ Password updated! Valid until dashboard restart.")
                    st.caption("⚠️ Contact admin for permanent password change.")

        if st.button("🔄  Refresh Data", use_container_width=True, key="refresh_btn"):
            st.cache_data.clear()
            st.rerun()

        if st.button("🚪  Logout", use_container_width=True, key="logout_btn"):
            for k in ["logged_in","user","role","active_page"]:
                st.session_state[k] = False if k=="logged_in" else None
            st.rerun()

# ════════════════════════════════════════════════════════════
# OVERVIEW — Complete Real Data
# ════════════════════════════════════════════════════════════
@st.cache_data(ttl=300)
def _load_overview_data(sel_year: str):
    result = {"sales_reg": pd.DataFrame(), "billing": pd.DataFrame(),
              "stock_summ": {}, "tender_df": pd.DataFrame(), "out_df": pd.DataFrame()}
    try:
        from utils.sales_loader import load_register_by_year
        result["sales_reg"] = load_register_by_year(sel_year)
    except: pass
    try:
        result["billing"] = load_billing()
    except: pass
    try:
        from utils.stock_loader import get_stock_summary
        result["stock_summ"] = get_stock_summary()
    except: pass
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if frames: result["tender_df"] = pd.concat(frames, ignore_index=True)
    except: pass
    try:
        from smart_accounts import load_outstanding as _lo
        result["out_df"] = _dedup_df(_lo())
    except:
        try:
            from utils.outstanding_loader import load_outstanding
            out_data = load_outstanding()
            result["out_df"] = _dedup_df(out_data.get("sheet1", pd.DataFrame()))
        except: pass
    return result

def show_overview(df1=None,df2=None,df3=None):
    ph("👑 Demo Person 02 Overview","Complete business snapshot — Sales, Billing, Tender, Outstanding, Stock")

    # ── Year Selector ──────────────────────────────────────────
    try:
        from utils.sales_loader import get_available_years, load_register_by_year
        available_years = get_available_years()
    except:
        available_years = ["2023-24"]

    c1,_ = st.columns([2,5])
    sel_year = c1.selectbox("📅 Financial Year:", available_years,
                             index=len(available_years)-1,
                             key="overview_year_sel")

    # ── Load all real data (cached 5 min) ─────────────────────
    _ov = _load_overview_data(sel_year)
    sales_reg  = _ov["sales_reg"]
    billing    = _ov["billing"]
    stock_summ = _ov["stock_summ"]
    tender_df  = _ov["tender_df"]
    out_df     = _ov["out_df"]

    # ── KPIs ──────────────────────────────────────────────────
    # Sales
    sales_reg = sales_reg.loc[:, ~sales_reg.columns.duplicated()] if not sales_reg.empty else sales_reg
    total_rev   = pd.to_numeric(sales_reg.get("gross_total",   pd.Series()), errors="coerce").sum()
    total_cl    = sales_reg["client_name"].dropna().nunique() if "client_name" in sales_reg.columns else 0
    total_tx    = len(sales_reg)

    # Billing
    total_billed    = pd.to_numeric(billing.get("invoice_amount",     pd.Series()), errors="coerce").sum()
    total_collected = pd.to_numeric(billing.get("payment_received",   pd.Series()), errors="coerce").sum()
    total_out_bill  = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum()
    pending_inv     = len(billing[billing["payment_status"]=="pending"]) if "payment_status" in billing.columns else 0

    # Tender
    total_tenders = len(tender_df)
    po_received   = 0
    if not tender_df.empty and "po_status" in tender_df.columns:
        po_received = len(tender_df[tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)])
    tender_value  = pd.to_numeric(tender_df.get("tender_value", pd.Series()), errors="coerce").sum() if not tender_df.empty else 0

    # Outstanding (aging)
    total_outstanding = 0
    if not out_df.empty and "total_outstanding" in out_df.columns:
        total_outstanding = pd.to_numeric(out_df["total_outstanding"], errors="coerce").sum()
    elif total_out_bill > 0:
        total_outstanding = total_out_bill

    # Stock
    oos_count = stock_summ.get("out_of_stock", 0)
    low_count = stock_summ.get("low_stock", 0)
    if not isinstance(oos_count, int): oos_count = len(oos_count) if oos_count else 0
    if not isinstance(low_count, int): low_count = len(low_count) if low_count else 0

    # ── PREMIUM DARK METRIC CARDS ─────────────────────────────
    st.markdown(f"""
    <style>
    .pm-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:1.2rem;}}
    .pm-card{{border-radius:16px;padding:1.2rem 1.4rem;position:relative;overflow:hidden;border:1px solid rgba(255,255,255,0.08);}}
    .pm-card.green{{background:linear-gradient(135deg,#052e16,#14532d);}}
    .pm-card.blue{{background:linear-gradient(135deg,#0c1445,#1e3a8a);}}
    .pm-card.orange{{background:linear-gradient(135deg,#431407,#9a3412);}}
    .pm-card.red{{background:linear-gradient(135deg,#2d0a0a,#7f1d1d);}}
    .pm-label{{font-size:0.68rem;color:rgba(255,255,255,0.5);text-transform:uppercase;letter-spacing:1px;margin-bottom:6px;}}
    .pm-value{{font-size:1.7rem;font-weight:600;color:#fff;font-family:'Space Grotesk',sans-serif;line-height:1.1;}}
    .pm-delta{{font-size:0.72rem;margin-top:6px;}}
    .pm-delta.up{{color:#4ade80;}}
    .pm-delta.dn{{color:#f87171;}}
    .pm-glow{{position:absolute;bottom:-20px;right:-20px;width:80px;height:80px;border-radius:50%;opacity:0.15;}}
    .pm-card.green .pm-glow{{background:#22c55e;}}
    .pm-card.blue  .pm-glow{{background:#3b82f6;}}
    .pm-card.orange .pm-glow{{background:#f97316;}}
    .pm-card.red   .pm-glow{{background:#ef4444;}}
    .live-dot{{display:inline-block;width:7px;height:7px;border-radius:50%;background:#4ade80;animation:blink 2s infinite;margin-right:4px;vertical-align:middle;}}
    @keyframes blink{{0%,100%{{opacity:1;}}50%{{opacity:0.3;}}}}
    </style>

    <div class="pm-grid">
        <div class="pm-card green">
            <div class="pm-label">Total Revenue</div>
            <div class="pm-value">{fmt_inr(total_rev)}</div>
            <div class="pm-delta up">↑ {total_tx} transactions</div>
            <div class="pm-glow"></div>
        </div>
        <div class="pm-card blue">
            <div class="pm-label">Outstanding</div>
            <div class="pm-value">{fmt_inr(total_outstanding)}</div>
            <div class="pm-delta dn">{pending_inv} pending invoices</div>
            <div class="pm-glow"></div>
        </div>
        <div class="pm-card orange">
            <div class="pm-label">Active Clients</div>
            <div class="pm-value">{total_cl}</div>
            <div class="pm-delta up">↑ {sel_year}</div>
            <div class="pm-glow"></div>
        </div>
        <div class="pm-card red">
            <div class="pm-label">Stock Alerts</div>
            <div class="pm-value">{oos_count + low_count}</div>
            <div class="pm-delta dn">{oos_count} out of stock</div>
            <div class="pm-glow"></div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── ROW 1: Sales KPIs ─────────────────────────────────────
    st.markdown('<div class="section-header">📦 Sales Overview</div>', unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("💰 Total Revenue",  fmt_inr(total_rev))
    c2.metric("🏢 Total Clients",  total_cl)
    c3.metric("📋 Transactions",   total_tx)
    top_cl_name = "N/A"
    if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns and not sales_reg.empty:
        t = sales_reg.groupby("client_name")["gross_total"].sum()
        if not t.empty: top_cl_name = str(t.idxmax())[:18]
    c4.metric("🏆 Top Client", top_cl_name)

    # ── PRODUCT-WISE REVENUE (TOP) ────────────────────────────
    st.markdown('<div class="section-header">📦 Product-wise Sales & Revenue</div>', unsafe_allow_html=True)
    c1,c2 = st.columns(2)
    with c1:
        if not sales_reg.empty and "product" in sales_reg.columns and "gross_total" in sales_reg.columns:
            prod_rev = sales_reg.groupby("product")["gross_total"].sum().nlargest(10).reset_index()
            prod_rev.columns = ["Product","Revenue"]
            prod_rev = prod_rev[prod_rev["Product"].str.lower() != "nan"]
            if not prod_rev.empty:
                fig_pr = go.Figure(go.Bar(
                    x=prod_rev["Revenue"],
                    y=prod_rev["Product"],
                    orientation="h",
                    marker=dict(
                        color=prod_rev["Revenue"],
                        colorscale=[[0,"#A5D6A7"],[0.5,"#2E7D32"],[1,"#1B5E20"]],
                        line=dict(color="rgba(255,255,255,0.1)", width=0.5),
                    ),
                    text=[fmt_inr(v) for v in prod_rev["Revenue"]],
                    textposition="outside",
                    textfont=dict(size=10, color="#1B5E20"),
                ))
                fig_pr.update_layout(**PL, height=340,
                    title=dict(text="Top Products by Revenue", font=dict(size=13, color="#1B5E20")),
                    xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                    yaxis=dict(showgrid=False),
                    bargap=0.3,
                )
                st.plotly_chart(fig_pr, use_container_width=True)
    with c2:
        if not sales_reg.empty and "product" in sales_reg.columns and "quantity" in sales_reg.columns:
            prod_qty = sales_reg.groupby("product")["quantity"].sum().nlargest(10).reset_index()
            prod_qty.columns = ["Product","Quantity"]
            prod_qty = prod_qty[prod_qty["Product"].str.lower() != "nan"]
            if not prod_qty.empty:
                fig_pq = go.Figure(go.Bar(
                    x=prod_qty["Quantity"],
                    y=prod_qty["Product"],
                    orientation="h",
                    marker=dict(
                        color=prod_qty["Quantity"],
                        colorscale=[[0,"#C8E6C9"],[0.5,"#43A047"],[1,"#1B5E20"]],
                        line=dict(color="rgba(255,255,255,0.1)", width=0.5),
                    ),
                    text=[f"{v:,.0f}" for v in prod_qty["Quantity"]],
                    textposition="outside",
                    textfont=dict(size=10, color="#1B5E20"),
                ))
                fig_pq.update_layout(**PL, height=340,
                    title=dict(text="Top Products by Quantity", font=dict(size=13, color="#1B5E20")),
                    xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                    yaxis=dict(showgrid=False),
                    bargap=0.3,
                )
                st.plotly_chart(fig_pq, use_container_width=True)

    # Product summary table
    if not sales_reg.empty and "product" in sales_reg.columns:
        prod_summary = sales_reg.groupby("product").agg(
            Revenue  = ("gross_total","sum"),
            Quantity = ("quantity","sum") if "quantity" in sales_reg.columns else ("gross_total","count"),
            Clients  = ("client_name","nunique") if "client_name" in sales_reg.columns else ("gross_total","count"),
            Orders   = ("gross_total","count")
        ).reset_index().sort_values("Revenue", ascending=False)
        prod_summary = prod_summary[prod_summary["product"].str.lower() != "nan"]
        prod_summary["Revenue"]  = prod_summary["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
        prod_summary["Quantity"] = prod_summary["Quantity"].apply(lambda x: f"{x:,.0f}")
        prod_summary.columns = ["Product","Revenue","Quantity","Unique Clients","Orders"]
        st.dataframe(prod_summary, use_container_width=True, hide_index=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── ROW 2: Billing KPIs ───────────────────────────────────
    st.markdown('<div class="section-header">💳 Billing & Collections</div>', unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("📄 Total Billed",     fmt_inr(total_billed))
    c2.metric("✅ Collected",        fmt_inr(total_collected))
    c3.metric("⚠️ Outstanding",      fmt_inr(total_out_bill), delta_color="inverse")
    c4.metric("🚨 Pending Invoices", pending_inv, delta_color="inverse" if pending_inv>0 else "normal")

    # ── ROW 3: Tender KPIs ────────────────────────────────────
    st.markdown('<div class="section-header">📝 Tender Status</div>', unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("📋 Total Tenders",  total_tenders)
    c2.metric("💰 Tender Value",   fmt_inr(tender_value))
    c3.metric("✅ PO Received",    po_received)
    c4.metric("📦 Pending Tenders",total_tenders - po_received, delta_color="inverse" if (total_tenders-po_received)>0 else "normal")

    # ── ROW 4: Outstanding + Stock ────────────────────────────
    st.markdown('<div class="section-header">⚠️ Outstanding & Stock</div>', unsafe_allow_html=True)
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("💸 Total Outstanding", fmt_inr(total_outstanding), delta_color="inverse")
    critical_cl = 0
    if not out_df.empty and "aging_category" in out_df.columns:
        critical_cl = len(out_df[out_df["aging_category"].str.contains("Critical", na=False)])
    c2.metric("🚨 Critical (>360d)", critical_cl, delta_color="inverse" if critical_cl>0 else "normal")
    c3.metric("❌ Out of Stock",     oos_count,   delta_color="inverse" if oos_count>0 else "normal")
    c4.metric("⚠️ Low Stock",        low_count,   delta_color="inverse" if low_count>0 else "normal")

    # ── Alert Banners ─────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    has_alert = False
    if oos_count > 0:
        st.markdown(f'<div class="alert-red">🚨 {oos_count} product(s) OUT OF STOCK!</div>', unsafe_allow_html=True); has_alert=True
    if critical_cl > 0:
        st.markdown(f'<div class="alert-red">🚨 {critical_cl} client(s) — Outstanding 360+ days!</div>', unsafe_allow_html=True); has_alert=True
    if pending_inv > 0:
        st.markdown(f'<div class="alert-amber">⚠️ {pending_inv} invoice(s) pending payment!</div>', unsafe_allow_html=True); has_alert=True
    if low_count > 0:
        st.markdown(f'<div class="alert-amber">⚠️ {low_count} product(s) low stock!</div>', unsafe_allow_html=True); has_alert=True
    if not has_alert:
        st.markdown('<div class="alert-green">✅ All systems healthy!</div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── CHARTS ROW 1 ──────────────────────────────────────────
    c1,c2,c3 = st.columns(3)

    with c1:
        if not sales_reg.empty and "date" in sales_reg.columns and "gross_total" in sales_reg.columns:
            reg2 = sales_reg.copy()
            reg2["month_num"] = reg2["date"].dt.to_period("M")
            reg2["month"]     = reg2["date"].dt.strftime("%b-%Y")
            monthly = reg2.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")
            fig = go.Figure()
            fig.add_trace(go.Scatter(
                x=monthly["month"], y=monthly["gross_total"],
                mode="lines+markers",
                fill="tozeroy",
                fillcolor="rgba(46,125,50,0.1)",
                line=dict(color="#2E7D32", width=2.5),
                marker=dict(size=6, color="#1B5E20", line=dict(color="white",width=1.5)),
                hovertemplate="<b>%{x}</b><br>Revenue: Rs %{y:,.0f}<extra></extra>"
            ))
            fig.update_layout(**PL, title="📈 Monthly Revenue",
                              xaxis_tickangle=-35, height=280,
                              xaxis=dict(showgrid=False),
                              yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
            st.plotly_chart(fig, use_container_width=True)

    with c2:
        if not billing.empty and "payment_status" in billing.columns:
            py = billing["payment_status"].value_counts().reset_index()
            py.columns = ["Status","Count"]
            fig2 = go.Figure(go.Pie(
                labels=py["Status"], values=py["Count"],
                hole=0.55,
                marker=dict(
                    colors=["#1B5E20","#C62828","#F57F17","#2196F3"],
                    line=dict(color="white", width=2)
                ),
                textfont=dict(size=11),
                hovertemplate="<b>%{label}</b><br>Count: %{value}<br>%{percent}<extra></extra>"
            ))
            fig2.update_layout(**PL, title="💳 Payment Status", height=280)
            st.plotly_chart(fig2, use_container_width=True)

    with c3:
        if not sales_reg.empty and "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
            top_c = sales_reg.groupby("client_name")["gross_total"].sum().nlargest(8).reset_index()
            top_c.columns = ["Client","Revenue"]
            fig3 = go.Figure(go.Bar(
                x=top_c["Revenue"], y=top_c["Client"],
                orientation="h",
                marker=dict(
                    color=top_c["Revenue"],
                    colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]],
                    line=dict(color="white", width=0.5)
                ),
                text=[fmt_inr(v) for v in top_c["Revenue"]],
                textposition="outside",
                textfont=dict(size=9, color="#1B5E20"),
                hovertemplate="<b>%{y}</b><br>Revenue: Rs %{x:,.0f}<extra></extra>"
            ))
            fig3.update_layout(**PL, title="🏆 Top Clients", height=280,
                               xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                               yaxis=dict(showgrid=False), bargap=0.25)
            st.plotly_chart(fig3, use_container_width=True)

    # ── CHARTS ROW 2 ──────────────────────────────────────────
    c1,c2 = st.columns(2)

    with c1:
        if not tender_df.empty and "po_status" in tender_df.columns:
            ps = tender_df["po_status"].value_counts().reset_index()
            ps.columns = ["Status","Count"]
            fig4 = go.Figure(go.Pie(
                labels=ps["Status"], values=ps["Count"],
                hole=0.55,
                marker=dict(
                    colors=GC[:len(ps)],
                    line=dict(color="white", width=2)
                ),
                textfont=dict(size=11),
                hovertemplate="<b>%{label}</b><br>%{value} tenders<extra></extra>"
            ))
            fig4.update_layout(**PL, title="📝 Tender PO Status", height=260)
            st.plotly_chart(fig4, use_container_width=True)

    with c2:
        # Outstanding aging bar
        if not out_df.empty:
            aging_cols = {
                "days_0_30":"<30d","days_30_60":"30-60d","days_60_90":"60-90d",
                "days_90_180":"90-180d","days_180_360":"180-360d","days_360_plus":">360d"
            }
            aging_totals = {}
            for col, label in aging_cols.items():
                if col in out_df.columns:
                    aging_totals[label] = pd.to_numeric(out_df[col], errors="coerce").sum()
            if aging_totals:
                ag_df = pd.DataFrame(list(aging_totals.items()), columns=["Period","Amount"])
                fig5 = px.bar(ag_df, x="Period", y="Amount",
                              title="⏰ Outstanding Aging",
                              color="Amount",
                              color_continuous_scale=["#2E7D32","#F57F17","#C62828"])
                fig5.update_layout(**PL, height=260, coloraxis_showscale=False)
                st.plotly_chart(fig5, use_container_width=True)

    # ── Top Outstanding Clients ───────────────────────────────
    if not billing.empty and "client_name" in billing.columns and "outstanding_amount" in billing.columns:
        pend = billing[pd.to_numeric(billing["outstanding_amount"], errors="coerce") > 0]
        if not pend.empty:
            st.markdown('<div class="section-header">🚨 Top Outstanding Clients</div>', unsafe_allow_html=True)
            top_out = pend.groupby("client_name")["outstanding_amount"].sum().nlargest(5)
            for client, amt in top_out.items():
                st.markdown(f'<div class="alert-red">🚨 <b>{client}</b> — Rs {float(amt):,.0f}</div>', unsafe_allow_html=True)

    # ── Stock Alerts ──────────────────────────────────────────
    if oos_count > 0 or low_count > 0:
        st.markdown('<div class="section-header">📦 Stock Alerts</div>', unsafe_allow_html=True)
        oos_items = stock_summ.get("out_of_stock", [])
        low_items = stock_summ.get("low_stock", [])
        if isinstance(oos_items, int):
            if oos_items > 0:
                st.markdown(f'<div class="alert-red">❌ {oos_items} products OUT OF STOCK!</div>', unsafe_allow_html=True)
        else:
            for item in oos_items:
                if isinstance(item, dict):
                    st.markdown(f'<div class="alert-red">❌ <b>{item.get("category","")}</b> — {item.get("product","")} OUT OF STOCK!</div>', unsafe_allow_html=True)
        if isinstance(low_items, int):
            if low_items > 0:
                st.markdown(f'<div class="alert-amber">⚠️ {low_items} products LOW in stock!</div>', unsafe_allow_html=True)
        else:
            for item in low_items:
                if isinstance(item, dict) and item.get("balance", 0) > 0:
                    st.markdown(f'<div class="alert-amber">⚠️ <b>{item.get("category","")}</b> — {item.get("product","")} Low (Bal: {item.get("balance",0)})</div>', unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════
# SALES — Direct Excel Load (No Loader Needed)
# ════════════════════════════════════════════════════════════
def show_sales(df1=None):
    ph("📦 Sales Dashboard","Client, Salesperson & Product Analysis")

    # ── Year Selector ──────────────────────────────────────────
    try:
        from utils.sales_loader import get_available_years, load_register_by_year, load_salesperson_data, load_group_sales
        available_years = get_available_years()
    except:
        available_years = ["2023-24"]

    c1,c2 = st.columns([2,5])
    sel_year = c1.selectbox("📅 Select Year:", available_years,
                             index=len(available_years)-1,
                             key="sales_year_sel")

    with st.spinner("Loading sales data..."):
        try:
            from utils.sales_loader import load_register_by_year, load_salesperson_data, load_group_sales
            reg = load_register_by_year(sel_year)
            sp  = load_salesperson_data(sel_year)
            grp = load_group_sales(sel_year)
        except:
            reg = _load_register(sheet_name=sel_year)
            sp  = _load_salesperson()
            grp = _load_group()

    st.markdown(f'<div class="alert-green">📊 Showing data for: <b>{sel_year}</b></div>',
                unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)

    # ── KPIs ──────────────────────────────────────────────────────────────────
    reg = reg.loc[:, ~reg.columns.duplicated()] if not reg.empty else reg
    total_rev = pd.to_numeric(reg["gross_total"], errors="coerce").sum() if "gross_total" in reg.columns else 0
    total_cl  = reg["client_name"].dropna().nunique() if "client_name" in reg.columns else 0
    total_tx  = len(reg)
    top_cl    = "N/A"
    if "client_name" in reg.columns and "gross_total" in reg.columns and not reg.empty:
        t = reg.groupby("client_name")["gross_total"].sum()
        if not t.empty: top_cl = str(t.idxmax())
    top_sp = "N/A"
    if not grp.empty:
        sp_col  = next((c for c in grp.columns if any(k in c.lower() for k in ["person","area","salesman"])), None)
        val_col = next((c for c in grp.columns if any(k in c.lower() for k in ["total sales","total","sales"])), None)
        if sp_col and val_col:
            g = grp.copy(); g[val_col] = pd.to_numeric(g[val_col], errors="coerce").fillna(0)
            g = g[g[sp_col].notna()]
            g = g[~g[sp_col].astype(str).str.lower().str.contains("grand total|total|nan")]
            if not g.empty: top_sp = str(g.loc[g[val_col].idxmax(), sp_col])

    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("💰 Revenue",      fmt_inr(total_rev))
    c2.metric("🏢 Clients",      total_cl)
    c3.metric("📋 Transactions", total_tx)
    c4.metric("🏆 Top Client",   str(top_cl)[:20])
    c5.metric("👤 Top SP",       str(top_sp)[:15])
    st.markdown("<br>", unsafe_allow_html=True)

    tab1,tab2,tab3,tab4,tab5,tab6,tab_inv,tab_ppt,tab_pdf = st.tabs([
        "📊 Overview","🏢 Client-wise","👤 Salesperson","📅 Month-wise",
        "📦 Product-wise","📋 All Data","🧾 Invoices","🎨 Presentation","📄 PDF Report"
    ])

    # ── TAB 1: Overview ───────────────────────────────────────────────────────
    with tab1:
        # ── Premium KPI Cards ─────────────────────────────────
        st.markdown(f"""
        <style>
        .s-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:1rem;}}
        .s-card{{border-radius:14px;padding:1.1rem 1.3rem;position:relative;overflow:hidden;border:1px solid rgba(255,255,255,0.08);}}
        .s-card.g{{background:linear-gradient(135deg,#052e16,#14532d);}}
        .s-card.b{{background:linear-gradient(135deg,#0c1445,#1e3a8a);}}
        .s-card.o{{background:linear-gradient(135deg,#431407,#9a3412);}}
        .s-card.p{{background:linear-gradient(135deg,#2d0a4f,#5b21b6);}}
        .s-lbl{{font-size:0.68rem;color:rgba(255,255,255,0.5);text-transform:uppercase;letter-spacing:1px;margin-bottom:5px;}}
        .s-val{{font-size:1.5rem;font-weight:600;color:#fff;line-height:1.1;}}
        .s-sub{{font-size:0.7rem;margin-top:5px;color:rgba(255,255,255,0.4);}}
        .s-glow{{position:absolute;bottom:-15px;right:-15px;width:70px;height:70px;border-radius:50%;opacity:0.12;}}
        .s-card.g .s-glow{{background:#22c55e;}}
        .s-card.b .s-glow{{background:#3b82f6;}}
        .s-card.o .s-glow{{background:#f97316;}}
        .s-card.p .s-glow{{background:#a855f7;}}
        </style>
        <div class="s-grid">
            <div class="s-card g">
                <div class="s-lbl">Total Revenue</div>
                <div class="s-val">{fmt_inr(total_rev)}</div>
                <div class="s-sub">{total_tx} transactions</div>
                <div class="s-glow"></div>
            </div>
            <div class="s-card b">
                <div class="s-lbl">Total Clients</div>
                <div class="s-val">{total_cl}</div>
                <div class="s-sub">Active this year</div>
                <div class="s-glow"></div>
            </div>
            <div class="s-card o">
                <div class="s-lbl">Top Client</div>
                <div class="s-val" style="font-size:1rem;">{str(top_cl)[:20]}</div>
                <div class="s-sub">Highest revenue</div>
                <div class="s-glow"></div>
            </div>
            <div class="s-card p">
                <div class="s-lbl">Year</div>
                <div class="s-val">{sel_year}</div>
                <div class="s-sub">Financial Year</div>
                <div class="s-glow"></div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # ── Charts Row 1 ──────────────────────────────────────
        c1,c2,c3 = st.columns(3)

        with c1:
            # Monthly Revenue — Premium area chart
            if not reg.empty and "date" in reg.columns and "gross_total" in reg.columns:
                reg2 = reg.copy()
                reg2["month_num"] = reg2["date"].dt.to_period("M")
                reg2["month"]     = reg2["date"].dt.strftime("%b-%Y")
                monthly = reg2.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")
                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    x=monthly["month"], y=monthly["gross_total"],
                    mode="lines+markers", fill="tozeroy",
                    fillcolor="rgba(46,125,50,0.15)",
                    line=dict(color="#2E7D32", width=2.5),
                    marker=dict(size=6, color="#1B5E20", line=dict(color="white",width=1.5)),
                    hovertemplate="<b>%{x}</b><br>Rs %{y:,.0f}<extra></extra>"
                ))
                fig.update_layout(**PL, height=280, title="Monthly Revenue",
                                  xaxis=dict(showgrid=False, tickangle=-35),
                                  yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                st.plotly_chart(fig, use_container_width=True)

        with c2:
            # Top clients — horizontal bar
            if not reg.empty and "client_name" in reg.columns and "gross_total" in reg.columns:
                top_c = reg.groupby("client_name")["gross_total"].sum().nlargest(8).reset_index()
                fig2 = go.Figure(go.Bar(
                    x=top_c["gross_total"], y=top_c["client_name"],
                    orientation="h",
                    marker=dict(color=top_c["gross_total"],
                               colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]]),
                    text=[fmt_inr(v) for v in top_c["gross_total"]],
                    textposition="outside", textfont=dict(size=9),
                    hovertemplate="<b>%{y}</b><br>Rs %{x:,.0f}<extra></extra>"
                ))
                fig2.update_layout(**PL, height=280, title="Top 8 Clients",
                                   xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                                   yaxis=dict(showgrid=False), bargap=0.25)
                st.plotly_chart(fig2, use_container_width=True)

        with c3:
            # Product mix pie
            if not reg.empty and "product" in reg.columns and "gross_total" in reg.columns:
                prod_df = reg[reg["product"].str.strip() != ""].groupby("product")["gross_total"].sum().nlargest(6).reset_index()
                if not prod_df.empty:
                    fig3 = go.Figure(go.Pie(
                        labels=prod_df["product"], values=prod_df["gross_total"],
                        hole=0.55,
                        marker=dict(colors=GC[:len(prod_df)], line=dict(color="white",width=2)),
                        hovertemplate="<b>%{label}</b><br>Rs %{value:,.0f}<extra></extra>"
                    ))
                    fig3.update_layout(**PL, height=280, title="Product Mix")
                    st.plotly_chart(fig3, use_container_width=True)
            elif not grp.empty:
                prod_cols = [c for c in grp.columns if c.upper() in ["OMEGA","MAGNA","TLV","CTRL","CM","VALV","VELPLEX"]]
                if prod_cols:
                    for pc in prod_cols: grp[pc] = pd.to_numeric(grp[pc], errors="coerce").fillna(0)
                    prod_total = {pc: grp[pc].sum() for pc in prod_cols if grp[pc].sum() > 0}
                    if prod_total:
                        prod_df = pd.DataFrame(list(prod_total.items()), columns=["Product","Sales"])
                        fig3 = go.Figure(go.Pie(
                            labels=prod_df["Product"], values=prod_df["Sales"],
                            hole=0.55, marker=dict(colors=GC[:len(prod_df)], line=dict(color="white",width=2))
                        ))
                        fig3.update_layout(**PL, height=280, title="Product Mix")
                        st.plotly_chart(fig3, use_container_width=True)

        # ── Charts Row 2 ──────────────────────────────────────
        c1,c2 = st.columns(2)

        with c1:
            # Quarter comparison
            if not reg.empty and "date" in reg.columns and "gross_total" in reg.columns:
                reg3 = reg.copy()
                reg3["quarter"] = reg3["date"].dt.quarter.map({1:"Q1 (Apr-Jun)",2:"Q2 (Jul-Sep)",3:"Q3 (Oct-Dec)",4:"Q4 (Jan-Mar)"})
                qtr = reg3.groupby("quarter")["gross_total"].sum().reset_index()
                fig4 = go.Figure(go.Bar(
                    x=qtr["quarter"], y=qtr["gross_total"],
                    marker=dict(color=qtr["gross_total"],
                               colorscale=[[0,"#C8E6C9"],[1,"#1B5E20"]]),
                    text=[fmt_inr(v) for v in qtr["gross_total"]],
                    textposition="outside", textfont=dict(size=10)
                ))
                fig4.update_layout(**PL, height=260, title="Quarterly Performance",
                                   xaxis=dict(showgrid=False),
                                   yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                st.plotly_chart(fig4, use_container_width=True)

        with c2:
            # Salesperson if available
            if not grp.empty:
                sp_col  = next((c for c in grp.columns if any(k in c.lower() for k in ["person","area","salesman"])), None)
                val_col = next((c for c in grp.columns if any(k in c.lower() for k in ["total sales","total","sales"])), None)
                if sp_col and val_col:
                    g = grp.copy()
                    g[val_col] = pd.to_numeric(g[val_col], errors="coerce").fillna(0)
                    g = g[g[sp_col].notna()]
                    g = g[~g[sp_col].astype(str).str.lower().str.contains("grand total|total|nan")]
                    fig5 = go.Figure(go.Bar(
                        x=g[sp_col], y=g[val_col],
                        marker=dict(color=g[val_col],
                                   colorscale=[[0,"#C8E6C9"],[1,"#1B5E20"]]),
                        text=[fmt_inr(v) for v in g[val_col]],
                        textposition="outside", textfont=dict(size=9)
                    ))
                    fig5.update_layout(**PL, height=260, title="Salesperson Revenue",
                                       xaxis=dict(showgrid=False, tickangle=-20),
                                       yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                    st.plotly_chart(fig5, use_container_width=True)

    # ── TAB 2: Client-wise ────────────────────────────────────────────────────
    with tab2:
        if not reg.empty and "client_name" in reg.columns and "gross_total" in reg.columns:
            client_df = reg.groupby("client_name")["gross_total"].sum().reset_index()
            client_df.columns = ["Client","Revenue"]
            client_df = client_df.sort_values("Revenue", ascending=False)

            # Top 15 bar chart
            top15 = client_df.head(15)
            fig4 = go.Figure(go.Bar(
                x=top15["Revenue"], y=top15["Client"],
                orientation="h",
                marker=dict(color=top15["Revenue"],
                           colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]]),
                text=[fmt_inr(v) for v in top15["Revenue"]],
                textposition="outside", textfont=dict(size=9),
                hovertemplate="<b>%{y}</b><br>Rs %{x:,.0f}<extra></extra>"
            ))
            fig4.update_layout(**PL, height=420, title="Top 15 Clients by Revenue",
                               xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                               yaxis=dict(showgrid=False), bargap=0.2)
            st.plotly_chart(fig4, use_container_width=True)

            search = st.text_input("🔍 Search client:", key="sales_cl_search")
            filtered = client_df[client_df["Client"].str.contains(search, case=False, na=False)] if search else client_df
            st.dataframe(filtered, use_container_width=True, hide_index=True)
            st.caption(f"Total: {len(filtered)} clients | Revenue: {fmt_inr(filtered['Revenue'].sum())}")
        else:
            st.warning("Sales data not found.")

    # ── TAB 3: Salesperson / Territory Analysis ────────────────────────────────
    with tab3:
        if reg.empty:
            st.warning("No sales data loaded.")
        else:
            # ── Determine grouping column ──────────────────────
            # Priority: salesperson col → narration (territory) → product
            _sp_col_name = None
            _sp_label    = "Salesperson"

            if "salesperson" in reg.columns:
                _sp_vals = reg["salesperson"].astype(str).str.strip().replace({"nan":"","None":"","none":""})
                if (_sp_vals != "").sum() > 0:
                    _sp_col_name = "salesperson"
                    _sp_label    = "Salesperson"

            if not _sp_col_name and "narration" in reg.columns:
                _nar_vals = reg["narration"].astype(str).str.strip().replace({"nan":"","None":""})
                if (_nar_vals != "").sum() > 0:
                    _sp_col_name = "narration"
                    _sp_label    = "Territory / Area"

            if not _sp_col_name:
                st.info("ℹ️ Salesperson data is not available for this year. Please add a 'Sales Person' column in your Excel sheet to see salesperson-wise reports.")
                if "narration" in reg.columns:
                    st.caption("Tip: Narration column found but has no data for this year.")
            else:
                sp_reg = reg.copy()
                sp_reg["_grp"] = sp_reg[_sp_col_name].astype(str).str.strip()
                sp_reg["_grp"] = sp_reg["_grp"].replace({"nan":"","None":"","none":""})
                sp_reg = sp_reg[sp_reg["_grp"] != ""]

                if "salesperson" not in sp_reg.columns:
                    sp_reg["salesperson"] = sp_reg["_grp"]

                sp_summary = sp_reg.groupby("_grp")["gross_total"].agg(
                    Revenue="sum", Transactions="count"
                ).reset_index().rename(columns={"_grp": _sp_label}).sort_values("Revenue", ascending=False)

                # ── KPI cards ─────────────────────────────────
                st.markdown(f"**👥 {_sp_label} Performance — {sel_year}:**")
                _top_n = min(5, len(sp_summary))
                if _top_n > 0:
                    cols_m = st.columns(_top_n)
                    for i, (_, row) in enumerate(sp_summary.head(_top_n).iterrows()):
                        cols_m[i].metric(
                            str(row[_sp_label])[:18],
                            fmt_inr(float(row["Revenue"])),
                            f"{int(row['Transactions'])} orders"
                        )
                st.markdown("<br>", unsafe_allow_html=True)

                # ── Charts ────────────────────────────────────
                c1, c2 = st.columns(2)
                with c1:
                    fig_sp = go.Figure(go.Bar(
                        x=sp_summary[_sp_label],
                        y=sp_summary["Revenue"],
                        marker=dict(color=sp_summary["Revenue"],
                                   colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]],
                                   line=dict(color="white",width=0.5)),
                        text=[fmt_inr(v) for v in sp_summary["Revenue"]],
                        textposition="outside", textfont=dict(size=9),
                        hovertemplate=f"<b>%{{x}}</b><br>Rs %{{y:,.0f}}<extra></extra>"
                    ))
                    fig_sp.update_layout(**PL, height=340,
                                         title=f"{_sp_label} Revenue",
                                         xaxis=dict(showgrid=False, tickangle=-30),
                                         yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                    st.plotly_chart(fig_sp, use_container_width=True)

                with c2:
                    fig_sp2 = go.Figure(go.Pie(
                        labels=sp_summary[_sp_label],
                        values=sp_summary["Revenue"],
                        hole=0.5,
                        marker=dict(colors=GC + ["#1565C0","#E65100","#7B1FA2","#B71C1C",
                                                  "#F57F17","#37474F","#880E4F","#01579B"],
                                   line=dict(color="white",width=2)),
                        hovertemplate=f"<b>%{{label}}</b><br>Rs %{{value:,.0f}}<extra></extra>"
                    ))
                    fig_sp2.update_layout(**PL, height=340, title=f"{_sp_label} Share")
                    st.plotly_chart(fig_sp2, use_container_width=True)

                # Monthly trend per group
                if "date" in sp_reg.columns:
                    sp_reg2 = sp_reg.copy()
                    sp_reg2["month_num"] = sp_reg2["date"].dt.to_period("M")
                    sp_reg2["month"]     = sp_reg2["date"].dt.strftime("%b-%Y")
                    sp_monthly = (sp_reg2.groupby(["month_num","month","_grp"])["gross_total"]
                                  .sum().reset_index().sort_values("month_num"))
                    fig_sp3 = go.Figure()
                    clrs = ["#1B5E20","#1565C0","#E65100","#7B1FA2","#B71C1C",
                            "#F57F17","#37474F","#880E4F","#01579B","#006064"]
                    for i, grp in enumerate(sp_summary[_sp_label].tolist()):
                        d = sp_monthly[sp_monthly["_grp"] == grp]
                        if not d.empty:
                            fig_sp3.add_trace(go.Scatter(
                                x=d["month"], y=d["gross_total"],
                                name=grp[:20], mode="lines+markers",
                                line=dict(color=clrs[i % len(clrs)], width=2),
                                marker=dict(size=5),
                                hovertemplate=f"<b>{grp[:25]}</b><br>%{{x}}<br>Rs %{{y:,.0f}}<extra></extra>"
                            ))
                    fig_sp3.update_layout(**PL, height=300,
                                          title=f"Monthly Trend by {_sp_label}",
                                          xaxis=dict(showgrid=False, tickangle=-35),
                                          yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                    st.plotly_chart(fig_sp3, use_container_width=True)

                # ── Individual Drill-down ──────────────────────
                st.markdown(f'<div class="section-header">🔍 {_sp_label} Drill-down</div>',
                             unsafe_allow_html=True)
                _grp_opts = ["All"] + sorted(sp_reg["_grp"].unique().tolist())
                sel_grp = st.selectbox(f"Select {_sp_label}:", _grp_opts, key="sp_sel")
                sp_f = sp_reg[sp_reg["_grp"] == sel_grp] if sel_grp != "All" else sp_reg

                if not sp_f.empty and "client_name" in sp_f.columns:
                    sp_clients = sp_f.groupby("client_name")["gross_total"].sum().nlargest(8).reset_index()
                    fig_spc = go.Figure(go.Bar(
                        x=sp_clients["gross_total"], y=sp_clients["client_name"],
                        orientation="h",
                        marker=dict(color=sp_clients["gross_total"],
                                   colorscale=[[0,"#C8E6C9"],[1,"#1B5E20"]]),
                        text=[fmt_inr(v) for v in sp_clients["gross_total"]],
                        textposition="outside", textfont=dict(size=9)
                    ))
                    fig_spc.update_layout(**PL, height=280,
                                          title=f"Top Clients — {sel_grp}",
                                          xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                                          yaxis=dict(showgrid=False))
                    st.plotly_chart(fig_spc, use_container_width=True)

                show_cols = [c for c in ["date","voucher_no","client_name","product",
                                          "quantity","rate","value","gross_total",_sp_col_name]
                             if c in sp_f.columns]
                st.dataframe(sp_f[show_cols] if show_cols else sp_f,
                             use_container_width=True, hide_index=True)

                # ── Summary table ──────────────────────────────
                st.markdown("---")
                st.markdown(f"**📊 {_sp_label}-wise Summary:**")
                st.dataframe(sp_summary, use_container_width=True, hide_index=True)
                _sum_rev = sp_f["gross_total"].sum()
                st.caption(f"Showing: {len(sp_f)} rows | Revenue: {fmt_inr(_sum_rev, exact=True)}")

                # ── Export ────────────────────────────────────
                _exp_cols = [c for c in ["date","voucher_no","client_name","product",
                                          "quantity","rate","value","gross_total",_sp_col_name]
                             if c in sp_reg.columns]
                _csv_sp = sp_reg[_exp_cols].to_csv(index=False).encode("utf-8")
                st.download_button(
                    label=f"📥 Export {_sp_label}-wise Data (CSV)",
                    data=_csv_sp,
                    file_name=f"sales_{_sp_label.lower().replace(' ','_')}_{sel_year}.csv",
                    mime="text/csv", key="sp_export_csv"
                )

    # ── TAB 4: Month-wise ─────────────────────────────────────────────────────
    with tab4:
        if not reg.empty and "date" in reg.columns and "gross_total" in reg.columns:
            reg2 = reg.copy()
            reg2["month_num"] = reg2["date"].dt.to_period("M")
            reg2["month"]     = reg2["date"].dt.strftime("%b-%Y")
            monthly = reg2.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")

            # Combined bar + line chart
            fig6 = go.Figure()
            fig6.add_trace(go.Bar(
                name="Revenue", x=monthly["month"], y=monthly["gross_total"],
                marker_color="#2E7D32", opacity=0.85,
                hovertemplate="<b>%{x}</b><br>Rs %{y:,.0f}<extra></extra>"
            ))
            fig6.add_trace(go.Scatter(
                name="Trend", x=monthly["month"], y=monthly["gross_total"],
                mode="lines+markers",
                line=dict(color="#F57F17", width=2.5),
                marker=dict(size=6, color="#F57F17"),
                hovertemplate="<b>%{x}</b><br>Rs %{y:,.0f}<extra></extra>"
            ))
            fig6.update_layout(**PL, title="Monthly Revenue + Trend",
                               xaxis_tickangle=-35, height=320,
                               xaxis=dict(showgrid=False),
                               yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
            st.plotly_chart(fig6, use_container_width=True)

            # Monthly table
            monthly_show = monthly[["month","gross_total"]].copy()
            monthly_show.columns = ["Month","Revenue"]
            monthly_show["Revenue (Formatted)"] = monthly_show["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
            st.dataframe(monthly_show[["Month","Revenue (Formatted)"]],
                         use_container_width=True, hide_index=True)
        else:
            st.warning("Date data not available.")

    # ── TAB 5: Product-wise ───────────────────────────────────────────────────
    with tab5:
        st.markdown('<div class="section-header">📦 Product-wise Analysis</div>', unsafe_allow_html=True)

        if not reg.empty and "product" in reg.columns:
            reg_p = reg.copy()
            reg_p["gross_total"] = pd.to_numeric(reg_p["gross_total"], errors="coerce").fillna(0)
            reg_p["quantity"]    = pd.to_numeric(reg_p.get("quantity", pd.Series(0, index=reg_p.index)), errors="coerce").fillna(0)
            reg_p["product"]     = reg_p["product"].astype(str).str.strip()
            reg_p = reg_p[reg_p["product"].str.lower() != "nan"]

            if "date" in reg_p.columns:
                reg_p["date"]    = pd.to_datetime(reg_p["date"], errors="coerce")
                reg_p["quarter"] = reg_p["date"].dt.quarter
                reg_p["month"]   = reg_p["date"].dt.strftime("%b-%Y")
                reg_p["year"]    = reg_p["date"].dt.year

            products = sorted(reg_p["product"].dropna().unique().tolist())

            # ── View selector ──────────────────────────────────────
            v1,v2,v3 = st.columns([2,2,3])
            sel_product = v1.selectbox("📦 Select Product:", ["All Products"] + products, key="pw_prod")
            view_type   = v2.selectbox("📊 View:", ["Quarterly","Monthly","Client-wise","Salesperson-wise"], key="pw_view")
            if sel_product != "All Products":
                prod_df = reg_p[reg_p["product"].str.contains(sel_product, case=False, na=False)].copy()
            else:
                prod_df = reg_p.copy()

            st.markdown("<br>", unsafe_allow_html=True)

            # ── KPIs ───────────────────────────────────────────────
            total_qty = prod_df["quantity"].sum()
            total_rev = prod_df["gross_total"].sum()
            total_cl  = prod_df["client_name"].nunique() if "client_name" in prod_df.columns else 0
            total_ord = len(prod_df)
            avg_order = total_rev / total_ord if total_ord > 0 else 0

            c1,c2,c3,c4,c5 = st.columns(5)
            c1.metric("📦 Quantity",     f"{total_qty:,.0f}")
            c2.metric("💰 Revenue",      fmt_inr(total_rev))
            c3.metric("🏢 Clients",      total_cl)
            c4.metric("📋 Orders",       total_ord)
            c5.metric("💵 Avg/Order",    fmt_inr(avg_order, exact=True))
            st.markdown("<br>", unsafe_allow_html=True)

            # ── QUARTERLY VIEW ──────────────────────────────────────
            if view_type == "Quarterly" and "quarter" in prod_df.columns:
                st.markdown('<div class="section-header">📊 Quarterly Analysis</div>', unsafe_allow_html=True)

                if sel_product == "All Products":
                    # All products quarterly breakdown
                    qtr_prod = prod_df.groupby(["quarter","product"])["gross_total"].sum().reset_index()
                    qtr_prod["quarter"] = qtr_prod["quarter"].apply(lambda x: f"Q{x}")
                    qtr_total = prod_df.groupby("quarter")["gross_total"].sum().reset_index()
                    qtr_total["quarter"] = qtr_total["quarter"].apply(lambda x: f"Q{x}")

                    c1,c2 = st.columns(2)
                    with c1:
                        fig_q = px.bar(qtr_total, x="quarter", y="gross_total",
                                       title="Quarterly Total Revenue",
                                       color="gross_total",
                                       color_continuous_scale=["#A5D6A7","#1B5E20"],
                                       text=[fmt_inr(v) for v in qtr_total["gross_total"]])
                        fig_q.update_layout(**PL, height=300, coloraxis_showscale=False)
                        st.plotly_chart(fig_q, use_container_width=True)

                    with c2:
                        top_prods = prod_df.groupby("product")["gross_total"].sum().nlargest(6).index.tolist()
                        qtr_top   = qtr_prod[qtr_prod["product"].isin(top_prods)]
                        fig_qp = px.bar(qtr_top, x="quarter", y="gross_total",
                                        color="product", barmode="group",
                                        title="Top Products — Quarterly",
                                        color_discrete_sequence=GC)
                        fig_qp.update_layout(**PL, height=300)
                        st.plotly_chart(fig_qp, use_container_width=True)

                    # Quarterly product table
                    st.markdown("**📋 Product-wise Quarterly Breakdown:**")
                    qtr_pivot = prod_df.groupby(["product","quarter"])["gross_total"].sum().unstack(fill_value=0)
                    qtr_pivot.columns = [f"Q{c}" for c in qtr_pivot.columns]
                    qtr_pivot["Total"] = qtr_pivot.sum(axis=1)
                    qtr_pivot = qtr_pivot.sort_values("Total", ascending=False)
                    qtr_pivot_show = qtr_pivot.copy()
                    for col in qtr_pivot_show.columns:
                        qtr_pivot_show[col] = qtr_pivot_show[col].apply(lambda x: fmt_inr(x, exact=True))
                    st.dataframe(qtr_pivot_show, use_container_width=True)

                else:
                    # Single product quarterly
                    qtr = prod_df.groupby("quarter").agg(
                        Revenue    = ("gross_total","sum"),
                        Quantity   = ("quantity","sum"),
                        Orders     = ("gross_total","count"),
                        Clients    = ("client_name","nunique") if "client_name" in prod_df.columns else ("gross_total","count")
                    ).reset_index()
                    qtr["Quarter"] = qtr["quarter"].apply(lambda x: f"Q{x}")

                    # Quarter KPIs
                    cols_q = st.columns(len(qtr))
                    for i, (_, row) in enumerate(qtr.iterrows()):
                        cols_q[i].metric(
                            f"Q{row['quarter']}",
                            fmt_inr(row['Revenue']),
                            f"{row['Orders']} orders | {row['Quantity']:.0f} qty"
                        )
                    st.markdown("<br>", unsafe_allow_html=True)

                    c1,c2 = st.columns(2)
                    with c1:
                        fig_q2 = px.bar(qtr, x="Quarter", y="Revenue",
                                        title=f"{sel_product} — Quarterly Revenue",
                                        color="Revenue",
                                        color_continuous_scale=["#A5D6A7","#1B5E20"],
                                        text_auto=".2s")
                        fig_q2.update_layout(**PL, height=300, coloraxis_showscale=False)
                        st.plotly_chart(fig_q2, use_container_width=True)
                    with c2:
                        fig_q3 = px.bar(qtr, x="Quarter", y="Quantity",
                                        title=f"{sel_product} — Quarterly Quantity",
                                        color="Quantity",
                                        color_continuous_scale=["#C8E6C9","#1B5E20"],
                                        text_auto=True)
                        fig_q3.update_layout(**PL, height=300, coloraxis_showscale=False)
                        st.plotly_chart(fig_q3, use_container_width=True)

                    # Quarterly table
                    qtr["Revenue"]  = qtr["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
                    qtr["Quantity"] = qtr["Quantity"].apply(lambda x: f"{x:,.0f}")
                    qtr = qtr.rename(columns={"quarter":"Q#"})
                    st.dataframe(qtr[["Quarter","Revenue","Quantity","Orders","Clients"]],
                                 use_container_width=True, hide_index=True)

            # ── MONTHLY VIEW ────────────────────────────────────────
            elif view_type == "Monthly" and "month" in prod_df.columns:
                st.markdown('<div class="section-header">📅 Monthly Analysis</div>', unsafe_allow_html=True)

                if sel_product == "All Products":
                    monthly = prod_df.groupby("month")["gross_total"].sum().reset_index()
                    fig_m = px.line(monthly, x="month", y="gross_total",
                                    title="Monthly Revenue — All Products",
                                    markers=True, color_discrete_sequence=["#2E7D32"])
                    fig_m.update_layout(**PL, xaxis_tickangle=-35, height=320)
                    st.plotly_chart(fig_m, use_container_width=True)

                    # Top products monthly
                    top_prods = prod_df.groupby("product")["gross_total"].sum().nlargest(5).index.tolist()
                    mp = prod_df[prod_df["product"].isin(top_prods)].groupby(["month","product"])["gross_total"].sum().reset_index()
                    fig_mp = px.line(mp, x="month", y="gross_total", color="product",
                                     title="Top 5 Products — Monthly Trend",
                                     markers=True, color_discrete_sequence=GC)
                    fig_mp.update_layout(**PL, xaxis_tickangle=-35, height=320)
                    st.plotly_chart(fig_mp, use_container_width=True)

                else:
                    monthly = prod_df.groupby("month").agg(
                        Revenue  = ("gross_total","sum"),
                        Quantity = ("quantity","sum"),
                        Orders   = ("gross_total","count")
                    ).reset_index()

                    fig_m2 = go.Figure()
                    fig_m2.add_trace(go.Bar(x=monthly["month"], y=monthly["Revenue"],
                                            name="Revenue", marker_color="#2E7D32"))
                    fig_m2.add_trace(go.Scatter(x=monthly["month"], y=monthly["Quantity"],
                                                name="Quantity", yaxis="y2",
                                                line=dict(color="#F57F17", width=2),
                                                mode="lines+markers"))
                    fig_m2.update_layout(**PL,
                        title=f"{sel_product} — Monthly Revenue & Quantity",
                        yaxis2=dict(overlaying="y", side="right", title="Quantity"),
                        xaxis_tickangle=-35, height=350
                    )
                    st.plotly_chart(fig_m2, use_container_width=True)

                    monthly["Revenue"]  = monthly["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
                    monthly["Quantity"] = monthly["Quantity"].apply(lambda x: f"{x:,.0f}")
                    st.dataframe(monthly, use_container_width=True, hide_index=True)

            # ── CLIENT-WISE VIEW ────────────────────────────────────
            elif view_type == "Client-wise" and "client_name" in prod_df.columns:
                st.markdown('<div class="section-header">🏢 Client-wise Analysis</div>', unsafe_allow_html=True)

                cl_summary = prod_df.groupby("client_name").agg(
                    Revenue    = ("gross_total","sum"),
                    Quantity   = ("quantity","sum"),
                    Orders     = ("gross_total","count"),
                    Last_Order = ("date","max") if "date" in prod_df.columns else ("gross_total","count")
                ).reset_index().sort_values("Revenue", ascending=False)

                # Search
                search_cl = st.text_input("🔍 Search client:", key="pw_cl_search")
                if search_cl:
                    cl_summary = cl_summary[cl_summary["client_name"].str.contains(search_cl, case=False, na=False)]

                c1,c2 = st.columns(2)
                with c1:
                    fig_cl = px.bar(cl_summary.head(15),
                                    x="Revenue", y="client_name",
                                    orientation="h",
                                    title="Top 15 Clients by Revenue",
                                    color="Revenue",
                                    color_continuous_scale=["#A5D6A7","#1B5E20"])
                    fig_cl.update_layout(**PL, height=400, coloraxis_showscale=False)
                    st.plotly_chart(fig_cl, use_container_width=True)
                with c2:
                    fig_cl2 = px.pie(cl_summary.head(10),
                                     values="Revenue", names="client_name",
                                     title="Revenue Share — Top 10 Clients",
                                     color_discrete_sequence=GC, hole=0.4)
                    fig_cl2.update_layout(**PL, height=400)
                    st.plotly_chart(fig_cl2, use_container_width=True)

                # Quarterly breakdown per client
                if "quarter" in prod_df.columns and sel_product != "All Products":
                    st.markdown(f'<div class="section-header">📊 Client × Quarter — {sel_product}</div>', unsafe_allow_html=True)
                    cl_qtr = prod_df.groupby(["client_name","quarter"])["gross_total"].sum().unstack(fill_value=0)
                    cl_qtr.columns = [f"Q{c}" for c in cl_qtr.columns]
                    cl_qtr["Total"] = cl_qtr.sum(axis=1)
                    cl_qtr = cl_qtr.sort_values("Total", ascending=False)
                    st.dataframe(cl_qtr.head(20), use_container_width=True)

                cl_show = cl_summary.copy()
                cl_show["Revenue"]  = cl_show["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
                cl_show["Quantity"] = cl_show["Quantity"].apply(lambda x: f"{x:,.0f}")
                if "Last_Order" in cl_show.columns:
                    cl_show["Last_Order"] = pd.to_datetime(cl_show["Last_Order"], errors="coerce").dt.strftime("%d-%b-%Y")
                st.dataframe(cl_show, use_container_width=True, hide_index=True)
                st.caption(f"Total {len(cl_show)} clients")

            # ── SALESPERSON VIEW ────────────────────────────────────
            elif view_type == "Salesperson-wise" and "salesperson" in prod_df.columns:
                st.markdown('<div class="section-header">👤 Salesperson-wise Analysis</div>', unsafe_allow_html=True)

                sp_df = prod_df[prod_df["salesperson"].notna()].copy()
                sp_df = sp_df[sp_df["salesperson"].astype(str).str.lower().str.strip() != "nan"]

                sp_summary = sp_df.groupby("salesperson").agg(
                    Revenue  = ("gross_total","sum"),
                    Quantity = ("quantity","sum"),
                    Orders   = ("gross_total","count"),
                    Clients  = ("client_name","nunique") if "client_name" in sp_df.columns else ("gross_total","count")
                ).reset_index().sort_values("Revenue", ascending=False)

                # SP KPIs
                cols_sp = st.columns(min(5, len(sp_summary)))
                for i, (_, row) in enumerate(sp_summary.iterrows()):
                    if i < len(cols_sp):
                        cols_sp[i].metric(
                            row["salesperson"],
                            fmt_inr(row['Revenue']),
                            f"{int(row['Orders'])} orders"
                        )
                st.markdown("<br>", unsafe_allow_html=True)

                c1,c2 = st.columns(2)
                with c1:
                    fig_sp = px.bar(sp_summary, x="salesperson", y="Revenue",
                                    title="Salesperson Revenue",
                                    color="Revenue",
                                    color_continuous_scale=["#A5D6A7","#1B5E20"],
                                    text_auto=".2s")
                    fig_sp.update_layout(**PL, height=300, coloraxis_showscale=False)
                    st.plotly_chart(fig_sp, use_container_width=True)
                with c2:
                    if "quarter" in sp_df.columns:
                        sp_qtr = sp_df.groupby(["salesperson","quarter"])["gross_total"].sum().reset_index()
                        sp_qtr["quarter"] = sp_qtr["quarter"].apply(lambda x: f"Q{x}")
                        fig_sp2 = px.bar(sp_qtr, x="quarter", y="gross_total",
                                         color="salesperson", barmode="group",
                                         title="Quarterly — Salesperson Comparison",
                                         color_discrete_sequence=GC)
                        fig_sp2.update_layout(**PL, height=300)
                        st.plotly_chart(fig_sp2, use_container_width=True)

                # Product × SP matrix
                if sel_product == "All Products":
                    st.markdown('<div class="section-header">🔥 Product × Salesperson Matrix</div>', unsafe_allow_html=True)
                    top_p = prod_df.groupby("product")["gross_total"].sum().nlargest(8).index.tolist()
                    matrix = sp_df[sp_df["product"].isin(top_p)].groupby(["salesperson","product"])["gross_total"].sum().unstack(fill_value=0)
                    if not matrix.empty:
                        fig_mx = px.imshow(matrix,
                                           title="Revenue Heatmap — Product × Salesperson",
                                           color_continuous_scale=["white","#A5D6A7","#1B5E20"],
                                           text_auto=".2s")
                        fig_mx.update_layout(**PL, height=350)
                        st.plotly_chart(fig_mx, use_container_width=True)

                sp_summary["Revenue"]  = sp_summary["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
                sp_summary["Quantity"] = sp_summary["Quantity"].apply(lambda x: f"{x:,.0f}")
                st.dataframe(sp_summary, use_container_width=True, hide_index=True)

        else:
            st.info("No product data found in sales register.")

    # ── TAB 6: All Data ───────────────────────────────────────────────────────
    with tab6:
        if not reg.empty:
            # ── Filters row ───────────────────────────────────────
            f1, f2, f3, f4 = st.columns([1.5, 2, 2, 1.5])
            yr_opts = ["Current Year"] + available_years
            yr_pick = f1.selectbox("Year:", yr_opts, key="ad_yr")
            srch_cl   = f2.text_input("Search Client:", placeholder="Type client name...", key="ad_cl")
            srch_prod = f3.text_input("Search Product:", placeholder="Type product name...", key="ad_pr")
            srch_vch  = f4.text_input("Voucher No:", placeholder="e.g. PMB/...", key="ad_vch")

            # Load correct dataset
            if yr_pick == "Current Year":
                base_df = reg.copy()
                yr_label = sel_year
            else:
                try:
                    from utils.sales_loader import load_register_by_year as _lrby
                    base_df = _lrby(yr_pick)
                    yr_label = yr_pick
                except:
                    base_df = reg.copy()
                    yr_label = sel_year

            # Apply filters
            filt = base_df.copy()
            if srch_cl and "client_name" in filt.columns:
                filt = filt[filt["client_name"].str.contains(srch_cl, case=False, na=False)]
            if srch_prod and "product" in filt.columns:
                filt = filt[filt["product"].str.contains(srch_prod, case=False, na=False)]
            if srch_vch and "voucher_no" in filt.columns:
                filt = filt[filt["voucher_no"].astype(str).str.contains(srch_vch, case=False, na=False)]

            # ── Column mapping: internal name → display label ─────
            COL_MAP = [
                ("date",              "Date"),
                ("client_name",       "Particulars"),
                ("buyer",             "Buyer"),
                ("consignee",         "Consignee"),
                ("voucher_no",        "Voucher No."),
                ("order_no",          "Order No. & Date"),
                ("Terms of Payment",  "Terms of Payment"),
                ("Other References",  "Other References"),
                ("Terms of Delivery", "Terms of Delivery"),
                ("product",           "Product"),
                ("quantity",          "Quantity"),
                ("Alt. Units",        "Alt. Units"),
                ("rate",              "Rate"),
                ("value",             "Value"),
                ("gross_total",       "Gross Total"),
                ("omega",             "OMEGA"),
                ("magna",             "MAGNA"),
                ("tlv_sales",         "TLV SALES"),
                ("valv",              "VALV"),
                ("ctrl_service",      "CTRL SERVICE"),
                ("ctrl",              "CTRL"),
            ]
            NUM_COLS = {"quantity","rate","value","gross_total","omega","magna",
                        "tlv_sales","valv","ctrl_service","ctrl"}

            # Build display df with only columns that exist
            disp = pd.DataFrame(index=filt.index)
            raw_dates = pd.to_datetime(filt["date"], errors="coerce") if "date" in filt.columns else pd.Series([pd.NaT]*len(filt), index=filt.index)

            for src, lbl in COL_MAP:
                if src not in filt.columns:
                    continue
                if src == "date":
                    disp[lbl] = raw_dates.dt.strftime("%d-%b-%Y").fillna("")
                elif src in NUM_COLS:
                    disp[lbl] = pd.to_numeric(filt[src], errors="coerce").fillna(0)
                else:
                    disp[lbl] = filt[src].astype(str).str.strip().replace({"nan":"","None":"","NaT":""})

            # Summary stats
            total_val  = pd.to_numeric(filt.get("gross_total", pd.Series(dtype=float)), errors="coerce").sum() if "gross_total" in filt.columns else 0
            total_rows = len(disp)

            s1, s2, s3 = st.columns(3)
            s1.metric("Total Rows",  f"{total_rows:,}")
            s2.metric("Gross Total", f"Rs {total_val:,.0f}")
            s3.metric("Year",        yr_label)

            st.dataframe(disp, use_container_width=True, hide_index=True, height=540)

            # ── Grand Total row ───────────────────────────────────
            NUM_LABELS = {"Quantity","Rate","Value","Gross Total",
                          "OMEGA","MAGNA","TLV SALES","VALV","CTRL SERVICE","CTRL"}
            gt_cols = [c for c in disp.columns if c in NUM_LABELS]
            if gt_cols:
                gt_row = {c: ("GRAND TOTAL" if c == disp.columns[0] else "") for c in disp.columns}
                for c in gt_cols:
                    gt_row[c] = disp[c].sum()
                gt_df = pd.DataFrame([gt_row])
                st.markdown(
                    "<div style='background:#1B5E20;color:white;font-weight:bold;"
                    "padding:4px 8px;border-radius:4px 4px 0 0;font-size:13px;'>"
                    "GRAND TOTAL</div>", unsafe_allow_html=True)
                st.dataframe(gt_df, use_container_width=True, hide_index=True, height=70)

            # ── Excel Export ──────────────────────────────────────
            st.markdown("---")
            if st.button("📥 Export to Excel", key="ad_export_btn"):
                from io import BytesIO
                try:
                    import openpyxl
                    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
                    wb  = openpyxl.Workbook()
                    ws  = wb.active
                    ws.title = f"Sales {yr_label}"[:31]

                    hdr_fill  = PatternFill("solid", fgColor="1B5E20")
                    hdr_font  = Font(bold=True, color="FFFFFF", size=10)
                    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
                    alt_fill  = PatternFill("solid", fgColor="F1F8F1")
                    thin = Border(
                        left  =Side(style="thin", color="DDDDDD"),
                        right =Side(style="thin", color="DDDDDD"),
                        top   =Side(style="thin", color="DDDDDD"),
                        bottom=Side(style="thin", color="DDDDDD"),
                    )

                    COL_W = {
                        "Date":14, "Particulars":35, "Buyer":25, "Consignee":25,
                        "Voucher No.":16, "Order No. & Date":20,
                        "Terms of Payment":18, "Other References":20,
                        "Terms of Delivery":18, "Product":30,
                        "Quantity":10, "Alt. Units":10, "Rate":12,
                        "Value":14, "Gross Total":14,
                        "OMEGA":10, "MAGNA":10, "TLV SALES":10,
                        "VALV":10, "CTRL SERVICE":12, "CTRL":10,
                    }
                    NUM_LABELS = {"Quantity","Rate","Value","Gross Total",
                                  "OMEGA","MAGNA","TLV SALES","VALV","CTRL SERVICE","CTRL"}

                    # Header row
                    for ci, col in enumerate(disp.columns, 1):
                        c = ws.cell(row=1, column=ci, value=col)
                        c.font = hdr_font; c.fill = hdr_fill
                        c.alignment = hdr_align; c.border = thin
                    ws.row_dimensions[1].height = 22

                    # Data rows
                    rd_list = raw_dates.tolist()
                    for ri, (_, row) in enumerate(disp.iterrows(), 2):
                        for ci, col in enumerate(disp.columns, 1):
                            c   = ws.cell(row=ri, column=ci)
                            val = row[col]
                            if col == "Date":
                                raw_dt = rd_list[ri - 2]
                                if pd.notna(raw_dt):
                                    c.value = pd.Timestamp(raw_dt).to_pydatetime()
                                    c.number_format = "DD-MMM-YYYY"
                                else:
                                    c.value = ""
                            elif col in NUM_LABELS:
                                c.value = float(val) if pd.notna(val) else 0
                                c.number_format = "#,##0.00"
                            else:
                                c.value = str(val) if pd.notna(val) else ""
                            c.border = thin
                            c.alignment = Alignment(vertical="center")
                            if ri % 2 == 0:
                                c.fill = alt_fill

                    # Column widths
                    for ci, col in enumerate(disp.columns, 1):
                        ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = COL_W.get(col, 14)

                    ws.freeze_panes = "A2"

                    buf = BytesIO()
                    wb.save(buf); buf.seek(0)
                    st.download_button(
                        label=f"⬇️ Download Permaweld_Sales_{yr_label}.xlsx",
                        data=buf.getvalue(),
                        file_name=f"Permaweld_Sales_{yr_label}_{datetime.now().strftime('%Y%m%d')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="ad_dl"
                    )
                except Exception as ex:
                    st.error(f"Export error: {ex}")
        else:
            st.warning("No sales data found. Check sales_data.xlsx in data/desk1_sales/")

    # ── TAB: INVOICES ─────────────────────────────────────────
    with tab_inv:
        st.markdown('<div class="section-header">🧾 Sales Invoices</div>', unsafe_allow_html=True)
        try:
            from modules_data import load_sales_invoices, save_sales_invoice, get_sales_invoice_df, load_awarded, calculate_gst, get_next_invoice_no, INDIAN_STATES, GST_RATES
        except Exception as e:
            st.error(f"Module error: {e}"); st.stop()

        inv_t1, inv_t2, inv_t3 = st.tabs(["📋 All Invoices","➕ New Invoice","🖨️ Print"])

        with inv_t1:
            df_inv = get_sales_invoice_df()
            if df_inv.empty:
                st.info("No invoices yet.")
            else:
                c1,c2,c3 = st.columns(3)
                if "grand_total" in df_inv.columns:
                    df_inv["grand_total"] = pd.to_numeric(df_inv["grand_total"], errors="coerce").fillna(0)
                    c1.metric("Total Invoices", len(df_inv))
                    c2.metric("Total Billed", fmt_inr(df_inv["grand_total"].sum()))
                    if "gst_amount" in df_inv.columns:
                        df_inv["gst_amount"] = pd.to_numeric(df_inv["gst_amount"],errors="coerce").fillna(0)
                        c3.metric("Total GST", fmt_inr(df_inv["gst_amount"].sum()))
                st.dataframe(df_inv, use_container_width=True, hide_index=True)

        with inv_t2:
            awarded = load_awarded()
            po_opts = ["None"] + [f"{a['offer_no']} — {a.get('client_name','')} (PO: {a.get('po_no','')})" for a in awarded if a.get("po_no")]
            sel_po  = st.selectbox("Link to PO:", po_opts, key="inv_po")
            po_data = {}
            if sel_po != "None":
                po_data = next((a for a in awarded if a["offer_no"]==sel_po.split(" — ")[0]), {})

            if "inv_items" not in st.session_state:
                st.session_state["inv_items"] = [{"desc":"","qty":1,"unit":"Nos","rate":0}]

            c1,c2,c3 = st.columns(3)
            inv_no   = c1.text_input("Invoice No:", value=get_next_invoice_no(), key="inv_no")
            inv_date = c2.date_input("Date:", key="inv_date")
            state    = c3.selectbox("State:", INDIAN_STATES, index=10, key="inv_state")
            c1,c2    = st.columns(2)
            client   = client_selectbox("Client:", "inv_cl", default=po_data.get("client_name",""), col=c1)
            po_no    = c2.text_input("PO No:", value=po_data.get("po_no",""), key="inv_pno")

            st.markdown("**Items:**")

            # Load products from stock
            try:
                from utils.stock_loader import get_product_list, get_product_details
                inv_products = ["-- Type manually --"] + get_product_list()
            except: inv_products = ["-- Type manually --"]

            items   = st.session_state["inv_items"]
            updated = []
            for i,item in enumerate(items):
                st.markdown(f"*Item {i+1}:*")
                c1,c2,c3,c4,c5 = st.columns([3,1,1,1,0.5])

                # Product dropdown
                if len(inv_products) > 1:
                    prod_sel = c1.selectbox("Product:", inv_products,
                                             index=0, key=f"iprod_{i}")
                    if prod_sel != "-- Type manually --":
                        pdet = get_product_details(prod_sel)
                        d    = prod_sel
                        auto_rate = pdet.get("price_per_unit", 0)
                        auto_unit = pdet.get("unit","Nos")
                        auto_stk  = pdet.get("current_stock",0)
                    else:
                        d         = c1.text_input("Desc:", value=item.get("desc",""), key=f"id_{i}")
                        auto_rate = item.get("rate",0)
                        auto_unit = item.get("unit","Nos")
                        auto_stk  = 0
                else:
                    d         = c1.text_input("Desc:", value=item.get("desc",""), key=f"id_{i}")
                    auto_rate = item.get("rate",0)
                    auto_unit = item.get("unit","Nos")
                    auto_stk  = 0

                q = c2.number_input("Qty:", value=float(item.get("qty",1)), min_value=0.0, key=f"iq_{i}")
                u = c3.text_input("Unit:", value=auto_unit, key=f"iu_{i}")
                r = c4.number_input("Rate:", value=float(auto_rate), min_value=0.0, key=f"ir_{i}")
                if c5.button("❌", key=f"ix_{i}") and len(items)>1:
                    items.pop(i); st.rerun()

                amt = q * r
                # Show stock warning
                if auto_stk > 0 and q > auto_stk:
                    st.markdown(f'<div class="alert-red">⚠️ Low stock! Available: {auto_stk:,.0f} {u}</div>',
                                unsafe_allow_html=True)
                elif auto_stk > 0:
                    st.caption(f"Stock available: {auto_stk:,.0f} {u} | Amount: {fmt_inr(amt, exact=True)}")

                updated.append({"desc":d,"qty":q,"unit":u,"rate":r,"amount":amt})
            st.session_state["inv_items"] = updated

            if st.button("➕ Add Item", key="inv_add"):
                st.session_state["inv_items"].append({"desc":"","qty":1,"unit":"Nos","rate":0}); st.rerun()

            subtotal = sum(x["amount"] for x in updated)
            c1,c2 = st.columns(2)
            gst_chk  = c1.checkbox("GST Applicable?", value=True, key="inv_gst")
            gst_rate = c2.selectbox("GST %:", GST_RATES, index=3, key="inv_grate") if gst_chk else 0
            gst_calc = calculate_gst(subtotal, gst_rate, state) if gst_chk and gst_rate else {"subtotal":subtotal,"gst_amount":0,"grand_total":subtotal,"type":"No GST","cgst_amount":0,"sgst_amount":0,"igst_amount":0,"cgst_rate":0,"sgst_rate":0,"igst_rate":0}

            c1,c2,c3 = st.columns(3)
            c1.metric("Subtotal", fmt_inr(subtotal, exact=True))
            c2.metric("GST", fmt_inr(gst_calc["gst_amount"], exact=True))
            c3.metric("Grand Total", fmt_inr(gst_calc["grand_total"], exact=True))

            if gst_calc["type"]=="CGST+SGST":
                st.markdown(f'<div class="alert-green">Karnataka: CGST {fmt_inr(gst_calc["cgst_amount"],exact=True)} + SGST {fmt_inr(gst_calc["sgst_amount"],exact=True)}</div>', unsafe_allow_html=True)
            elif gst_calc["type"]=="IGST":
                st.markdown(f'<div class="alert-amber">Outside Karnataka: IGST {fmt_inr(gst_calc["igst_amount"],exact=True)}</div>', unsafe_allow_html=True)

            if st.button("💾 Save Invoice", type="primary", use_container_width=True, key="inv_save"):
                inv_data = {"invoice_no":inv_no,"invoice_date":str(inv_date),"client_name":client,"state":state,"po_no":po_no,"items":updated,"subtotal":subtotal,"gst_rate":gst_rate,"gst_type":gst_calc["type"],"cgst_amount":gst_calc.get("cgst_amount",0),"sgst_amount":gst_calc.get("sgst_amount",0),"igst_amount":gst_calc.get("igst_amount",0),"gst_amount":gst_calc["gst_amount"],"grand_total":gst_calc["grand_total"],"created_at":datetime.now().strftime("%Y-%m-%d %H:%M")}
                if save_sales_invoice(inv_data):
                    st.success(f"✅ Invoice {inv_no} saved!")
                    # Auto stock deduction — writes to both dispatch_log + stock_transactions.json
                    _stxn_file = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"
                    _stxn_added = 0
                    try:
                        from utils.stock_loader import update_stock_dispatch
                        _stxns = []
                        if os.path.exists(_stxn_file):
                            with open(_stxn_file, encoding="utf-8") as _sf:
                                _stxns = json.load(_sf)
                        for item in updated:
                            if item.get("desc") and item.get("qty", 0) > 0:
                                update_stock_dispatch(item["desc"], item["qty"], inv_no)
                                _stxns.append({
                                    "type":         "OUT",
                                    "date":         str(inv_date),
                                    "product_name": item["desc"],
                                    "category":     "Auto",
                                    "quantity":     float(item["qty"]),
                                    "unit":         item.get("unit", "Nos"),
                                    "client":       client,
                                    "invoice_no":   inv_no,
                                    "saved_at":     datetime.now().strftime("%Y-%m-%d %H:%M"),
                                    "auto_deducted": True
                                })
                                _stxn_added += 1
                        with open(_stxn_file, "w", encoding="utf-8") as _sf:
                            json.dump(_stxns, _sf, indent=2)
                        st.session_state.pop("_stock_txns_cache", None)
                        if _stxn_added:
                            st.success(f"📦 Stock auto-deducted: {_stxn_added} item(s) — Desk 4 updated!")
                    except Exception as e:
                        st.warning(f"Stock auto-deduct: {e}")
                    st.session_state["inv_items"] = [{"desc":"","qty":1,"unit":"Nos","rate":0}]
                    st.rerun()

        with inv_t3:
            invoices = load_sales_invoices()
            if not invoices:
                st.info("No invoices yet.")
            else:
                sel = st.selectbox("Select Invoice:", [i["invoice_no"] for i in invoices], key="inv_print_sel")
                inv = next((i for i in invoices if i["invoice_no"]==sel), {})
                if inv:
                    items_html = "".join([f"<tr><td>{j+1}</td><td>{it.get('desc','')}</td><td>{it.get('qty',0)}</td><td>{it.get('unit','')}</td><td>Rs {it.get('rate',0):,.2f}</td><td>Rs {it.get('amount',0):,.2f}</td></tr>" for j,it in enumerate(inv.get("items",[]))])
                    html = f"""<html><head><style>body{{font-family:Arial;margin:40px;}}h1{{color:#052e16;border-bottom:3px solid #16a34a;padding-bottom:10px;}}table{{width:100%;border-collapse:collapse;}}th{{background:#052e16;color:white;padding:8px;}}td{{padding:7px;border-bottom:1px solid #e5e7eb;}}.total{{font-size:1.3rem;font-weight:bold;color:#052e16;text-align:right;}}</style></head><body>
                    <h1>PERMAWELD PVT LTD — TAX INVOICE</h1>
                    <p><b>Invoice:</b> {inv.get('invoice_no','')} | <b>Date:</b> {inv.get('invoice_date','')} | <b>PO:</b> {inv.get('po_no','')}</p>
                    <p><b>Client:</b> {inv.get('client_name','')} | <b>State:</b> {inv.get('state','')}</p>
                    <table><tr><th>#</th><th>Description</th><th>Qty</th><th>Unit</th><th>Rate</th><th>Amount</th></tr>{items_html}</table>
                    <br><p>Subtotal: Rs {inv.get('subtotal',0):,.2f} | GST ({inv.get('gst_type','')}): Rs {inv.get('gst_amount',0):,.2f}</p>
                    <p class="total">GRAND TOTAL: Rs {inv.get('grand_total',0):,.2f}</p></body></html>"""
                    st.components.v1.html(html, height=500, scrolling=True)
                    st.download_button("⬇️ Download Invoice", data=html, file_name=f"Invoice_{sel}.html", mime="text/html", key="inv_dl")
                    st.info("💡 Open → Ctrl+P → Save as PDF")

    # ── TAB: PRESENTATION ─────────────────────────────────────
    with tab_ppt:
        st.markdown('<div class="section-header">🎨 Sales Presentation Maker</div>', unsafe_allow_html=True)
        try:
            from presentation_maker import generate_ppt_content, build_presentation
        except:
            st.error("Copy presentation_maker.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\"); st.stop()

        topic = st.text_input("Topic:", placeholder="Sales Performance 2024-25", key="s_ppt_t")
        num   = st.slider("Slides:", 4, 12, 7, key="s_ppt_n")
        quick = ["Sales Annual Review","Top Clients","Product Portfolio","Revenue Analysis","Sales Strategy"]
        cols  = st.columns(5)
        for i,q in enumerate(quick):
            if cols[i].button(q, key=f"spq_{i}", use_container_width=True):
                st.session_state["_sppt"] = q; st.rerun()
        if st.session_state.get("_sppt"):
            topic = st.session_state["_sppt"]
            st.info(f"Topic: {topic}")
        if st.button("🎨 Generate PPT", type="primary", use_container_width=True, key="s_gppt"):
            if not topic: st.warning("Enter topic!")
            else:
                with st.spinner("Generating..."):
                    try:
                        c = generate_ppt_content(topic, num)
                        b = build_presentation(c)
                        st.success(f"✅ {c.get('title','')}")
                        st.download_button("⬇️ Download PPT", data=b, file_name=f"Sales_{topic[:20].replace(' ','_')}.pptx", mime="application/vnd.openxmlformats-officedocument.presentationml.presentation", key="s_dppt")
                        if "_sppt" in st.session_state: del st.session_state["_sppt"]
                    except Exception as e: st.error(f"Error: {e}")

    # ── TAB: PDF REPORT ───────────────────────────────────────
    with tab_pdf:
        st.markdown('<div class="section-header">📄 Sales PDF Report</div>', unsafe_allow_html=True)
        rtype = st.selectbox("Report Type:", ["Sales Summary","Client-wise Revenue","Product-wise Sales","Monthly Performance"], key="s_rtype")
        c1,c2 = st.columns(2)
        fr = c1.date_input("From:", key="s_fr")
        to = c2.date_input("To:", key="s_to")
        if st.button("📄 Generate Report", type="primary", use_container_width=True, key="s_gpdf"):
            with st.spinner("Generating..."):
                try:
                    total_rev = pd.to_numeric(reg.get("gross_total", pd.Series()), errors="coerce").sum() if not reg.empty else 0
                    total_cl  = reg["client_name"].nunique() if not reg.empty and "client_name" in reg.columns else 0
                    top5_rows = ""
                    if not reg.empty and "client_name" in reg.columns:
                        top5 = reg.groupby("client_name")["gross_total"].sum().nlargest(5)
                        top5_rows = "".join([f"<tr><td>{c}</td><td style='text-align:right'>Rs {v:,.0f}</td></tr>" for c,v in top5.items()])
                    html = f"""<html><head><style>body{{font-family:Arial;margin:40px;}}h1{{color:#052e16;border-bottom:3px solid #16a34a;padding-bottom:10px;}}h2{{color:#14532d;font-size:1rem;margin-top:20px;}}.kpi{{display:inline-block;background:#f0fdf4;border:1px solid #86efac;border-radius:8px;padding:15px 25px;margin:8px;text-align:center;}}.kv{{font-size:1.6rem;font-weight:bold;color:#052e16;}}.kl{{font-size:0.7rem;color:#166534;text-transform:uppercase;}}table{{width:100%;border-collapse:collapse;margin-top:10px;}}th{{background:#052e16;color:white;padding:8px;}}td{{padding:7px;border-bottom:1px solid #e5e7eb;}}tr:nth-child(even){{background:#f9fafb;}}.footer{{text-align:center;color:#9ca3af;font-size:0.75rem;margin-top:30px;border-top:1px solid #e5e7eb;padding-top:15px;}}</style></head><body>
                    <h1>Permaweld Pvt Ltd — {rtype}</h1>
                    <p style="color:#666;">Period: {fr} to {to} | Generated: {datetime.now().strftime("%d-%b-%Y %H:%M")}</p>
                    <div><div class="kpi"><div class="kv">{fmt_inr(total_rev)}</div><div class="kl">Revenue</div></div><div class="kpi"><div class="kv">{total_cl}</div><div class="kl">Clients</div></div><div class="kpi"><div class="kv">{len(reg) if not reg.empty else 0}</div><div class="kl">Transactions</div></div></div>
                    <h2>Top 5 Clients</h2><table><tr><th>Client</th><th style="text-align:right">Revenue</th></tr>{top5_rows}</table>
                    <div class="footer">Permaweld Pvt Ltd — Confidential</div></body></html>"""
                    st.download_button("⬇️ Download Report", data=html, file_name=f"Sales_{datetime.now().strftime('%Y%m%d')}.html", mime="text/html", key="s_dpdf")
                    st.info("💡 Open → Ctrl+P → Save as PDF")
                    st.success("✅ Report ready!")
                except Exception as e: st.error(f"Error: {e}")

    # ── EXPORT SECTION ────────────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="section-header">📥 Export Sales Data</div>', unsafe_allow_html=True)
    with st.expander("⬇️ Export to Excel", expanded=False):
        ec1,ec2,ec3 = st.columns(3)

        # Date filter
        all_dates = reg["date"].dropna() if "date" in reg.columns and not reg.empty else pd.Series()
        min_date  = all_dates.min().date() if not all_dates.empty else pd.Timestamp("2023-04-01").date()
        max_date  = all_dates.max().date() if not all_dates.empty else pd.Timestamp("2024-03-31").date()

        from_date = ec1.date_input("From Date:", value=min_date, key="sales_exp_from")
        to_date   = ec2.date_input("To Date:",   value=max_date, key="sales_exp_to")

        # Client filter
        clients = ["All"] + sorted(reg["client_name"].dropna().unique().tolist()) if "client_name" in reg.columns and not reg.empty else ["All"]
        sel_client = ec3.selectbox("Client:", clients, key="sales_exp_client")

        # Salesperson filter
        sp_df = _load_salesperson()
        sp_list = ["All"] + sorted(sp_df["salesperson"].dropna().unique().tolist()) if not sp_df.empty and "salesperson" in sp_df.columns else ["All"]
        sel_sp = ec1.selectbox("Salesperson:", sp_list, key="sales_exp_sp")

        if ec2.button("📊 Generate Excel", use_container_width=True, type="primary", key="sales_export_btn"):
            with st.spinner("Generating Excel..."):
                try:
                    import openpyxl
                    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
                    from openpyxl.utils import get_column_letter
                    import io

                    # Filter data
                    export_df = reg.copy()
                    if "date" in export_df.columns:
                        export_df["date"] = pd.to_datetime(export_df["date"], errors="coerce")
                        export_df = export_df[
                            (export_df["date"].dt.date >= from_date) &
                            (export_df["date"].dt.date <= to_date)
                        ]
                    if sel_client != "All" and "client_name" in export_df.columns:
                        export_df = export_df[export_df["client_name"] == sel_client]

                    # Include salesperson data
                    if sel_sp != "All" and not sp_df.empty:
                        sp_filtered = sp_df[sp_df["salesperson"] == sel_sp]
                    else:
                        sp_filtered = sp_df

                    # Create Excel
                    wb = openpyxl.Workbook()

                    # ── Sheet 1: Sales Register ──────────────────
                    ws1 = wb.active
                    ws1.title = "Sales Register"

                    # Header styling
                    header_fill = PatternFill("solid", fgColor="1B5E20")
                    header_font = Font(color="FFFFFF", bold=True, size=11)
                    title_font  = Font(bold=True, size=14, color="1B5E20")
                    border      = Border(
                        left=Side(style="thin"), right=Side(style="thin"),
                        top=Side(style="thin"),  bottom=Side(style="thin")
                    )

                    # Title rows (same format as original)
                    ws1["A1"] = "PERMAWELD PVT LTD."
                    ws1["A1"].font = Font(bold=True, size=14)
                    ws1["A2"] = "SALES Register"
                    ws1["A2"].font = Font(bold=True, size=12)
                    ws1["A3"] = f"{from_date.strftime('%d-%b-%y')} to {to_date.strftime('%d-%b-%y')}"
                    ws1["A3"].font = Font(italic=True, size=10)

                    # Column headers (Row 4)
                    headers = ["Date","client name","Consignee","Voucher No.","","Narration","Quantity","Rate","Value","Gross Total"]
                    for col_idx, header in enumerate(headers, 1):
                        cell = ws1.cell(row=4, column=col_idx, value=header)
                        cell.fill = header_fill
                        cell.font = header_font
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                        cell.border = border

                    # Data rows
                    col_map = {
                        "Date":"date", "client name":"client_name", "Consignee":"product",
                        "Voucher No.":"voucher_no", "":"", "Narration":"narration",
                        "Quantity":"quantity", "Rate":"rate", "Value":"value", "Gross Total":"gross_total"
                    }
                    for row_idx, (_, row) in enumerate(export_df.iterrows(), 5):
                        for col_idx, header in enumerate(headers, 1):
                            df_col = col_map.get(header, "")
                            if df_col and df_col in row.index:
                                val = row[df_col]
                                if header == "Date" and pd.notna(val):
                                    try:
                                        val = pd.Timestamp(val).to_pydatetime()
                                    except: pass
                                cell = ws1.cell(row=row_idx, column=col_idx, value=val)
                                if header == "Date" and hasattr(val, "strftime"):
                                    cell.number_format = "DD-MMM-YYYY"
                            else:
                                cell = ws1.cell(row=row_idx, column=col_idx, value="")
                            cell.border = border
                            # Alternate row color
                            if row_idx % 2 == 0:
                                cell.fill = PatternFill("solid", fgColor="E8F5E9")

                    # Grand total row
                    total_row = len(export_df) + 5
                    ws1.cell(row=total_row, column=1, value="Grand Total").font = Font(bold=True)
                    total_val = pd.to_numeric(export_df.get("gross_total", pd.Series()), errors="coerce").sum()
                    gt_cell = ws1.cell(row=total_row, column=10, value=total_val)
                    gt_cell.font = Font(bold=True)
                    gt_cell.fill = PatternFill("solid", fgColor="C8E6C9")

                    # Column widths
                    col_widths = [12,35,25,15,5,20,10,10,12,12]
                    for i, width in enumerate(col_widths, 1):
                        ws1.column_dimensions[get_column_letter(i)].width = width

                    # ── Sheet 2: Salesperson Data ────────────────
                    if not sp_filtered.empty:
                        ws2 = wb.create_sheet("Salesperson Data")
                        ws2["A1"] = "PERMAWELD — Salesperson Sales Data"
                        ws2["A1"].font = Font(bold=True, size=13)
                        ws2["A2"] = f"Period: {from_date} to {to_date}"

                        sp_cols = [c for c in ["salesperson","date","client_name","narration","quantity","rate","gross_total"] if c in sp_filtered.columns]
                        for col_idx, col in enumerate(sp_cols, 1):
                            cell = ws2.cell(row=4, column=col_idx, value=col.replace("_"," ").title())
                            cell.fill = header_fill
                            cell.font = header_font
                            cell.border = border

                        for row_idx, (_, row) in enumerate(sp_filtered.iterrows(), 5):
                            for col_idx, col in enumerate(sp_cols, 1):
                                cell = ws2.cell(row=row_idx, column=col_idx, value=row.get(col,""))
                                cell.border = border
                                if row_idx % 2 == 0:
                                    cell.fill = PatternFill("solid", fgColor="E8F5E9")

                        for i in range(1, len(sp_cols)+1):
                            ws2.column_dimensions[get_column_letter(i)].width = 18

                    # ── Sheet 3: Summary ─────────────────────────
                    ws3 = wb.create_sheet("Summary")
                    ws3["A1"] = "PERMAWELD SALES SUMMARY"
                    ws3["A1"].font = Font(bold=True, size=14, color="1B5E20")
                    ws3["A2"] = f"Period: {from_date} to {to_date}"

                    ws3["A4"] = "Total Revenue"
                    ws3["B4"] = total_val
                    ws3["B4"].font = Font(bold=True)

                    ws3["A5"] = "Total Transactions"
                    ws3["B5"] = len(export_df)

                    ws3["A6"] = "Total Clients"
                    ws3["B6"] = export_df["client_name"].nunique() if "client_name" in export_df.columns else 0

                    if "client_name" in export_df.columns and "gross_total" in export_df.columns:
                        ws3["A8"] = "Client-wise Revenue"
                        ws3["A8"].font = Font(bold=True)
                        ws3["A9"] = "Client"
                        ws3["B9"] = "Revenue (Rs)"
                        ws3["A9"].font = ws3["B9"].font = Font(bold=True)
                        ws3["A9"].fill = ws3["B9"].fill = header_fill
                        ws3["A9"].font = ws3["B9"].font = header_font

                        client_rev = export_df.groupby("client_name")["gross_total"].sum().sort_values(ascending=False)
                        for r_idx, (cl, rv) in enumerate(client_rev.items(), 10):
                            ws3.cell(row=r_idx, column=1, value=cl)
                            ws3.cell(row=r_idx, column=2, value=rv)
                            if r_idx % 2 == 0:
                                ws3.cell(row=r_idx, column=1).fill = PatternFill("solid", fgColor="E8F5E9")
                                ws3.cell(row=r_idx, column=2).fill = PatternFill("solid", fgColor="E8F5E9")

                    ws3.column_dimensions["A"].width = 35
                    ws3.column_dimensions["B"].width = 18

                    # Save to buffer
                    buffer = io.BytesIO()
                    wb.save(buffer)
                    buffer.seek(0)

                    fname = f"Permaweld_Sales_{from_date.strftime('%d%b%Y')}_to_{to_date.strftime('%d%b%Y')}.xlsx"
                    st.success(f"✅ Excel ready! {len(export_df)} rows | Rs {total_val:,.0f}")
                    st.download_button(
                        label="📥 Download Sales Excel",
                        data=buffer,
                        file_name=fname,
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        use_container_width=True,
                        key="sales_download"
                    )
                except Exception as e:
                    st.error(f"Export error: {e}")

# ════════════════════════════════════════════════════════════
# TENDER
# ════════════════════════════════════════════════════════════
def show_tender(df2=None):
    ph("📝 Tender Intelligence", "Smart Auto-Load — PMS, CTRL, Refinery — All Years")

    try:
        from utils.tender_loader import (
            load_tender_data, get_available_tender_years,
            get_combined_tender_df, get_tender_summary, reset_cache
        )
    except Exception as e:
        st.error(f"tender_loader error: {e}")
        st.info("Copy tender_loader.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\utils\\")
        return

    # ── Year + Sheet Selector ─────────────────────────────────
    years     = get_available_tender_years()
    c1,c2,c3  = st.columns([2,2,1])
    sel_year  = c1.selectbox("📅 Year:", ["All Years"] + years, key="t_year")
    year_arg  = None if sel_year == "All Years" else sel_year

    data      = load_tender_data(year=year_arg)
    sheet_types = list(set([v["sheet_name"].iloc[0] for v in data.values() if not v.empty and "sheet_name" in v.columns]))
    sel_sheet = c2.selectbox("📂 Sheet:", ["All Sheets"] + sheet_types, key="t_sheet")
    if c3.button("🔄 Refresh", key="t_refresh"):
        reset_cache(); st.rerun()

    sheet_arg = None if sel_sheet == "All Sheets" else sel_sheet
    df_all    = get_combined_tender_df(year=year_arg, sheet_type=sheet_arg)
    summary   = get_tender_summary(year=year_arg)

    tab1,tab2,tab3,tab_saved,tab_aw,tab_inv,tab4,tab5 = st.tabs(["📊 Overview","📋 Data","➕ New Tender","📋 Saved Tenders","🏆 Awarded","🧾 Sales Invoice","🎨 PPT","📄 PDF"])

    # ══ TAB 1: OVERVIEW ══════════════════════════════════════
    with tab1:
        # KPIs
        c1,c2,c3,c4,c5 = st.columns(5)
        c1.metric("📋 Total",        summary["total_tenders"])
        c2.metric("💰 Total Value",  fmt_inr(summary["total_value"]))
        c3.metric("✅ PO Received",  summary["po_received"])
        c4.metric("📈 Win Rate",     f"{summary['win_rate']:.1f}%")
        c5.metric("🏆 Top Client",   str(summary["top_client"])[:18])
        st.markdown("<br>", unsafe_allow_html=True)

        # ── Second KPI row: quantity, base value, GST ─────────
        if not df_all.empty and "tender_value" in df_all.columns:
            c6,c7,c8,c9,c10 = st.columns(5)
            total_qty = pd.to_numeric(df_all["quantity"], errors="coerce").fillna(0).sum() if "quantity" in df_all.columns else 0
            base_val  = df_all["tender_value"].sum()
            subtotal  = base_val
            is_kar = True
            if "state" in df_all.columns and not df_all["state"].dropna().empty:
                most_state = df_all["state"].mode().iloc[0]
                is_kar = most_state.strip().lower() == "karnataka"
            c6.metric("📦 Total Quantity", f"{total_qty:,.2f}")
            c7.metric("💵 Base Value",     fmt_inr(base_val))
            c8.metric("🔢 Subtotal",       fmt_inr(subtotal))
            if is_kar:
                c9.metric("🏷️ CGST (9%)",  fmt_inr(subtotal * 0.09))
                c10.metric("🏷️ SGST (9%)", fmt_inr(subtotal * 0.09))
            else:
                c9.metric("🏷️ IGST (18%)",  fmt_inr(subtotal * 0.18))
                c10.metric("💰 Grand Total", fmt_inr(subtotal * 1.18))
            st.markdown("<br>", unsafe_allow_html=True)

        if df_all.empty:
            st.info("No data found. Check tender_data.xlsx")
        else:
            # ── Row 1 Charts ──────────────────────────────────
            c1,c2,c3 = st.columns(3)

            with c1:
                if "po_status" in df_all.columns:
                    ps = df_all["po_status"].replace("","Unknown").value_counts().reset_index()
                    ps.columns = ["Status","Count"]
                    fig = go.Figure(go.Pie(
                        labels=ps["Status"], values=ps["Count"], hole=0.55,
                        marker=dict(colors=GC[:len(ps)], line=dict(color="white",width=2)),
                        hovertemplate="<b>%{label}</b><br>%{value}<extra></extra>"
                    ))
                    fig.update_layout(**PL, height=280, title="PO Status")
                    st.plotly_chart(fig, use_container_width=True)

            with c2:
                if "sheet_name" in df_all.columns and "tender_value" in df_all.columns:
                    sv = df_all.groupby("sheet_name")["tender_value"].sum().reset_index()
                    fig2 = go.Figure(go.Pie(
                        labels=sv["sheet_name"], values=sv["tender_value"], hole=0.55,
                        marker=dict(colors=["#1B5E20","#1565C0","#E65100","#6A1B9A"],
                                   line=dict(color="white",width=2)),
                        hovertemplate="<b>%{label}</b><br>Rs %{value:,.0f}<extra></extra>"
                    ))
                    fig2.update_layout(**PL, height=280, title="Value by Category")
                    st.plotly_chart(fig2, use_container_width=True)

            with c3:
                if "year" in df_all.columns and "tender_value" in df_all.columns:
                    yv = df_all.groupby("year")["tender_value"].sum().reset_index()
                    fig3 = go.Figure(go.Bar(
                        x=yv["year"], y=yv["tender_value"],
                        marker=dict(color=yv["tender_value"],
                                   colorscale=[[0,"#C8E6C9"],[1,"#1B5E20"]]),
                        text=[fmt_inr(v) for v in yv["tender_value"]],
                        textposition="outside", textfont=dict(size=10)
                    ))
                    fig3.update_layout(**PL, height=280, title="Year-wise Value",
                                       xaxis=dict(showgrid=False),
                                       yaxis=dict(showgrid=True,gridcolor="#E8F5E9"))
                    st.plotly_chart(fig3, use_container_width=True)

            # ── Row 2 Charts ──────────────────────────────────
            c1,c2 = st.columns(2)

            with c1:
                if "client_name" in df_all.columns and "tender_value" in df_all.columns:
                    top = df_all[df_all["client_name"].str.strip()!=""].groupby("client_name")["tender_value"].sum().nlargest(10).reset_index()
                    fig4 = go.Figure(go.Bar(
                        x=top["tender_value"], y=top["client_name"], orientation="h",
                        marker=dict(color=top["tender_value"],
                                   colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]]),
                        text=[fmt_inr(v) for v in top["tender_value"]],
                        textposition="outside", textfont=dict(size=9)
                    ))
                    fig4.update_layout(**PL, height=350, title="Top 10 Clients",
                                       xaxis=dict(showgrid=True,gridcolor="#E8F5E9"),
                                       yaxis=dict(showgrid=False))
                    st.plotly_chart(fig4, use_container_width=True)

            with c2:
                if "product" in df_all.columns and "tender_value" in df_all.columns:
                    pv = df_all[df_all["product"].str.strip()!=""].groupby("product")["tender_value"].sum().nlargest(8).reset_index()
                    fig5 = go.Figure(go.Bar(
                        x=pv["tender_value"], y=pv["product"], orientation="h",
                        marker=dict(color=pv["tender_value"],
                                   colorscale=[[0,"#C8E6C9"],[1,"#1565C0"]]),
                        text=[fmt_inr(v) for v in pv["tender_value"]],
                        textposition="outside", textfont=dict(size=9)
                    ))
                    fig5.update_layout(**PL, height=350, title="Top Products/Services",
                                       xaxis=dict(showgrid=True,gridcolor="#E8F5E9"),
                                       yaxis=dict(showgrid=False))
                    st.plotly_chart(fig5, use_container_width=True)

            # ── Sheet-wise breakdown ──────────────────────────
            st.markdown('<div class="section-header">📂 Sheet-wise Summary</div>', unsafe_allow_html=True)
            sh_cols = st.columns(len(sheet_types)) if sheet_types else st.columns(1)
            for i,stype in enumerate(sheet_types):
                sdf = df_all[df_all["sheet_name"]==stype] if "sheet_name" in df_all.columns else pd.DataFrame()
                with sh_cols[i]:
                    val = sdf["tender_value"].sum() if not sdf.empty and "tender_value" in sdf.columns else 0
                    st.markdown(f"""
                    <div style="background:linear-gradient(135deg,#E8F5E9,#F1F8E9);border:1px solid #C8E6C9;
                    border-radius:12px;padding:1rem;text-align:center;">
                    <h3 style="color:#1B5E20;margin:0;">{stype}</h3>
                    <p style="font-size:1.4rem;font-weight:700;color:#2E7D32;margin:5px 0;">{len(sdf)}</p>
                    <p style="font-size:0.8rem;color:#558B2F;margin:0;">{fmt_inr(val)}</p>
                    </div>""", unsafe_allow_html=True)

    # ══ TAB 2: DATA ══════════════════════════════════════════
    with tab2:
        if df_all.empty:
            st.info("No data found.")
        else:
            f1,f2,f3 = st.columns(3)
            search = f1.text_input("🔍 Search:", key="t_srch")
            if "sheet_name" in df_all.columns:
                sf = f2.selectbox("Sheet:", ["All"]+df_all["sheet_name"].dropna().unique().tolist(), key="t_sf")
            else:
                sf = "All"
            if "po_status" in df_all.columns:
                pf = f3.selectbox("PO Status:", ["All"]+df_all["po_status"].replace("","Unknown").dropna().unique().tolist(), key="t_pf")
            else:
                pf = "All"

            df_show = df_all.copy()
            if search:
                mask = pd.Series([False]*len(df_show), index=df_show.index)
                for col in df_show.select_dtypes(include="object").columns:
                    mask = mask | df_show[col].astype(str).str.contains(search, case=False, na=False)
                df_show = df_show[mask]
            if sf != "All" and "sheet_name" in df_show.columns:
                df_show = df_show[df_show["sheet_name"]==sf]
            if pf != "All" and "po_status" in df_show.columns:
                df_show = df_show[df_show["po_status"].replace("","Unknown")==pf]

            # Show clean columns
            hide = ["source_file"]
            show_cols = [c for c in df_show.columns if c not in hide]
            st.dataframe(df_show[show_cols], use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(df_show)} of {len(df_all)} records")
            csv = df_show[show_cols].to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download CSV", data=csv,
                               file_name=f"tenders_{sel_year}.csv", mime="text/csv", key="dl_t")

    # ══ TAB 3: NEW TENDER ════════════════════════════════════
    with tab3:
        st.markdown('<div class="section-header">➕ New Tender / Quotation</div>', unsafe_allow_html=True)
        try:
            from modules_data import load_tenders, save_tender, delete_tender, get_next_offer_no, INDIAN_STATES
        except Exception as e:
            st.error(f"modules_data error: {e}"); st.stop()

        tenders   = load_tenders()
        offer_nos = ["New"] + [t["offer_no"] for t in tenders]
        sel       = st.selectbox("Select or New:", offer_nos, key="t_sel")
        existing  = next((t for t in tenders if t["offer_no"]==sel), {}) if sel!="New" else {}

        # ── Reset selectbox values when switching records ─────────
        if st.session_state.get("_t_prev_sel") != sel:
            st.session_state["t_category_sel"] = existing.get("category", "Product")
            st.session_state["t_state"]         = existing.get("state", "Karnataka")
            st.session_state["t_status"]        = existing.get("status", "Pending")
            st.session_state["_t_prev_sel"]     = sel

        # ── Row 1: Offer No | Category (pos 2) | Date ────────────
        c1,c2,c3 = st.columns(3)
        offer_no = c1.text_input("Offer No.:", value=existing.get("offer_no", get_next_offer_no()), key="t_offerno")
        category = c2.selectbox("Category:", ["Product","Service"],
                                 key="t_category_sel")
        _t_date_val = pd.to_datetime(existing.get("date", datetime.now().strftime("%Y-%m-%d"))).date() if existing.get("date") else datetime.now().date()
        date = c3.date_input("Date:", value=_t_date_val, key="t_date")

        # ── Row 2: Client | Address ───────────────────────────────
        c1,c2 = st.columns(2)
        client  = client_selectbox("Client:", "t_client", default=existing.get("client_name",""), col=c1)
        address = c2.text_area("Address:", value=existing.get("address",""), height=70, key="t_address")

        # ── Row 3: State | Value | Status ────────────────────────
        c1,c2,c3 = st.columns(3)
        state  = c1.selectbox("State:", INDIAN_STATES, key="t_state")
        value  = c2.number_input("Value (Rs):", min_value=0.0, value=float(existing.get("tender_value",0)), step=1000.0, key="t_value")
        _t_stat_opts = ["Pending","Won","Lost","Cancelled"]
        status = c3.selectbox("Status:", _t_stat_opts, key="t_status")

        # ── Category-specific section (dynamic — no form needed) ─
        pt=""; qty=""; unt="KG"; st_=""; aud=""; nau=""
        if category == "Product":
            st.markdown("**📦 Product Details:**")
            try:
                from utils.stock_loader import get_product_list, get_product_details
                products = get_product_list()
            except: products = []
            c1,c2,c3 = st.columns(3)
            if products:
                pt_opts = ["-- Type manually --"] + products
                pt_sel  = c1.selectbox("Select Product:", pt_opts, key="t_prod_sel")
                pt      = pt_sel if pt_sel != "-- Type manually --" else c1.text_input("Product:", value=existing.get("product_type",""), key="t_pt_m")
                pdet    = get_product_details(pt) if pt != "-- Type manually --" else {}
            else:
                pt   = c1.text_input("Product Type:", value=existing.get("product_type",""), key="t_pt")
                pdet = {}
            qty = c2.text_input("Quantity:", value=existing.get("quantity",""), key="t_qty")
            unt = c3.text_input("Unit:", value=pdet.get("unit", existing.get("unit","KG")), key="t_unt")
            c1,c2,c3 = st.columns(3)
            price = c1.number_input("Price/Unit (Rs):", min_value=0.0,
                                     value=float(pdet.get("price_per_unit",0)),
                                     step=100.0, key="t_price")
            try: qty_num = float(qty)
            except: qty_num = 0
            gross = qty_num * price
            c2.metric("📦 Stock Available", f"{pdet.get('current_stock',0):,.0f} {unt}" if pdet else "N/A")
            c3.metric("💰 Gross Total", fmt_inr(gross, exact=True))
        else:
            st.markdown("**🔧 Service Details:**")
            c1,c2,c3 = st.columns(3)
            st_ = c1.text_input("Service Type:", value=existing.get("service_type",""), key="t_stype")
            aud = c2.text_input("Audit Type:",   value=existing.get("audit_type",""),   key="t_atype")
            nau = c3.text_input("No. Audits:",   value=existing.get("no_audits",""),    key="t_naud")

        # ── GST Section ───────────────────────────────────────────
        st.markdown("**🏷️ GST Calculation:**")
        # Service: subtotal = Value per audit × No. of Audits
        if category == "Service":
            try: nau_num = float(nau) if nau else 1.0
            except: nau_num = 1.0
            subtotal = value * nau_num
            if nau_num > 1:
                st.caption(f"Rs {fmt_inr(value, exact=True)} × {nau_num:.0f} audits = {fmt_inr(subtotal, exact=True)}")
        else:
            subtotal = value
        is_kar    = state.strip().lower() == "karnataka"
        if is_kar:
            st.markdown('<div class="alert-green">📍 Karnataka → CGST + SGST</div>', unsafe_allow_html=True)
            c1,c2,c3,c4 = st.columns(4)
            t_cgst_pct = c1.number_input("CGST %:", min_value=0.0, max_value=28.0, value=9.0, step=0.5, key="t_cgst")
            t_sgst_pct = c2.number_input("SGST %:", min_value=0.0, max_value=28.0, value=9.0, step=0.5, key="t_sgst")
            t_cgst_amt = subtotal * t_cgst_pct / 100
            t_sgst_amt = subtotal * t_sgst_pct / 100
            t_gst_amt  = t_cgst_amt + t_sgst_amt
            c3.metric("CGST Amount", fmt_inr(t_cgst_amt, exact=True))
            c4.metric("SGST Amount", fmt_inr(t_sgst_amt, exact=True))
            t_gst_type = "CGST+SGST"; t_igst_pct = 0.0; t_igst_amt = 0.0
        else:
            st.markdown('<div class="alert-amber">🌐 Outside Karnataka → IGST</div>', unsafe_allow_html=True)
            c1,c2 = st.columns(2)
            t_igst_pct = c1.number_input("IGST %:", min_value=0.0, max_value=28.0, value=18.0, step=0.5, key="t_igst")
            t_igst_amt = subtotal * t_igst_pct / 100
            t_gst_amt  = t_igst_amt
            c2.metric("IGST Amount", fmt_inr(t_igst_amt, exact=True))
            t_gst_type = "IGST"; t_cgst_pct = 0.0; t_cgst_amt = 0.0; t_sgst_pct = 0.0; t_sgst_amt = 0.0

        t_grand_total = subtotal + t_gst_amt
        st.markdown("---")
        c1,c2,c3 = st.columns(3)
        c1.metric("Subtotal",    fmt_inr(subtotal,      exact=True))
        c2.metric("GST Amount",  fmt_inr(t_gst_amt,     exact=True))
        c3.metric("Grand Total", fmt_inr(t_grand_total, exact=True))
        st.markdown("---")

        validity = st.text_input("Validity (days):", value=existing.get("validity","30"), key="t_validity")
        remarks  = st.text_area("Remarks:", value=existing.get("remarks",""), height=60, key="t_remarks")

        if st.button("💾 Save Tender", type="primary", use_container_width=True, key="t_save"):
            data2 = {
                "offer_no":offer_no,"date":str(date),"category":category,
                "client_name":client,"address":address,"state":state,
                "tender_value":value,"status":status,"validity":validity,
                "remarks":remarks,"subtotal":subtotal,"gst_type":t_gst_type,
                "gst_amount":t_gst_amt,"grand_total":t_grand_total,
                "created_at":datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            if category=="Product":
                data2.update({"product_type":pt,"quantity":qty,"unit":unt})
            else:
                data2.update({"service_type":st_,"audit_type":aud,"no_audits":nau})
            if save_tender(data2):
                st.success(f"✅ Saved: {offer_no}")
                # Cross-desk notifications
                _role_now = st.session_state.get("role","desk2")
                if status == "Won":
                    add_cross_notif(
                        from_desk=_role_now, to_desks=["desk1"],
                        ntype="tender_won",
                        title=f"🏆 New Order — {client}",
                        message=f"Tender {offer_no} WON! Client: {client} | Value: Rs {value:,.0f} | Desk 1 — please follow up and prepare invoice.",
                        data={"offer_no": offer_no, "client": client, "value": value}
                    )
                    add_cross_notif(
                        from_desk=_role_now, to_desks=["desk3"],
                        ntype="tender_won_accounts",
                        title=f"💰 Prepare Invoice — {client}",
                        message=f"Tender {offer_no} won. Client: {client} | Value: Rs {value:,.0f} | Please prepare billing entry.",
                        data={"offer_no": offer_no, "client": client, "value": value}
                    )
                elif status == "Lost":
                    add_cross_notif(
                        from_desk=_role_now, to_desks=["desk1"],
                        ntype="tender_lost",
                        title=f"❌ Tender Lost — {client}",
                        message=f"Tender {offer_no} lost. Client: {client} | Value: Rs {value:,.0f} | Plan for next opportunity.",
                        data={"offer_no": offer_no, "client": client, "value": value}
                    )
                reset_cache(); st.rerun()
            else: st.error("Save failed!")

        if sel!="New":
            if st.button(f"🗑️ Delete {sel}", key="del_t"):
                delete_tender(sel); reset_cache(); st.success("Deleted!"); st.rerun()

    # ══ TAB: SAVED TENDERS ══════════════════════════════════
    with tab_saved:
        st.markdown('<div class="section-header">📋 Saved Tenders</div>', unsafe_allow_html=True)
        try:
            from modules_data import load_tenders as _lt
        except Exception as e:
            st.error(f"Error: {e}"); _lt = lambda: []

        _all_tenders = _lt()

        if not _all_tenders:
            st.info("No saved tenders yet. Use the 'New Tender' tab to add an entry.")
        else:
            # ── Financial Year helper ──────────────────────────
            def _get_fy(date_str):
                try:
                    d = pd.to_datetime(date_str)
                    if d.month >= 4:
                        return f"{d.year}-{str(d.year+1)[2:]}"
                    else:
                        return f"{d.year-1}-{str(d.year)[2:]}"
                except:
                    return "Unknown"

            # Build DataFrame
            _td = pd.DataFrame(_all_tenders)
            if "date" in _td.columns:
                _td["Financial Year"] = _td["date"].apply(_get_fy)
            else:
                _td["Financial Year"] = "Unknown"

            # ── Filters ──────────────────────────────────────
            fc1,fc2,fc3,fc4 = st.columns(4)
            _fy_opts = ["All Years"] + sorted(_td["Financial Year"].dropna().unique().tolist(), reverse=True)
            _sel_fy  = fc1.selectbox("📅 Financial Year:", _fy_opts, key="st_fy")
            _cat_opts = ["All"] + sorted(_td["category"].dropna().unique().tolist()) if "category" in _td.columns else ["All"]
            _sel_cat = fc2.selectbox("📂 Category:", _cat_opts, key="st_cat")
            _stat_opts = ["All"] + sorted(_td["status"].dropna().unique().tolist()) if "status" in _td.columns else ["All"]
            _sel_stat = fc3.selectbox("✅ Status:", _stat_opts, key="st_stat")
            _srch_t   = fc4.text_input("🔍 Search:", key="st_srch")

            _tf = _td.copy()
            if _sel_fy  != "All Years" and "Financial Year" in _tf.columns:
                _tf = _tf[_tf["Financial Year"] == _sel_fy]
            if _sel_cat != "All" and "category" in _tf.columns:
                _tf = _tf[_tf["category"] == _sel_cat]
            if _sel_stat != "All" and "status" in _tf.columns:
                _tf = _tf[_tf["status"] == _sel_stat]
            if _srch_t:
                _mask = pd.Series([False]*len(_tf), index=_tf.index)
                for _c in _tf.select_dtypes(include="object").columns:
                    _mask |= _tf[_c].astype(str).str.contains(_srch_t, case=False, na=False)
                _tf = _tf[_mask]

            # ── Summary Metrics ───────────────────────────────
            c1,c2,c3,c4 = st.columns(4)
            _val_col = "grand_total" if "grand_total" in _tf.columns else "tender_value"
            _total_val = pd.to_numeric(_tf[_val_col], errors="coerce").fillna(0).sum() if _val_col in _tf.columns else 0
            c1.metric("📋 Total Tenders", len(_tf))
            c2.metric("💰 Total Value",   fmt_inr(_total_val))
            _won = len(_tf[_tf["status"]=="Won"]) if "status" in _tf.columns else 0
            c3.metric("🏆 Won",           _won)
            _pend = len(_tf[_tf["status"]=="Pending"]) if "status" in _tf.columns else 0
            c4.metric("⏳ Pending",       _pend)
            st.markdown("<br>", unsafe_allow_html=True)

            # ── Table display ─────────────────────────────────
            _show_cols = [c for c in [
                "offer_no","date","Financial Year","category","client_name",
                "product_type","service_type","tender_value","gst_amount",
                "grand_total","status","validity","remarks"
            ] if c in _tf.columns]
            _display = _tf[_show_cols].copy()
            _col_rename = {
                "offer_no":"Offer No.", "date":"Date", "category":"Category",
                "client_name":"Client", "product_type":"Product",
                "service_type":"Service Type", "tender_value":"Value (Rs)",
                "gst_amount":"GST (Rs)", "grand_total":"Grand Total (Rs)",
                "status":"Status", "validity":"Validity (days)", "remarks":"Remarks"
            }
            _display.rename(columns=_col_rename, inplace=True)
            st.dataframe(_display, use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(_tf)} of {len(_all_tenders)} records")

            # ── 1-Click: Won Tender → Invoice Convert ─────────
            _won_tenders = [t for t in _all_tenders if t.get("status") == "Won"]
            if _won_tenders:
                st.markdown("---")
                st.markdown('<div class="section-header">🧾 Convert Won Tender → Billing Invoice (1-Click)</div>', unsafe_allow_html=True)
                st.caption("Select a won tender below and click Convert — a billing draft is auto-created for Desk 3.")

                _wt_opts = {f"{t.get('offer_no','')} | {t.get('client_name','')} | Rs {float(t.get('grand_total',t.get('tender_value',0)) or 0):,.0f}": t for t in _won_tenders}
                _wt_sel_label = st.selectbox("Select Won Tender:", list(_wt_opts.keys()), key="wt_conv_sel")
                _wt_sel = _wt_opts[_wt_sel_label]

                _wt_c1, _wt_c2, _wt_c3 = st.columns(3)
                _wt_c1.info(f"**Client:** {_wt_sel.get('client_name','')}")
                _wt_c2.info(f"**Value:** Rs {float(_wt_sel.get('grand_total', _wt_sel.get('tender_value',0)) or 0):,.0f}")
                _wt_c3.info(f"**Offer No:** {_wt_sel.get('offer_no','')}")

                if st.button("🧾 Convert to Billing Invoice", type="primary", use_container_width=True, key="wt_convert_btn"):
                    try:
                        import json as _wj
                        _inv_file = r"C:\Users\rajpu\Desktop\permaweld_ai\data\sales_invoices.json"
                        _bill_file = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"

                        # Build billing entry from tender
                        _wt_val   = float(_wt_sel.get("grand_total", _wt_sel.get("tender_value", 0)) or 0)
                        _wt_gst   = float(_wt_sel.get("gst_amount", 0) or 0)
                        _wt_sub   = float(_wt_sel.get("subtotal", _wt_val) or _wt_val)
                        _wt_svc   = _wt_sel.get("service_type", _wt_sel.get("product_type", ""))
                        _wt_grate = float(_wt_sel.get("gst_rate", 18) or 18)
                        _wt_date  = datetime.now().strftime("%Y-%m-%d")
                        _wt_cat   = _wt_sel.get("category", "")

                        # Generate invoice number
                        _inv_list = []
                        if os.path.exists(_inv_file):
                            with open(_inv_file, encoding="utf-8") as _f: _inv_list = _wj.load(_f)
                        _wt_inv_no = f"PWL/BILL/{datetime.now().year}/{len(_inv_list)+1:03d}"

                        _new_entry = {
                            "invoice_no":        _wt_inv_no,
                            "invoice_date":      _wt_date,
                            "ref_no":            _wt_sel.get("offer_no",""),
                            "client_name":       _wt_sel.get("client_name",""),
                            "category":          _wt_cat,
                            "service_type":      _wt_svc,
                            "subtotal":          _wt_sub,
                            "gst_rate":          _wt_grate,
                            "gst_amount":        _wt_gst,
                            "gst_type":          _wt_sel.get("gst_type","IGST"),
                            "cgst_amount":       _wt_sel.get("cgst_amount",0),
                            "sgst_amount":       _wt_sel.get("sgst_amount",0),
                            "igst_amount":       _wt_sel.get("igst_amount",0),
                            "grand_total":       _wt_val,
                            "outstanding_amount":_wt_val,
                            "payment_status":    "Pending",
                            "po_no":             _wt_sel.get("po_no",""),
                            "converted_from":    _wt_sel.get("offer_no",""),
                            "created_at":        datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "created_by":        st.session_state.get("role","desk2"),
                            "auto_converted":    True
                        }
                        _inv_list.append(_new_entry)
                        with open(_inv_file, "w", encoding="utf-8") as _f:
                            _wj.dump(_inv_list, _f, indent=2)

                        # Also write to billing Excel if exists
                        try:
                            from utils.data_entry import add_billing_entry
                            add_billing_entry({
                                "Date":              _wt_date,
                                "Invoice No":        _wt_inv_no,
                                "Ref No (Offer)":    _wt_sel.get("offer_no",""),
                                "Client Name":       _wt_sel.get("client_name",""),
                                "Category":          _wt_cat,
                                "Type of Service":   _wt_svc,
                                "Amount":            _wt_sub,
                                "GST Rate":          _wt_grate,
                                "GST Amount":        _wt_gst,
                                "Grand Total":       _wt_val,
                                "Outstanding Amount":_wt_val,
                                "Payment Status":    "Pending",
                            })
                        except: pass

                        # Cross-desk notification to Desk 3
                        add_cross_notif(
                            from_desk=st.session_state.get("role","desk2"),
                            to_desks=["desk3"],
                            ntype="invoice_ready",
                            title=f"🧾 Invoice Draft Ready — {_wt_sel.get('client_name','')}",
                            message=f"Invoice {_wt_inv_no} auto-generated from Tender {_wt_sel.get('offer_no','')}. Client: {_wt_sel.get('client_name','')} | Amount: Rs {_wt_val:,.0f} | Status: Pending. Please review in Accounts.",
                            data={"invoice_no": _wt_inv_no, "offer_no": _wt_sel.get("offer_no","")}
                        )
                        st.success(f"✅ Invoice {_wt_inv_no} created! Desk 3 notified automatically.")
                        st.balloons()
                    except Exception as _ce:
                        st.error(f"Convert error: {_ce}")

            # ── Excel Export ──────────────────────────────────
            st.markdown("---")
            st.markdown("**📤 Excel Export:**")
            ex1, ex2 = st.columns(2)

            # CSV quick download
            _csv_data = _display.to_csv(index=False).encode("utf-8")
            ex1.download_button(
                "⬇️ Download CSV",
                data=_csv_data,
                file_name=f"saved_tenders_{_sel_fy.replace(' ','_')}.csv",
                mime="text/csv",
                key="dl_saved_csv"
            )

            # Proper Excel download
            if ex2.button("📊 Generate Excel", key="gen_saved_xl"):
                try:
                    import io
                    from openpyxl import Workbook
                    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

                    wb_e = Workbook()
                    ws_e = wb_e.active
                    ws_e.title = f"Saved Tenders"

                    # Header style
                    hdr_fill  = PatternFill("solid", fgColor="1B5E20")
                    hdr_font  = Font(bold=True, color="FFFFFF", size=11)
                    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
                    thin      = Side(style="thin", color="CCCCCC")
                    bdr       = Border(left=thin, right=thin, top=thin, bottom=thin)

                    # Title row
                    ws_e.merge_cells(f"A1:{chr(64+len(_display.columns))}1")
                    ws_e["A1"] = f"PERMAWELD PVT LTD — Saved Tenders ({_sel_fy})"
                    ws_e["A1"].font      = Font(bold=True, size=13, color="1B5E20")
                    ws_e["A1"].alignment = Alignment(horizontal="center")
                    ws_e.row_dimensions[1].height = 28

                    # Column headers
                    for ci, col in enumerate(_display.columns, 1):
                        cell = ws_e.cell(row=2, column=ci, value=col)
                        cell.fill      = hdr_fill
                        cell.font      = hdr_font
                        cell.alignment = hdr_align
                        cell.border    = bdr
                    ws_e.row_dimensions[2].height = 22

                    # Data rows
                    for ri, row in enumerate(_display.itertuples(index=False), 3):
                        for ci, val in enumerate(row, 1):
                            cell = ws_e.cell(row=ri, column=ci, value=val)
                            cell.border    = bdr
                            cell.alignment = Alignment(vertical="center")
                            if ci in (8, 9, 10):  # Value columns
                                cell.number_format = '#,##0.00'
                            # Color rows by status
                            status_val = str(_display.iloc[ri-3].get("Status","")) if "Status" in _display.columns else ""
                            if status_val == "Won":
                                cell.fill = PatternFill("solid", fgColor="E8F5E9")
                            elif status_val == "Lost":
                                cell.fill = PatternFill("solid", fgColor="FFEBEE")
                            elif status_val == "Pending":
                                cell.fill = PatternFill("solid", fgColor="FFF8E1")

                    # Auto column width
                    for col in ws_e.columns:
                        max_len = max((len(str(c.value or "")) for c in col), default=10)
                        ws_e.column_dimensions[col[0].column_letter].width = min(max_len + 4, 30)

                    # Summary sheet
                    ws_s = wb_e.create_sheet("Summary")
                    ws_s["A1"] = "SUMMARY"
                    ws_s["A1"].font = Font(bold=True, size=12, color="1B5E20")
                    ws_s["A2"] = "Financial Year";  ws_s["B2"] = _sel_fy
                    ws_s["A3"] = "Total Tenders";   ws_s["B3"] = len(_tf)
                    ws_s["A4"] = "Total Value (Rs)"; ws_s["B4"] = round(_total_val, 2)
                    ws_s["A5"] = "Won";              ws_s["B5"] = _won
                    ws_s["A6"] = "Pending";          ws_s["B6"] = _pend
                    ws_s["B4"].number_format = '#,##0.00'

                    _xl_buf = io.BytesIO()
                    wb_e.save(_xl_buf)
                    _xl_buf.seek(0)

                    st.download_button(
                        "📥 Download Excel Now",
                        data=_xl_buf.getvalue(),
                        file_name=f"Permaweld_Saved_Tenders_{_sel_fy.replace('-','_')}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        key="dl_saved_xl"
                    )
                    st.success("Excel ready! Click the download button above.")
                except Exception as _xe:
                    st.error(f"Excel error: {_xe}")

    # ══ TAB: AWARDED ════════════════════════════════════════
    with tab_aw:
        st.markdown('<div class="section-header">🏆 Awarded Orders</div>', unsafe_allow_html=True)
        try:
            from modules_data import (load_tenders, save_tender, load_awarded,
                                      save_awarded, get_awarded_df, INDIAN_STATES)
        except Exception as e:
            st.error(f"modules_data error: {e}"); st.stop()

        aw_t1, aw_t2 = st.tabs(["📋 Awarded List", "➕ Add Awarded"])

        # ── Awarded List ──────────────────────────────────────
        with aw_t1:
            df_aw = get_awarded_df()
            if df_aw.empty:
                st.info("No awarded orders yet. Add from '➕ Add Awarded' tab.")
            else:
                c1,c2,c3 = st.columns(3)
                c1.metric("🏆 Total Awarded", len(df_aw))
                if "awarded_value" in df_aw.columns:
                    df_aw["awarded_value"] = pd.to_numeric(df_aw["awarded_value"], errors="coerce").fillna(0)
                    c2.metric("💰 Total Value", fmt_inr(df_aw["awarded_value"].sum()))
                if "category" in df_aw.columns:
                    c3.metric("📦 Products", len(df_aw[df_aw["category"]=="Product"]))
                st.markdown("<br>", unsafe_allow_html=True)
                st.dataframe(df_aw, use_container_width=True, hide_index=True)
                csv = df_aw.to_csv(index=False).encode("utf-8")
                st.download_button("⬇️ Download", data=csv,
                                   file_name="awarded.csv", mime="text/csv", key="dl_aw")

        # ── Add Awarded ───────────────────────────────────────
        with aw_t2:
            tenders   = load_tenders()
            all_offer = [t["offer_no"] for t in tenders] if tenders else []
            awarded   = load_awarded()
            aw_offers = ["New"] + [a["offer_no"] for a in awarded]

            sel_aw    = st.selectbox("Select Offer No.:", all_offer if all_offer else ["No tenders yet"], key="aw_sel")
            tender_data = next((t for t in tenders if t["offer_no"]==sel_aw), {})

            with st.form("awarded_form"):
                st.markdown("**Awarded Details:**")
                c1,c2 = st.columns(2)
                aw_cat = c1.selectbox("Category:", ["Product","Service"],
                                       index=0 if tender_data.get("category","Product")=="Product" else 1,
                                       key="aw_cat")
                aw_offer = c2.text_input("Offer No.:", value=sel_aw, key="aw_offer")

                c1,c2 = st.columns(2)
                aw_client  = client_selectbox_form("Client Name:", "aw_client", default=tender_data.get("client_name",""), container=c1)
                aw_address = c2.text_area("Address:",       value=tender_data.get("address",""), height=70)

                c1,c2,c3 = st.columns(3)
                aw_value = c1.number_input("Awarded Value (Rs):",
                                            min_value=0.0,
                                            value=float(tender_data.get("tender_value",0)),
                                            step=1000.0)
                aw_po_no   = c2.text_input("PO Number:", value="")
                aw_po_date = c3.date_input("PO Date:", value=datetime.now().date())

                # ── Common Audit / Service Fields (all categories) ──
                st.markdown("**🔧 Service / Audit Details:**")
                c1,c2,c3 = st.columns(3)
                aw_service_type = c1.text_input("Type of Service/Audit:",
                                                 value=tender_data.get("service_type",""))
                aw_audit_type   = c2.text_input("Type of Audit:",
                                                 value=tender_data.get("type_of_audit", tender_data.get("audit_type","")))
                aw_no_audits   = c3.text_input("No. of Audits:",
                                                value=tender_data.get("no_of_audits", tender_data.get("no_audits","")))
                c1,c2,c3 = st.columns(3)
                aw_po_validity = c1.text_input("PO Validity (months):",
                                                value=tender_data.get("po_validity", tender_data.get("validity","12")))
                aw_frequency   = c2.text_input("Frequency:", value="Monthly")
                aw_scope       = c3.text_input("Scope of Work:", value="")
                aw_location    = st.text_input("Location:", value="")

                aw_remarks = st.text_area("Remarks:", height=60)

                if st.form_submit_button("💾 Save Awarded Order",
                                          type="primary", use_container_width=True):
                    aw_data = {
                        "offer_no":      aw_offer,
                        "category":      aw_cat,
                        "client_name":   aw_client,
                        "address":       aw_address,
                        "awarded_value": aw_value,
                        "po_no":         aw_po_no,
                        "po_date":       str(aw_po_date),
                        "service_type":  aw_service_type,
                        "type_of_audit": aw_audit_type,
                        "no_of_audits":  aw_no_audits,
                        "po_validity":   aw_po_validity,
                        "frequency":     aw_frequency,
                        "scope":         aw_scope,
                        "location":      aw_location,
                        "remarks":       aw_remarks,
                        "created_at":    datetime.now().strftime("%Y-%m-%d %H:%M"),
                    }

                    if save_awarded(aw_data):
                        # Update tender status to Won
                        if tender_data:
                            tender_data["status"] = "Won"
                            save_tender(tender_data)
                        st.success(f"✅ Awarded order saved!")
                        st.rerun()
                    else:
                        st.error("❌ Save failed!")

    # ══ TAB: SALES INVOICE (Desk 2) ═════════════════════════
    with tab_inv:
        st.markdown('<div class="section-header">🧾 Sales Invoice</div>', unsafe_allow_html=True)
        try:
            from modules_data import (load_sales_invoices, save_sales_invoice,
                                      get_sales_invoice_df, calculate_gst,
                                      get_next_invoice_no, INDIAN_STATES, GST_RATES)
        except Exception as e:
            st.error(f"Module error: {e}"); st.stop()

        inv2_t1, inv2_t2 = st.tabs(["📋 All Invoices", "➕ New Invoice"])

        with inv2_t1:
            df_inv2 = get_sales_invoice_df()
            if df_inv2.empty:
                st.info("No invoices yet. Create from '➕ New Invoice' tab.")
            else:
                c1,c2,c3 = st.columns(3)
                if "grand_total" in df_inv2.columns:
                    df_inv2["grand_total"] = pd.to_numeric(df_inv2["grand_total"], errors="coerce").fillna(0)
                    c1.metric("Total Invoices", len(df_inv2))
                    c2.metric("Total Billed",   fmt_inr(df_inv2["grand_total"].sum()))
                if "gst_amount" in df_inv2.columns:
                    df_inv2["gst_amount"] = pd.to_numeric(df_inv2["gst_amount"], errors="coerce").fillna(0)
                    c3.metric("Total GST", fmt_inr(df_inv2["gst_amount"].sum()))
                st.dataframe(df_inv2, use_container_width=True, hide_index=True)

        with inv2_t2:
            c1,c2,c3 = st.columns(3)
            inv2_no      = c1.text_input("Invoice No:", value=get_next_invoice_no(), key="inv2_no")
            inv2_date    = c2.date_input("Invoice Date:", key="inv2_date")
            inv2_po_date = c3.date_input("PO Date:", key="inv2_po_date")

            c1,c2 = st.columns(2)
            inv2_client  = client_selectbox("Client Name:", "inv2_client", col=c1)
            inv2_address = c2.text_area("Address:", height=70, key="inv2_addr")

            c1,c2,c3 = st.columns(3)
            inv2_state = c1.selectbox("State:", INDIAN_STATES,
                                       index=INDIAN_STATES.index("Karnataka") if "Karnataka" in INDIAN_STATES else 0,
                                       key="inv2_state")
            inv2_po_no   = c2.text_input("PO No:", key="inv2_pono")
            inv2_service = c3.text_input("Type of Service:", key="inv2_svc")

            st.markdown("**💰 Pricing:**")
            c1,c2,c3 = st.columns(3)
            inv2_qty   = c1.number_input("Quantity:", min_value=0.0, value=1.0, step=1.0, key="inv2_qty")
            inv2_price = c2.number_input("Per Unit Price (Rs):", min_value=0.0, value=0.0, step=100.0, key="inv2_price")
            inv2_total = inv2_qty * inv2_price
            c3.metric("Total Price", fmt_inr(inv2_total, exact=True))

            subtotal2 = inv2_total
            is_kar2   = inv2_state.strip().lower() == "karnataka"

            st.markdown("**🏷️ GST:**")
            if is_kar2:
                c1,c2,c3,c4 = st.columns(4)
                cgst2_pct = c1.number_input("CGST %:", min_value=0.0, max_value=28.0, value=9.0, step=0.5, key="inv2_cgst")
                sgst2_pct = c2.number_input("SGST %:", min_value=0.0, max_value=28.0, value=9.0, step=0.5, key="inv2_sgst")
                cgst2_amt = subtotal2 * cgst2_pct / 100
                sgst2_amt = subtotal2 * sgst2_pct / 100
                gst2_amt  = cgst2_amt + sgst2_amt
                c3.metric("CGST Amount", fmt_inr(cgst2_amt, exact=True))
                c4.metric("SGST Amount", fmt_inr(sgst2_amt, exact=True))
                gst2_type = "CGST+SGST"
                igst2_pct = 0.0; igst2_amt = 0.0
            else:
                c1,c2 = st.columns(2)
                igst2_pct = c1.number_input("IGST %:", min_value=0.0, max_value=28.0, value=18.0, step=0.5, key="inv2_igst")
                igst2_amt = subtotal2 * igst2_pct / 100
                gst2_amt  = igst2_amt
                c2.metric("IGST Amount", fmt_inr(igst2_amt, exact=True))
                gst2_type = "IGST"
                cgst2_pct = 0.0; cgst2_amt = 0.0; sgst2_pct = 0.0; sgst2_amt = 0.0

            grand2_total = subtotal2 + gst2_amt

            st.markdown("---")
            c1,c2,c3 = st.columns(3)
            c1.metric("Subtotal",    fmt_inr(subtotal2,    exact=True))
            c2.metric("GST Amount",  fmt_inr(gst2_amt,     exact=True))
            c3.metric("Grand Total", fmt_inr(grand2_total, exact=True))

            if st.button("💾 Save Invoice", type="primary", use_container_width=True, key="inv2_save"):
                if not inv2_client:
                    st.warning("Enter client name!")
                else:
                    inv2_data = {
                        "invoice_no":     inv2_no,
                        "invoice_date":   str(inv2_date),
                        "client_name":    inv2_client,
                        "address":        inv2_address,
                        "state":          inv2_state,
                        "po_no":          inv2_po_no,
                        "po_date":        str(inv2_po_date),
                        "service_type":   inv2_service,
                        "quantity":       inv2_qty,
                        "per_unit_price": inv2_price,
                        "subtotal":       subtotal2,
                        "gst_type":       gst2_type,
                        "cgst_pct":       cgst2_pct,
                        "sgst_pct":       sgst2_pct,
                        "cgst_amount":    cgst2_amt,
                        "sgst_amount":    sgst2_amt,
                        "igst_pct":       igst2_pct,
                        "igst_amount":    igst2_amt,
                        "gst_amount":     gst2_amt,
                        "gst_rate":       (cgst2_pct + sgst2_pct) if is_kar2 else igst2_pct,
                        "grand_total":    grand2_total,
                        "items":          [{"desc": inv2_service, "qty": inv2_qty,
                                            "unit": "Nos", "rate": inv2_price,
                                            "amount": inv2_total}],
                        "source":         "desk2",
                        "created_at":     datetime.now().strftime("%Y-%m-%d %H:%M"),
                    }
                    if save_sales_invoice(inv2_data):
                        st.success(f"✅ Invoice {inv2_no} saved!")
                        st.rerun()
                    else:
                        st.error("❌ Save failed!")

    # ══ TAB 4: PPT ═══════════════════════════════════════════
    with tab4:
        st.markdown('<div class="section-header">🎨 Tender Presentation</div>', unsafe_allow_html=True)
        try:
            from presentation_maker import generate_ppt_content, build_presentation
        except:
            st.error("Copy presentation_maker.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\"); st.stop()
        topic = st.text_input("Topic:", placeholder="Tender Proposal for HPCL", key="t_ppt_t")
        num   = st.slider("Slides:", 4,12,7, key="t_ppt_n")
        quick = ["Tender Proposal","Client Presentation","Technical Proposal","Service Overview","Product Capabilities"]
        qc    = st.columns(5)
        for i,q in enumerate(quick):
            if qc[i].button(q, key=f"tpq_{i}", use_container_width=True):
                st.session_state["_tppt"]=q; st.rerun()
        if st.session_state.get("_tppt"):
            topic = st.session_state["_tppt"]; st.info(f"Topic: {topic}")
        if st.button("🎨 Generate", type="primary", use_container_width=True, key="t_gppt"):
            if not topic: st.warning("Enter topic!")
            else:
                with st.spinner("Generating..."):
                    try:
                        c2 = generate_ppt_content(topic, num)
                        b  = build_presentation(c2)
                        st.success(f"✅ {c2.get('title','')}")
                        st.download_button("⬇️ Download PPT", data=b,
                            file_name=f"Tender_{topic[:20].replace(' ','_')}.pptx",
                            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                            key="t_dppt")
                        if "_tppt" in st.session_state: del st.session_state["_tppt"]
                    except Exception as e: st.error(f"Error: {e}")

    # ══ TAB 5: PDF ═══════════════════════════════════════════
    with tab5:
        st.markdown('<div class="section-header">📄 PDF Report</div>', unsafe_allow_html=True)
        if st.button("📄 Generate", type="primary", use_container_width=True, key="t_gpdf"):
            with st.spinner("Generating..."):
                try:
                    total_val = df_all["tender_value"].sum() if "tender_value" in df_all.columns else 0
                    show_cols = [c for c in df_all.columns if c not in ["source_file"]][:7]
                    header    = "".join([f"<th>{c}</th>" for c in show_cols])
                    rows      = "".join(["<tr>"+"".join([f"<td>{r.get(c,'')}</td>" for c in show_cols])+"</tr>" for _,r in df_all.head(30).iterrows()])
                    html = f"""<html><head><style>body{{font-family:Arial;margin:40px;}}h1{{color:#052e16;border-bottom:3px solid #16a34a;padding-bottom:10px;}}.kpi{{display:inline-block;background:#f0fdf4;border:1px solid #86efac;border-radius:8px;padding:15px 25px;margin:8px;text-align:center;}}.kv{{font-size:1.6rem;font-weight:bold;color:#052e16;}}.kl{{font-size:0.7rem;color:#166534;text-transform:uppercase;}}table{{width:100%;border-collapse:collapse;margin-top:15px;}}th{{background:#052e16;color:white;padding:8px;font-size:12px;}}td{{padding:6px;border-bottom:1px solid #e5e7eb;font-size:11px;}}</style></head><body>
                    <h1>Permaweld — Tender Report ({sel_year})</h1>
                    <p>Generated: {datetime.now().strftime("%d-%b-%Y %H:%M")}</p>
                    <div><div class="kpi"><div class="kv">{len(df_all)}</div><div class="kl">Total</div></div>
                    <div class="kpi"><div class="kv">{fmt_inr(total_val)}</div><div class="kl">Total Value</div></div>
                    <div class="kpi"><div class="kv">{summary["po_received"]}</div><div class="kl">PO Received</div></div>
                    <div class="kpi"><div class="kv">{summary["win_rate"]:.1f}%</div><div class="kl">Win Rate</div></div>
                    </div>
                    <table><tr>{header}</tr>{rows}</table></body></html>"""
                    st.download_button("⬇️ Download", data=html,
                        file_name=f"Tender_{datetime.now().strftime('%Y%m%d')}.html",
                        mime="text/html", key="t_dpdf")
                    st.info("Open → Ctrl+P → Save as PDF")
                    st.success("✅ Ready!")
                except Exception as e: st.error(f"Error: {e}")



def show_accounts(df3=None):
    ph("💳 Accounts & Finance Intelligence","Smart CA — P&L, GST, Salary, Outstanding, Working Capital")

    try:
        from smart_accounts import (
            load_all_billing, load_outstanding,
            calculate_pl, calculate_working_capital,
            calculate_gst_analysis, calculate_salary_analysis, ask_ca_agent
        )
        smart_ok = True
    except Exception as e:
        st.error(f"Smart accounts error: {e}")
        st.info("Copy smart_accounts.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\")
        smart_ok = False

    # ── Cached loaders — ttl=600 s (10 min) ──────────────────
    @st.cache_data(ttl=600)
    def _acc_pl():
        from smart_accounts import calculate_pl as _f
        return _f()

    @st.cache_data(ttl=600)
    def _acc_outstanding():
        from smart_accounts import load_outstanding as _f
        return _f()

    @st.cache_data(ttl=600)
    def _acc_billing():
        from smart_accounts import load_all_billing as _f
        return _f()

    @st.cache_data(ttl=600)
    def _acc_gst():
        from smart_accounts import calculate_gst_analysis as _f
        return _f()

    @st.cache_data(ttl=600)
    def _acc_wc():
        from smart_accounts import calculate_working_capital as _f
        return _f()

    @st.cache_data(ttl=600)
    def _acc_sal():
        from smart_accounts import calculate_salary_analysis as _f
        return _f()

    tab_pl, tab_cf, tab_gst, tab_wc, tab_sal, tab_out, tab_bill, tab_ca = st.tabs([
        "📊 P&L", "💸 Cash Flow", "🧾 GST", "⚙️ Working Capital",
        "👥 Salary", "📋 Outstanding", "📑 Billing", "🤖 CA Agent"
    ])

    # ── P&L TAB ───────────────────────────────────────────────
    with tab_pl:
        st.markdown('<div class="section-header">📊 Profit & Loss Statement</div>', unsafe_allow_html=True)
        if not smart_ok: st.warning("Smart accounts not available"); st.stop()

        with st.spinner("Loading P&L data..."):
            pl = _acc_pl()
        if pl.get("error"):
            st.error(f"Error: {pl['error']}"); st.stop()

        # KPIs
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("💰 Revenue",      fmt_inr(pl["total_revenue"]))
        c2.metric("📈 Gross Profit", fmt_inr(pl["gross_profit"]),  delta=f"{pl['gp_margin']:.1f}%")
        c3.metric("⚡ Net Profit",   fmt_inr(pl["net_profit"]),    delta=f"{pl['np_margin']:.1f}%")
        c4.metric("📋 Invoices",     pl["total_invoices"])
        st.markdown("<br>", unsafe_allow_html=True)

        c1,c2 = st.columns(2)
        with c1:
            # P&L waterfall
            pl_items = [
                ("Revenue",            pl["total_revenue"],   "#1B5E20"),
                ("(-) Cost of Goods",  -pl["cogs"],           "#C62828"),
                ("= Gross Profit",     pl["gross_profit"],    "#2E7D32"),
                ("(-) Salaries",       -pl["salaries_est"],   "#E65100"),
                ("(-) Rent/Admin",     -(pl["rent_est"]+pl["admin_est"]), "#F57F17"),
                ("(-) Travel/Exp",     -pl["travel_expenses"],"#FF9800"),
                ("= EBITDA",           pl["ebitda"],          "#1565C0"),
                ("(-) Tax (25%)",      -pl["tax_est"],        "#AD1457"),
                ("= Net Profit",       pl["net_profit"],      "#1B5E20"),
            ]
            pl_df = pd.DataFrame(pl_items, columns=["Item","Amount","Color"])
            fig = go.Figure(go.Bar(
                x=pl_df["Amount"], y=pl_df["Item"],
                orientation="h",
                marker_color=pl_df["Color"],
                text=[fmt_inr(abs(v)) for v in pl_df["Amount"]],
                textposition="outside",
                textfont=dict(size=10)
            ))
            fig.update_layout(**PL, height=380, title="P&L Waterfall",
                              xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                              yaxis=dict(showgrid=False))
            st.plotly_chart(fig, use_container_width=True)

        with c2:
            # Monthly revenue
            if pl.get("monthly_revenue"):
                month_order = ["April ","May","June","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]
                m_data = [(m.strip(), pl["monthly_revenue"].get(m,0)) for m in month_order if m in pl["monthly_revenue"]]
                if m_data:
                    mdf = pd.DataFrame(m_data, columns=["Month","Revenue"])
                    fig2 = go.Figure(go.Bar(
                        x=mdf["Month"], y=mdf["Revenue"],
                        marker=dict(color=mdf["Revenue"],
                                   colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]]),
                        text=[fmt_inr(v) for v in mdf["Revenue"]],
                        textposition="outside", textfont=dict(size=9)
                    ))
                    fig2.update_layout(**PL, height=380, title="Monthly Revenue",
                                       xaxis=dict(showgrid=False, tickangle=-35),
                                       yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                    st.plotly_chart(fig2, use_container_width=True)

        # Detailed P&L Table
        st.markdown("**📋 Detailed P&L:**")
        pl_table = [
            ("INCOME",                  "",                      ""),
            ("Revenue from Operations", fmt_inr(pl["total_revenue"],exact=True), "100%"),
            ("",                        "",                      ""),
            ("EXPENDITURE",             "",                      ""),
            ("Cost of Goods Sold",      fmt_inr(pl["cogs"],exact=True),          f"{(pl['cogs']/pl['total_revenue']*100) if pl['total_revenue'] else 0:.1f}%"),
            ("GROSS PROFIT",            fmt_inr(pl["gross_profit"],exact=True),  f"{pl['gp_margin']:.1f}%"),
            ("",                        "",                      ""),
            ("Salaries & Wages",        fmt_inr(pl["salaries_est"],exact=True),  f"{(pl['salaries_est']/pl['total_revenue']*100) if pl['total_revenue'] else 0:.1f}%"),
            ("Rent & Utilities",        fmt_inr(pl["rent_est"],exact=True),      ""),
            ("Admin Expenses",          fmt_inr(pl["admin_est"],exact=True),     ""),
            ("Travel & Field Exp",      fmt_inr(pl["travel_expenses"],exact=True),""),
            ("Total Operating Expenses",fmt_inr(pl["total_opex"],exact=True),    f"{(pl['total_opex']/pl['total_revenue']*100) if pl['total_revenue'] else 0:.1f}%"),
            ("EBITDA",                  fmt_inr(pl["ebitda"],exact=True),        f"{pl['ebitda_margin']:.1f}%"),
            ("Tax @ 25%",               fmt_inr(pl["tax_est"],exact=True),       ""),
            ("NET PROFIT",              fmt_inr(pl["net_profit"],exact=True),    f"{pl['np_margin']:.1f}%"),
        ]
        pl_table_df = pd.DataFrame(pl_table, columns=["Item","Amount","% Revenue"])
        st.dataframe(pl_table_df, use_container_width=True, hide_index=True)
        st.caption("* Estimates based on billing data. Actual figures may vary.")

    # ── CASH FLOW TAB ─────────────────────────────────────────
    with tab_cf:
        st.markdown('<div class="section-header">💸 Cash Flow Analysis</div>', unsafe_allow_html=True)

        with st.spinner("Loading cash flow data..."):
            pl      = _acc_pl()
            df_out  = _dedup_df(_acc_outstanding())
            df_bill = _acc_billing()

        total_rev  = pl.get("total_revenue",0)
        total_out  = _dedup_df(df_out)["pending_amount"].sum() if not df_out.empty and "pending_amount" in df_out.columns else 0
        collected  = total_rev - total_out
        coll_pct   = (collected/total_rev*100) if total_rev > 0 else 0

        c1,c2,c3,c4 = st.columns(4)
        c1.metric("💰 Billed",      fmt_inr(total_rev))
        c2.metric("✅ Collected",   fmt_inr(collected))
        c3.metric("⏳ Outstanding", fmt_inr(total_out), delta_color="inverse")
        c4.metric("📊 Collection%", f"{coll_pct:.1f}%",
                  delta="Good" if coll_pct > 80 else "Needs attention",
                  delta_color="normal" if coll_pct > 80 else "inverse")
        st.markdown("<br>", unsafe_allow_html=True)

        c1,c2 = st.columns(2)
        with c1:
            # Cash flow bar
            cf_df = pd.DataFrame([
                ("Billed",       total_rev,  "#1B5E20"),
                ("Collected",    collected,  "#2E7D32"),
                ("Outstanding",  total_out,  "#C62828"),
            ], columns=["Type","Amount","Color"])
            fig = go.Figure(go.Bar(
                x=cf_df["Type"], y=cf_df["Amount"],
                marker_color=cf_df["Color"],
                text=[fmt_inr(v) for v in cf_df["Amount"]],
                textposition="outside", textfont=dict(size=11)
            ))
            fig.update_layout(**PL, height=300, title="Cash Flow Summary",
                              xaxis=dict(showgrid=False),
                              yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
            st.plotly_chart(fig, use_container_width=True)

        with c2:
            # Payment status from billing
            if not df_bill.empty and "payment_status" in df_bill.columns and "amount" in df_bill.columns:
                ps = df_bill.groupby("payment_status")["amount"].sum().reset_index()
                fig2 = go.Figure(go.Pie(
                    labels=ps["payment_status"], values=ps["amount"],
                    hole=0.55,
                    marker=dict(colors=["#1B5E20","#C62828","#F57F17","#2196F3"],
                               line=dict(color="white",width=2)),
                    hovertemplate="<b>%{label}</b><br>Rs %{value:,.0f}<extra></extra>"
                ))
                fig2.update_layout(**PL, height=300, title="Payment Status")
                st.plotly_chart(fig2, use_container_width=True)

        # Monthly collection trend
        if not df_bill.empty and "month" in df_bill.columns and "amount" in df_bill.columns:
            st.markdown("**📅 Monthly Collection:**")
            m_coll = df_bill.groupby("month")["amount"].sum().reset_index()
            fig3 = go.Figure(go.Scatter(
                x=m_coll["month"], y=m_coll["amount"],
                mode="lines+markers", fill="tozeroy",
                fillcolor="rgba(46,125,50,0.1)",
                line=dict(color="#2E7D32",width=2.5),
                marker=dict(size=7, color="#1B5E20", line=dict(color="white",width=1.5)),
                text=[fmt_inr(v) for v in m_coll["amount"]],
                hovertemplate="<b>%{x}</b><br>Rs %{y:,.0f}<extra></extra>"
            ))
            fig3.update_layout(**PL, height=260, title="Monthly Billing Trend",
                               xaxis=dict(showgrid=False, tickangle=-35),
                               yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
            st.plotly_chart(fig3, use_container_width=True)

    # ── GST TAB ───────────────────────────────────────────────
    with tab_gst:
        st.markdown('<div class="section-header">🧾 GST Analysis & Compliance</div>', unsafe_allow_html=True)

        with st.spinner("Loading GST data..."):
            gst = _acc_gst()
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("💰 Total Revenue",  fmt_inr(gst.get("total_revenue",0)))
        c2.metric("🏛️ CGST",           fmt_inr(gst.get("cgst",0),exact=True))
        c3.metric("🏛️ SGST",           fmt_inr(gst.get("sgst",0),exact=True))
        c4.metric("🌐 IGST",           fmt_inr(gst.get("igst",0),exact=True))
        st.markdown("<br>", unsafe_allow_html=True)

        c1,c2 = st.columns(2)
        with c1:
            # State split
            state_df = pd.DataFrame([
                ("Karnataka (CGST+SGST)", gst.get("karnataka_rev",0)),
                ("Other States (IGST)",   gst.get("other_state_rev",0)),
            ], columns=["State","Revenue"])
            fig = go.Figure(go.Pie(
                labels=state_df["State"], values=state_df["Revenue"],
                hole=0.55,
                marker=dict(colors=["#1B5E20","#1565C0"],
                           line=dict(color="white",width=2))
            ))
            fig.update_layout(**PL, height=300, title="Revenue by State (GST Type)")
            st.plotly_chart(fig, use_container_width=True)

        with c2:
            # GST breakdown table
            st.markdown("**GST Calculation:**")
            gst_table = pd.DataFrame([
                ("Karnataka Revenue",   fmt_inr(gst.get("karnataka_rev",0),exact=True)),
                ("CGST @ 9%",           fmt_inr(gst.get("cgst",0),exact=True)),
                ("SGST @ 9%",           fmt_inr(gst.get("sgst",0),exact=True)),
                ("Other State Revenue", fmt_inr(gst.get("other_state_rev",0),exact=True)),
                ("IGST @ 18%",          fmt_inr(gst.get("igst",0),exact=True)),
                ("Total GST Output",    fmt_inr(gst.get("total_gst",0),exact=True)),
            ], columns=["Description","Amount"])
            st.dataframe(gst_table, use_container_width=True, hide_index=True)

            st.markdown(f'<div class="alert-green">Total GST Liability: {fmt_inr(gst.get("total_gst",0),exact=True)}</div>', unsafe_allow_html=True)
            st.caption("Note: Verify with actual Tally data for GST filing.")

    # ── WORKING CAPITAL TAB ───────────────────────────────────
    with tab_wc:
        st.markdown('<div class="section-header">⚙️ Working Capital Management</div>', unsafe_allow_html=True)

        with st.spinner("Loading working capital data..."):
            wc = _acc_wc()
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("📦 Stock",        fmt_inr(wc.get("stock_value",0)))
        c2.metric("💳 Receivables",  fmt_inr(wc.get("receivables",0)))
        c3.metric("🔄 Net WC",       fmt_inr(wc.get("net_working_capital",0)))
        c4.metric("📊 Inv Turnover", f"{wc.get('inventory_turnover',0):.1f}x")
        st.markdown("<br>", unsafe_allow_html=True)

        c1,c2 = st.columns(2)
        with c1:
            wc_data = pd.DataFrame([
                ("Stock/Inventory",  wc.get("stock_value",0)),
                ("Receivables",      wc.get("receivables",0)),
                ("Payables (est)",  -wc.get("payables_est",0)),
                ("Net WC",           wc.get("net_working_capital",0)),
            ], columns=["Component","Value"])
            fig = go.Figure(go.Bar(
                x=wc_data["Component"], y=wc_data["Value"],
                marker_color=["#1B5E20","#2196F3","#C62828","#7B1FA2"],
                text=[fmt_inr(abs(v)) for v in wc_data["Value"]],
                textposition="outside", textfont=dict(size=10)
            ))
            fig.update_layout(**PL, height=300, title="Working Capital Components",
                              xaxis=dict(showgrid=False),
                              yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
            st.plotly_chart(fig, use_container_width=True)

        with c2:
            ccc = wc.get("cash_conversion_cycle",0)
            ccc_color = "alert-green" if ccc < 60 else "alert-amber" if ccc < 90 else "alert-red"
            st.markdown(f"""
            <div style="background:#F1F8E9;border-radius:12px;padding:1rem;margin-bottom:1rem;">
            <table width="100%">
            <tr><td>Days Inventory Outstanding</td><td align="right"><b>{wc.get("days_inventory",0):.0f} days</b></td></tr>
            <tr><td>+ Days Sales Outstanding</td><td align="right"><b>{wc.get("dso_days",0):.0f} days</b></td></tr>
            <tr><td>- Days Payable Outstanding</td><td align="right"><b>(45 days)</b></td></tr>
            <tr style="border-top:2px solid #A5D6A7;"><td><b>Cash Conversion Cycle</b></td><td align="right"><b>{ccc:.0f} days</b></td></tr>
            </table></div>
            <div class="{ccc_color}">
            💱 Import Capital Blocked: {fmt_inr(wc.get("import_capital_inr",0))}<br>
            USD: ${wc.get("import_capital_usd",0):,.0f} @ Rs {wc.get("usd_rate",96.13):.2f}
            </div>""", unsafe_allow_html=True)

    # ── SALARY TAB ────────────────────────────────────────────
    with tab_sal:
        st.markdown('<div class="section-header">👥 Salary & HR Analysis</div>', unsafe_allow_html=True)

        with st.spinner("Loading salary data..."):
            sal = _acc_sal()
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("👥 Employees",    f"~{sal.get('emp_count',0)}")
        c2.metric("💰 Monthly CTC",  fmt_inr(sal.get("monthly_salary",0)))
        c3.metric("📅 Annual CTC",   fmt_inr(sal.get("total_annual_ctc",0)))
        c4.metric("📊 % Revenue",    f"{sal.get('salary_pct_revenue',0):.1f}%")
        st.markdown("<br>", unsafe_allow_html=True)

        c1,c2 = st.columns(2)
        with c1:
            # Salary by department
            sal_struct = sal.get("salary_structure",{})
            sal_df = pd.DataFrame([
                (dept, v["count"], v["avg_salary"], v["count"]*v["avg_salary"])
                for dept,v in sal_struct.items()
            ], columns=["Department","Count","Avg Salary","Total Monthly"])

            fig = go.Figure(go.Bar(
                x=sal_df["Total Monthly"], y=sal_df["Department"],
                orientation="h",
                marker=dict(color=sal_df["Total Monthly"],
                           colorscale=[[0,"#A5D6A7"],[1,"#1B5E20"]]),
                text=[fmt_inr(v) for v in sal_df["Total Monthly"]],
                textposition="outside", textfont=dict(size=10)
            ))
            fig.update_layout(**PL, height=300, title="Monthly Salary by Department",
                              xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                              yaxis=dict(showgrid=False))
            st.plotly_chart(fig, use_container_width=True)

        with c2:
            st.markdown("**📋 Salary Structure:**")
            st.dataframe(sal_df, use_container_width=True, hide_index=True)
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown(f"""
            <div class="alert-green">
            PF (Employer 12%): {fmt_inr(sal.get("monthly_pf",0),exact=True)}/month<br>
            ESI (3.25%): {fmt_inr(sal.get("monthly_esi",0),exact=True)}/month<br>
            Total Annual CTC: {fmt_inr(sal.get("total_annual_ctc",0),exact=True)}
            </div>""", unsafe_allow_html=True)
            st.caption("Note: Estimates based on billing data employees. Verify with HR records.")

        # Employees identified from billing
        emps = sal.get("employees_identified",[])
        if emps:
            st.markdown("**👤 Field Staff (from billing data):**")
            emp_cols = st.columns(4)
            for i,e in enumerate(emps[:12]):
                emp_cols[i%4].markdown(f"• {e}")

    # ── OUTSTANDING TAB ───────────────────────────────────────
    with tab_out:
        st.markdown('<div class="section-header">📋 Outstanding Bills & OD Tracker</div>', unsafe_allow_html=True)

        with st.spinner("Loading outstanding data..."):
            df_out = _dedup_df(_acc_outstanding())

        # ── Auto-link Sales Invoices as Outstanding ────────────
        _INV_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\sales_invoices.json"
        _inv_out_rows = []
        try:
            import json as _j
            if os.path.exists(_INV_FILE):
                with open(_INV_FILE, encoding='utf-8') as _f:
                    _inv_list = _j.load(_f)
                for _inv in _inv_list:
                    _inv_date = pd.to_datetime(_inv.get("invoice_date",""), errors="coerce")
                    _due      = (_inv_date + pd.Timedelta(days=30)).strftime("%Y-%m-%d") if not pd.isna(_inv_date) else ""
                    _inv_out_rows.append({
                        "bill_date":       str(_inv.get("invoice_date","")),
                        "ref_no":          str(_inv.get("invoice_no","")),
                        "category":        "Sales Invoice",
                        "client_name":     str(_inv.get("client_name","")),
                        "po_no":           str(_inv.get("po_no","")),
                        "pending_amount":  float(_inv.get("grand_total", 0) or 0),
                        "due_date":        _due,
                        "overdue_days":    max((pd.Timestamp.now() - _inv_date).days - 30, 0) if not pd.isna(_inv_date) else 0,
                        "source":          _inv.get("source","desk1"),
                        "payment_status":  "Pending",
                    })
        except Exception as _e:
            pass

        if _inv_out_rows:
            _inv_out_df = pd.DataFrame(_inv_out_rows)
            # Merge — avoid double-counting entries already in df_out by ref_no
            existing_refs = set(df_out["ref_no"].astype(str).tolist()) if "ref_no" in df_out.columns else set()
            _new_rows = _inv_out_df[~_inv_out_df["ref_no"].isin(existing_refs)]
            if not _new_rows.empty:
                df_out = pd.concat([df_out, _new_rows], ignore_index=True)
            _inv_count = len(_new_rows)
            if _inv_count > 0:
                st.markdown(f'<div class="alert-amber">📌 {_inv_count} auto-linked invoice(s) from Sales/Tender teams added</div>', unsafe_allow_html=True)
        # OD Settings
        import json
        OD_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\od_settings.json"
        od_settings = {"od_limit":2500000,"bank":"SBI","rate":12.5}
        try:
            if os.path.exists(OD_FILE):
                with open(OD_FILE, encoding='utf-8') as f: od_settings = json.load(f)
        except: pass

        od_limit = od_settings.get("od_limit",2500000)
        total_out = _dedup_df(df_out)["pending_amount"].sum() if not df_out.empty and "pending_amount" in df_out.columns else 0
        od_pct = min(total_out/od_limit*100,100) if od_limit > 0 else 0
        od_free = max(od_limit - total_out, 0)
        bar_color = "#2E7D32" if od_pct < 50 else "#F57F17" if od_pct < 80 else "#C62828"

        c1,c2,c3,c4 = st.columns(4)
        c1.metric("🏦 OD Limit",     fmt_inr(od_limit,exact=True))
        c2.metric("💳 Outstanding",  fmt_inr(total_out,exact=True), delta_color="inverse")
        c3.metric("✅ OD Free",      fmt_inr(od_free,exact=True))
        c4.metric("📊 OD Used",      f"{od_pct:.1f}%", delta_color="inverse")

        st.markdown(f"""
        <div style="margin:1rem 0;">
        <div style="display:flex;justify-content:space-between;margin-bottom:5px;">
        <span><b>OD Utilization</b></span><span style="color:{bar_color};font-weight:700;">{od_pct:.1f}%</span></div>
        <div style="background:#e5e7eb;border-radius:10px;height:14px;">
        <div style="background:{bar_color};width:{od_pct}%;height:14px;border-radius:10px;"></div></div>
        <div style="display:flex;justify-content:space-between;margin-top:4px;font-size:0.75rem;color:#6b7280;">
        <span>Used: {fmt_inr(total_out)}</span><span>Free: {fmt_inr(od_free)}</span><span>Limit: {fmt_inr(od_limit)}</span>
        </div></div>""", unsafe_allow_html=True)

        if od_pct >= 80: st.markdown(f'<div class="alert-red">🚨 CRITICAL: OD {od_pct:.1f}% — Collect payments immediately!</div>', unsafe_allow_html=True)
        elif od_pct >= 50: st.markdown(f'<div class="alert-amber">⚠️ WARNING: OD {od_pct:.1f}% — Monitor closely</div>', unsafe_allow_html=True)
        else: st.markdown(f'<div class="alert-green">✅ OD Healthy — {od_pct:.1f}% used</div>', unsafe_allow_html=True)

        # OD Settings update
        with st.expander("⚙️ Update OD Settings"):
            c1,c2,c3 = st.columns(3)
            new_lim  = c1.number_input("OD Limit:", value=int(od_limit), step=100000)
            new_bank = c2.text_input("Bank:", value=od_settings.get("bank","SBI"))
            new_rate = c3.number_input("Rate %:", value=float(od_settings.get("rate",12.5)), step=0.25)
            if st.button("💾 Save", key="save_od"):
                with open(OD_FILE,"w", encoding='utf-8') as f: json.dump({"od_limit":new_lim,"bank":new_bank,"rate":new_rate},f)
                st.success("Saved!"); st.rerun()

        if not df_out.empty:
            st.markdown("<br>", unsafe_allow_html=True)
            c1,c2 = st.columns(2)
            with c1:
                # Aging buckets
                aging_cols = [c for c in ["days_0_30","days_30_60","days_60_90","days_90_180","days_180_360","days_360_plus"] if c in df_out.columns]
                if aging_cols:
                    aging_data = pd.DataFrame([
                        ("0-30 days",    df_out["days_0_30"].sum()    if "days_0_30"    in df_out.columns else 0),
                        ("30-60 days",   df_out["days_30_60"].sum()   if "days_30_60"   in df_out.columns else 0),
                        ("60-90 days",   df_out["days_60_90"].sum()   if "days_60_90"   in df_out.columns else 0),
                        ("90-180 days",  df_out["days_90_180"].sum()  if "days_90_180"  in df_out.columns else 0),
                        ("180-360 days", df_out["days_180_360"].sum() if "days_180_360" in df_out.columns else 0),
                        (">360 days",    df_out["days_360_plus"].sum() if "days_360_plus" in df_out.columns else 0),
                    ], columns=["Bucket","Amount"])
                    aging_data = aging_data[aging_data["Amount"] > 0]
                    fig = go.Figure(go.Bar(
                        x=aging_data["Bucket"], y=aging_data["Amount"],
                        marker_color=["#2E7D32","#F9A825","#EF6C00","#C62828","#B71C1C","#880E4F"],
                        text=[fmt_inr(v) for v in aging_data["Amount"]],
                        textposition="outside", textfont=dict(size=10)
                    ))
                    fig.update_layout(**PL, height=280, title="Outstanding Aging",
                                      xaxis=dict(showgrid=False),
                                      yaxis=dict(showgrid=True, gridcolor="#E8F5E9"))
                    st.plotly_chart(fig, use_container_width=True)

            with c2:
                # Top outstanding
                if "client_name" in df_out.columns and "pending_amount" in df_out.columns:
                    df_out = df_out.loc[:, ~df_out.columns.duplicated()]
                    top_out = df_out.loc[:, ~df_out.columns.duplicated()].reset_index(drop=True).groupby("client_name")["pending_amount"].sum().nlargest(8).reset_index()
                    fig2 = go.Figure(go.Bar(
                        x=top_out["pending_amount"], y=top_out["client_name"],
                        orientation="h",
                        marker=dict(color=top_out["pending_amount"],
                                   colorscale=[[0,"#FFF9C4"],[1,"#C62828"]]),
                        text=[fmt_inr(v) for v in top_out["pending_amount"]],
                        textposition="outside", textfont=dict(size=9)
                    ))
                    fig2.update_layout(**PL, height=280, title="Top Outstanding Clients",
                                       xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                                       yaxis=dict(showgrid=False))
                    st.plotly_chart(fig2, use_container_width=True)

            # Full table
            show_cols = [c for c in ["bill_date","ref_no","category","client_name","po_no","pending_amount","due_date","overdue_days"] if c in df_out.columns]
            st.dataframe(df_out[show_cols].sort_values("pending_amount",ascending=False) if "pending_amount" in df_out.columns else df_out,
                         use_container_width=True, hide_index=True)
            csv = df_out.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Outstanding", data=csv, file_name="outstanding.csv", mime="text/csv", key="dl_out")

    # ── BILLING TAB ───────────────────────────────────────────
    with tab_bill:
        st.markdown('<div class="section-header">📑 Billing — Auto-loaded from Sales & Accounts</div>', unsafe_allow_html=True)

        _BILLING_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"
        _SALES_INV_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\sales_invoices.json"

        c_refresh, _ = st.columns([1, 5])
        if c_refresh.button("🔄 Refresh Billing", key="acc_bill_refresh"):
            _acc_billing.clear()
            st.rerun()

        # ── Section 1: billing_data.xlsx ──────────────────────
        st.markdown("**📊 Accounts Billing (from billing_data.xlsx):**")
        with st.spinner("Loading billing data..."):
            try:
                _bill_df = pd.DataFrame()
                if os.path.exists(_BILLING_FILE):
                    _xl = pd.ExcelFile(_BILLING_FILE)
                    _sheets = _xl.sheet_names
                    _frames = []
                    for _sh in _sheets:
                        try:
                            _fr = _xl.parse(_sh)
                            if not _fr.empty:
                                _fr["sheet"] = _sh
                                _frames.append(_fr)
                        except: pass
                    if _frames:
                        _bill_df = pd.concat(_frames, ignore_index=True)
                        # Normalize column names
                        _bill_df.columns = [c.strip().lower().replace(" ","_") for c in _bill_df.columns]
                if not _bill_df.empty:
                    _bill_show_cols = [c for c in ["client_name","invoice_no","invoice_date","amount",
                                                    "outstanding_amount","payment_status","service_type",
                                                    "month","sheet"] if c in _bill_df.columns]
                    if not _bill_show_cols:
                        _bill_show_cols = list(_bill_df.columns)
                    c1,c2,c3 = st.columns(3)
                    if "amount" in _bill_df.columns:
                        _bill_df["amount"] = pd.to_numeric(_bill_df["amount"], errors="coerce").fillna(0)
                        c1.metric("Total Billed",   fmt_inr(_bill_df["amount"].sum()))
                    if "outstanding_amount" in _bill_df.columns:
                        _bill_df["outstanding_amount"] = pd.to_numeric(_bill_df["outstanding_amount"], errors="coerce").fillna(0)
                        c2.metric("Outstanding",    fmt_inr(_bill_df["outstanding_amount"].sum()))
                    if "payment_status" in _bill_df.columns:
                        c3.metric("Pending Entries", len(_bill_df[_bill_df["payment_status"].astype(str).str.lower()=="pending"]))
                    st.markdown("<br>", unsafe_allow_html=True)
                    st.dataframe(_bill_df[_bill_show_cols], use_container_width=True, hide_index=True)
                    st.caption(f"Source: billing_data.xlsx — {len(_bill_df)} entries")
                    _csv = _bill_df.to_csv(index=False).encode("utf-8")
                    st.download_button("⬇️ Download Billing CSV", data=_csv,
                                       file_name="billing_export.csv", mime="text/csv", key="dl_bill_acc")
                else:
                    st.info("No billing data found in billing_data.xlsx")
            except Exception as _be:
                st.warning(f"Billing file error: {_be}")

        st.markdown("---")

        # ── Section 2: Sales Invoices auto-loaded ─────────────
        st.markdown("**🧾 Sales Invoices (from Desk 1 & Desk 2):**")
        try:
            import json as _j2
            _sinv_rows = []
            if os.path.exists(_SALES_INV_FILE):
                with open(_SALES_INV_FILE, encoding='utf-8') as _f2:
                    _sinv_list = _j2.load(_f2)
                for _s in _sinv_list:
                    _sinv_rows.append({
                        "Invoice No":      _s.get("invoice_no",""),
                        "Date":            _s.get("invoice_date",""),
                        "Client Name":     _s.get("client_name",""),
                        "PO No":           _s.get("po_no",""),
                        "State":           _s.get("state",""),
                        "Service Type":    _s.get("service_type",""),
                        "Grand Total":     float(_s.get("grand_total",0) or 0),
                        "GST Type":        _s.get("gst_type",""),
                        "GST Amount":      float(_s.get("gst_amount",0) or 0),
                        "Source":          _s.get("source","desk1"),
                        "Status":          "Pending",
                        "Created":         _s.get("created_at",""),
                    })
            if _sinv_rows:
                _sinv_df = pd.DataFrame(_sinv_rows)
                c1,c2,c3 = st.columns(3)
                c1.metric("Total Invoices", len(_sinv_df))
                c2.metric("Total Billed",   fmt_inr(_sinv_df["Grand Total"].sum()))
                c3.metric("Total GST",      fmt_inr(_sinv_df["GST Amount"].sum()))
                st.dataframe(_sinv_df, use_container_width=True, hide_index=True)
            else:
                st.info("No sales invoices saved yet.")
        except Exception as _sie:
            st.warning(f"Invoice load error: {_sie}")

    # ── CA AGENT TAB ──────────────────────────────────────────
    with tab_ca:
        st.markdown('<div class="section-header">🤖 CA Agent — Your AI Chartered Accountant</div>', unsafe_allow_html=True)

        quick_q = [
            "What is our financial health?",
            "How to improve profitability?",
            "GST compliance status?",
            "Reduce outstanding dues strategy?",
            "Working capital optimization?",
            "Salary structure review?",
            "Tax saving opportunities?",
            "Cash flow forecast?",
        ]
        st.markdown("**⚡ Quick Questions:**")
        qcols = st.columns(4)
        for i,q in enumerate(quick_q):
            if qcols[i%4].button(q, key=f"ca_q_{i}", use_container_width=True):
                st.session_state["ca_input"] = q; st.rerun()

        if "ca_history" not in st.session_state:
            st.session_state["ca_history"] = []

        for msg in st.session_state["ca_history"]:
            bg = "rgba(46,125,50,0.1)" if msg["role"]=="user" else "rgba(33,150,243,0.05)"
            border = "#2E7D32" if msg["role"]=="user" else "#1565C0"
            icon = "👤" if msg["role"]=="user" else "🤖 CA"
            st.markdown(f'<div style="background:{bg};border-left:3px solid {border};padding:0.8rem;border-radius:8px;margin:0.3rem 0;line-height:1.7;">{icon}: {msg["content"].replace(chr(10),"<br>")}</div>', unsafe_allow_html=True)

        c1,c2,c3 = st.columns([5,1,1])
        user_q = c1.text_input("Ask CA:", value=st.session_state.get("ca_input",""),
                                placeholder="e.g. How to reduce tax liability?",
                                key="ca_box", label_visibility="collapsed")
        send  = c2.button("🚀 Ask", type="primary", use_container_width=True, key="ca_send")
        clear = c3.button("🗑️", use_container_width=True, key="ca_clear")

        if clear:
            st.session_state["ca_history"] = []; st.rerun()

        query = st.session_state.get("ca_input","") or user_q
        if (send or st.session_state.get("ca_input","")) and query and smart_ok:
            st.session_state["ca_input"] = ""
            with st.spinner("🤖 CA Agent analyzing..."):
                try:
                    ans = ask_ca_agent(query, st.session_state["ca_history"])
                    st.session_state["ca_history"].append({"role":"user","content":query})
                    st.session_state["ca_history"].append({"role":"assistant","content":ans})
                    st.rerun()
                except Exception as e:
                    st.error(f"Error: {e}")


def show_finance_update(df3):
    ph("💰 Finance Update","OD limit update, outstanding summary")
    t1,t2=st.tabs(["🏦 OD Limit Update","📊 Outstanding Summary"])
    with t1:
        od_used=df3["od_used"].sum() if not df3.empty and "od_used" in df3.columns else 0
        od_limit=df3["od_limit"].sum() if not df3.empty and "od_limit" in df3.columns else 0
        od_pct=od_used/od_limit*100 if od_limit>0 else 0
        c1,c2,c3=st.columns(3)
        c1.metric("Current OD Limit",fmt_inr(od_limit, exact=True))
        c2.metric("OD Used",fmt_inr(od_used, exact=True))
        c3.metric("OD %",f"{od_pct:.1f}%",delta_color="inverse")
        with st.form("od_form",clear_on_submit=True):
            c1,c2=st.columns(2)
            with c1: new_od_limit=st.number_input("New OD Limit (Rs)",min_value=0,value=int(od_limit),step=100000)
            with c2: new_od_used=st.number_input("Current OD Used (Rs)",min_value=0,value=int(od_used),step=10000)
            st.text_input("Reason",placeholder="Reason for update")
            if st.form_submit_button("✅ Update OD",use_container_width=True,type="primary"):
                try:
                    import sqlite3
                    conn=sqlite3.connect("C:/Users/rajpu/Desktop/permaweld_ai/permaweld.db")
                    n=len(df3) or 1
                    conn.execute("UPDATE accounts SET od_limit=?,od_used=?",(new_od_limit/n,new_od_used/n))
                    conn.commit(); conn.close()
                    st.success(f"✅ OD Updated!"); st.cache_data.clear(); st.rerun()
                except Exception as e: st.error(f"Error: {e}")
    with t2:
        df_billing=load_billing()
        if not df_billing.empty:
            total_out=df_billing["outstanding_amount"].sum() if "outstanding_amount" in df_billing.columns else 0
            pending_df=df_billing[df_billing["payment_status"]=="pending"] if "payment_status" in df_billing.columns else pd.DataFrame()
            c1,c2=st.columns(2)
            c1.metric("Total Outstanding",fmt_inr(total_out, exact=True))
            c2.metric("Pending Invoices",len(pending_df),delta_color="inverse")

TENDER_SUBMISSION_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_submissions.xlsx"

# ════════════════════════════════════════════════════════════
# ALERTS — Real Data from Excel
# ════════════════════════════════════════════════════════════
def show_alerts(df1=None,df2=None,df3=None):
    ph("🔔 Alerts & Notifications","Real-time — Outstanding, Stock, Tender, Billing")

    # ── Cross-Desk Notifications ──────────────────────────────
    _role_now = st.session_state.get("role","")
    _unread   = get_unread_notifs(_role_now)
    _all_cdn  = [n for n in _cdn_load() if _role_now in n.get("to_desks",[])]

    st.markdown('<div class="section-header">🔗 Cross-Desk Notifications</div>', unsafe_allow_html=True)

    _DESK_LABELS = {"desk1":"📦 Desk 1 Sales","desk2":"📝 Desk 2 Tender",
                    "desk3":"💳 Desk 3 Accounts","desk4":"🏭 Desk 4 Stock","md":"👑 MD"}
    _TYPE_COLORS = {
        "tender_won":          "alert-green",
        "tender_lost":         "alert-red",
        "tender_won_accounts": "alert-green",
        "sale_dispatch":       "alert-amber",
        "outstanding_followup":"alert-red",
        "low_stock":           "alert-amber",
    }

    if not _all_cdn:
        st.info("No cross-desk notifications yet.")
    else:
        _tab_unread, _tab_all = st.tabs([f"🔴 Unread ({len(_unread)})", f"📋 All ({len(_all_cdn)})"])

        def _render_notifs(notif_list):
            for n in reversed(notif_list):
                _is_unread = _role_now not in n.get("read_by",[])
                _clr = _TYPE_COLORS.get(n.get("type",""), "alert-amber")
                _from_lbl = _DESK_LABELS.get(n.get("from_desk",""), n.get("from_desk",""))
                _badge = "🆕 " if _is_unread else ""
                with st.expander(f"{_badge}{n.get('title','')} — {n.get('created_at','')}", expanded=_is_unread):
                    st.markdown(f'<div class="{_clr}">{n.get("message","")}</div>', unsafe_allow_html=True)
                    st.caption(f"From: {_from_lbl} | {n.get('created_at','')}")
                    if _is_unread:
                        if st.button("✅ Mark as Read", key=f"cdn_read_{n['id']}"):
                            mark_notif_read(n["id"], _role_now)
                            st.rerun()

        with _tab_unread:
            if not _unread:
                st.success("✅ All notifications have been read!")
            else:
                _render_notifs(_unread)

        with _tab_all:
            _render_notifs(_all_cdn)

    st.markdown("---")

    # ── Load real data ────────────────────────────────────────
    with st.spinner("Loading alert data..."):
        billing  = load_billing()
        sales_reg= _load_register(sheet_name=_get_available_years()[-1])

        stock_summ = {}
        try:
            from utils.stock_loader import get_stock_summary
            stock_summ = get_stock_summary()
        except: pass

        tender_df = pd.DataFrame()
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            if frames: tender_df = pd.concat(frames, ignore_index=True)
        except: pass

        out_df = pd.DataFrame()
        try:
            from smart_accounts import load_outstanding as _lo
            out_df = _dedup_df(_lo())
        except:
            try:
                from utils.outstanding_loader import load_outstanding
                out_data = load_outstanding()
                out_df = _dedup_df(out_data.get("sheet1", pd.DataFrame()))
            except: pass

    # ── Calculate alerts ──────────────────────────────────────
    # Billing pending
    pending_inv = 0
    pending_amt = 0
    if not billing.empty and "payment_status" in billing.columns:
        pend_df = billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]
        pending_inv = len(pend_df)
        if "outstanding_amount" in pend_df.columns:
            pending_amt = pd.to_numeric(pend_df["outstanding_amount"], errors="coerce").sum()

    # Outstanding critical
    critical_clients = []
    high_clients     = []
    if not out_df.empty and "aging_category" in out_df.columns:
        critical_clients = out_df[out_df["aging_category"].str.contains("Critical", na=False)]["client_name"].tolist() if "client_name" in out_df.columns else []
        high_clients     = out_df[out_df["aging_category"].str.contains("High",     na=False)]["client_name"].tolist() if "client_name" in out_df.columns else []

    # Stock
    oos_items = stock_summ.get("out_of_stock", [])
    low_items = stock_summ.get("low_stock",    [])

    # Tender pending PO
    pending_tenders = []
    if not tender_df.empty and "po_status" in tender_df.columns and "client_name" in tender_df.columns:
        mask = ~tender_df["po_status"].astype(str).str.lower().str.contains("order received|received|po received", na=False)
        pt = tender_df[mask][["client_name","po_status"]].dropna(subset=["client_name"])
        pending_tenders = pt.head(10).to_dict("records")

    # Safe len for int or list
    def _safe_len(x):
        if isinstance(x, int): return x
        try: return len(x)
        except: return 0
    total_alerts = _safe_len(critical_clients) + _safe_len(oos_items) + pending_inv + _safe_len(pending_tenders)

    # ── KPI Row ───────────────────────────────────────────────
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("🚨 Total Alerts",       total_alerts,        delta_color="inverse" if total_alerts>0 else "normal")
    c2.metric("💸 Pending Invoices",   pending_inv,         delta_color="inverse" if pending_inv>0  else "normal")
    c3.metric("❌ Out of Stock",        _safe_len(oos_items),      delta_color="inverse" if oos_items      else "normal")
    c4.metric("📝 Tender PO Pending",  _safe_len(pending_tenders),delta_color="inverse" if pending_tenders else "normal")
    st.markdown("<br>", unsafe_allow_html=True)

    # ── SECTION 1: Outstanding Critical ──────────────────────
    st.markdown('<div class="section-header">🚨 Outstanding — Critical (360+ Days)</div>', unsafe_allow_html=True)
    if not critical_clients:
        st.markdown('<div class="alert-green">✅ No critical outstanding!</div>', unsafe_allow_html=True)
    else:
        for client in critical_clients:
            row = out_df[out_df["client_name"]==client].iloc[0] if not out_df.empty else {}
            amt = row.get("total_outstanding", 0) if hasattr(row, "get") else 0
            over= row.get("days_360_plus",     0) if hasattr(row, "get") else 0
            st.markdown(f'<div class="alert-red">🚨 <b>{client}</b> — Rs {float(amt):,.0f} total | Rs {float(over):,.0f} overdue 360+ days</div>', unsafe_allow_html=True)

    if high_clients:
        st.markdown('<div class="section-header">⚠️ Outstanding — High Risk (180-360 Days)</div>', unsafe_allow_html=True)
        for client in high_clients:
            row = out_df[out_df["client_name"]==client].iloc[0] if not out_df.empty else {}
            amt = row.get("total_outstanding", 0) if hasattr(row, "get") else 0
            st.markdown(f'<div class="alert-amber">⚠️ <b>{client}</b> — Rs {float(amt):,.0f} outstanding</div>', unsafe_allow_html=True)

    # ── SECTION 2: Billing Pending ────────────────────────────
    st.markdown('<div class="section-header">💳 Billing — Pending Payments</div>', unsafe_allow_html=True)
    if pending_inv == 0:
        st.markdown('<div class="alert-green">✅ No pending invoices!</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="alert-amber">⚠️ {pending_inv} invoice(s) pending — Rs {pending_amt/100000:.1f}L total</div>', unsafe_allow_html=True)
        if not billing.empty and "client_name" in billing.columns:
            pend_df = billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]
            if "outstanding_amount" in pend_df.columns:
                top_pend = pend_df.groupby("client_name")["outstanding_amount"].sum().nlargest(8)
                for client, amt in top_pend.items():
                    st.markdown(f'<div class="alert-red">🚨 <b>{client}</b> — Rs {float(amt):,.0f} pending</div>', unsafe_allow_html=True)

    # ── SECTION 3: Stock Alerts — Detailed ───────────────────
    st.markdown('<div class="section-header">📦 Stock Alerts — Detailed</div>', unsafe_allow_html=True)

    # Load stock data directly for detailed cards (use the same loader as Stock tab)
    import json as _jalrt
    _STXN_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"
    _sdf = pd.DataFrame()
    try:
        from utils.stock_loader import load_stock_data as _lsd
        _sdf = _lsd()
    except: pass

    # Load transactions
    _atxns = []
    try:
        if os.path.exists(_STXN_FILE):
            with open(_STXN_FILE, encoding='utf-8') as _f: _atxns = _jalrt.load(_f)
    except: pass
    _atdf = pd.DataFrame(_atxns) if _atxns else pd.DataFrame()
    _ain_tot  = {}
    _aout_tot = {}
    _alast_dp = {}
    if not _atdf.empty and "product_name" in _atdf.columns:
        _atdf["quantity"] = pd.to_numeric(_atdf.get("quantity",0), errors="coerce").fillna(0)
        if "type" not in _atdf.columns: _atdf["type"] = "IN"
        _atin  = _atdf[_atdf["type"]=="IN"]
        _atout = _atdf[_atdf["type"]=="OUT"]
        _ain_tot  = _atin.groupby("product_name")["quantity"].sum().to_dict()
        _aout_tot = _atout.groupby("product_name")["quantity"].sum().to_dict()
        if not _atout.empty and "date" in _atout.columns:
            _atout2 = _atout.copy()
            _atout2["date"] = pd.to_datetime(_atout2["date"], errors="coerce")
            for _pn, _grp in _atout2.groupby("product_name"):
                _lr = _grp.sort_values("date", ascending=False).iloc[0]
                _alast_dp[_pn] = {
                    "date": str(_lr.get("date",""))[:10],
                    "qty":  float(_lr.get("quantity",0)),
                    "client": str(_lr.get("client","")),
                    "invoice_no": str(_lr.get("invoice_no","")),
                }

    def _alert_card_page(row, level="red"):
        name    = row.get("product_name", "Unknown")
        cat     = row.get("category","")
        pack    = row.get("pack", row.get("pack_size",""))
        grade   = row.get("grade","")
        cur_stk = float(row.get("current_stock",0) or 0)
        min_stk = float(row.get("min_stock",0) or 0)
        val     = float(row.get("stock_value",0) or 0)
        unit    = row.get("unit","")
        txn_in  = _ain_tot.get(name, 0)
        txn_out = _aout_tot.get(name, 0)
        bal     = cur_stk + txn_in - txn_out
        ld      = _alast_dp.get(name, {})
        bg     = "#FEF2F2" if level=="red" else "#FFFBEB"
        border = "#EF4444" if level=="red" else "#F59E0B"
        icon   = "❌" if level=="red" else "⚠️"
        status = "OUT OF STOCK" if level=="red" else f"LOW — {cur_stk:,.1f} {unit} (Min: {min_stk:,.0f})"
        dp_html = ""
        if ld:
            dp_html = (f"<br/><span style='color:#6b7280;font-size:11px;'>"
                       f"Last dispatch: <b>{ld['date']}</b> — "
                       f"<b>{ld['qty']:,.0f} {unit}</b> to {ld['client'] or '—'} "
                       f"(Inv: {ld['invoice_no'] or '—'})</span>")
        st.markdown(f"""
        <div style="background:{bg};border-left:4px solid {border};border-radius:8px;
                    padding:10px 14px;margin:5px 0;line-height:1.7;">
          <div style="font-size:13px;font-weight:700;color:#111;">{icon} {name}</div>
          <div style="font-size:11px;color:#374151;">
            <b>Category:</b> {cat or '—'} &nbsp;|&nbsp;
            <b>Pack:</b> {pack or '—'} &nbsp;|&nbsp;
            <b>Grade:</b> {grade or '—'}
          </div>
          <div style="font-size:11px;color:#374151;margin-top:2px;">
            <b>Status:</b> {status} &nbsp;|&nbsp;
            <b>Stock Value:</b> Rs {val:,.0f}
          </div>
          <div style="font-size:11px;color:#374151;margin-top:2px;">
            <b>Opening:</b> {cur_stk:,.1f} &nbsp;|&nbsp;
            <b>Total IN:</b> {txn_in:,.0f} &nbsp;|&nbsp;
            <b>Total OUT:</b> {txn_out:,.0f} &nbsp;|&nbsp;
            <b>Balance:</b> <b style="color:{border};">{bal:,.1f} {unit}</b>
          </div>
          {dp_html}
        </div>""", unsafe_allow_html=True)

    if _sdf.empty:
        oos_count_alert = oos_items if isinstance(oos_items, int) else len(oos_items)
        if oos_count_alert:
            st.markdown(f'<div class="alert-red">❌ {oos_count_alert} products OUT OF STOCK — load stock_data.xlsx for details</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-green">✅ All products in stock!</div>', unsafe_allow_html=True)
    elif "current_stock" not in _sdf.columns:
        st.info("Add a 'current_stock' column to stock_data.xlsx to see stock alerts.")
    else:
        _cs_num = pd.to_numeric(_sdf["current_stock"], errors="coerce").fillna(0)
        _oos_df = _sdf[_cs_num <= 0]
        st.markdown(f"**❌ Out of Stock — {len(_oos_df)} product(s):**")
        if _oos_df.empty:
            st.markdown('<div class="alert-green">✅ No products out of stock!</div>', unsafe_allow_html=True)
        else:
            for _, _r in _oos_df.iterrows():
                _alert_card_page(_r.to_dict(), level="red")

        st.markdown("<br>", unsafe_allow_html=True)

        if "min_stock" in _sdf.columns:
            _ms_num = pd.to_numeric(_sdf["min_stock"], errors="coerce").fillna(0)
            _low_df = _sdf[(_cs_num > 0) & (_cs_num <= _ms_num)]
            st.markdown(f"**⚠️ Low Stock — {len(_low_df)} product(s):**")
            if _low_df.empty:
                st.markdown('<div class="alert-green">✅ All products above minimum!</div>', unsafe_allow_html=True)
            else:
                for _, _r in _low_df.iterrows():
                    _alert_card_page(_r.to_dict(), level="amber")
        else:
            st.caption("ℹ️ Add a 'min_stock' column to stock_data.xlsx to see Low Stock alerts.")

    # Stock mismatch alert
    try:
        from intelligent_stock import get_mismatches
        mm = get_mismatches()
        if not mm.empty:
            st.markdown(f'<div class="alert-red">🚨 {len(mm)} stock mismatch(es) found — Go to Stock → Smart Tracking</div>', unsafe_allow_html=True)
    except: pass

    # Quarterly due alert
    try:
        from intelligent_stock import get_quarterly_status
        qs = get_quarterly_status()
        if qs["is_due"]:
            st.markdown(f'<div class="alert-red">🚨 Quarterly verification OVERDUE! Last done: {qs["last_verification"]}</div>', unsafe_allow_html=True)
        elif qs["due_soon"]:
            st.markdown(f'<div class="alert-amber">⚠️ Quarterly verification due in {qs["days_left"]} days!</div>', unsafe_allow_html=True)
    except: pass

    # ── SECTION 4: Tender PO Pending ─────────────────────────
    st.markdown('<div class="section-header">📝 Tender — PO Pending</div>', unsafe_allow_html=True)
    if not pending_tenders:
        st.markdown('<div class="alert-green">✅ All tenders have PO!</div>', unsafe_allow_html=True)
    else:
        for row in pending_tenders:
            client = row.get("client_name", "Unknown")
            status = row.get("po_status",   "Pending")
            st.markdown(f'<div class="alert-amber">⚠️ <b>{client}</b> — PO Status: {status}</div>', unsafe_allow_html=True)

    # ── SECTION 5: Tender Submission Deadlines ────────────────
    st.markdown('<div class="section-header">⏰ Tender Submission Deadlines</div>', unsafe_allow_html=True)
    try:
        if os.path.exists(TENDER_SUBMISSION_FILE):
            sub_df = _load_tender_sub_cached()
            if not sub_df.empty and "Deadline" in sub_df.columns:
                sub_df["Deadline"] = pd.to_datetime(sub_df["Deadline"], errors="coerce")
                today = pd.Timestamp.today().normalize()

                # Overdue — not submitted
                overdue_sub = sub_df[
                    (sub_df["Deadline"] < today) &
                    (sub_df["Submission Status"].astype(str).str.lower() != "submitted")
                ] if "Submission Status" in sub_df.columns else pd.DataFrame()

                # Due soon — next 7 days
                due_soon = sub_df[
                    (sub_df["Deadline"] >= today) &
                    (sub_df["Deadline"] <= today + pd.Timedelta(days=7)) &
                    (sub_df["Submission Status"].astype(str).str.lower() != "submitted")
                ] if "Submission Status" in sub_df.columns else pd.DataFrame()

                if overdue_sub.empty and due_soon.empty:
                    st.markdown('<div class="alert-green">✅ No upcoming submission deadlines!</div>', unsafe_allow_html=True)
                else:
                    for _, row in overdue_sub.iterrows():
                        days_ago = (today - row["Deadline"]).days
                        st.markdown(
                            f'<div class="alert-red">🚨 OVERDUE! <b>{row.get("Client Name","")}</b> — '
                            f'{row.get("Tender Ref","")} — Was due {days_ago} day(s) ago!</div>',
                            unsafe_allow_html=True
                        )
                    for _, row in due_soon.iterrows():
                        days_left = (row["Deadline"] - today).days
                        color = "alert-red" if days_left <= 2 else "alert-amber"
                        st.markdown(
                            f'<div class="{color}">⏰ <b>{row.get("Client Name","")}</b> — '
                            f'{row.get("Tender Ref","")} — '
                            f'Due in {days_left} day(s): {row["Deadline"].strftime("%d-%b-%Y")}</div>',
                            unsafe_allow_html=True
                        )
        else:
            st.markdown('<div class="alert-green">✅ No submission deadlines logged yet.</div>', unsafe_allow_html=True)
    except Exception as e:
        st.markdown('<div class="alert-green">✅ No submission deadlines found.</div>', unsafe_allow_html=True)

    # ── SECTION: Desk-Specific Smart Alerts ──────────────────
    st.markdown('<div class="section-header">🔗 Desk-Specific Smart Alerts</div>', unsafe_allow_html=True)

    if _role_now in ("desk1", "md"):
        # Outstanding > 30 days → Desk 1 follow-up
        st.markdown("**💸 Desk 1 — Payment Follow-up (Outstanding > 30 days):**")
        try:
            _bd = load_billing()
            if not _bd.empty and "payment_status" in _bd.columns and "invoice_date" in _bd.columns:
                _bd["invoice_date"] = pd.to_datetime(_bd["invoice_date"], errors="coerce")
                _cutoff = pd.Timestamp.today() - pd.Timedelta(days=30)
                _overdue = _bd[
                    (_bd["payment_status"].astype(str).str.lower().isin(["pending","Pending"])) &
                    (_bd["invoice_date"] < _cutoff)
                ]
                if _overdue.empty:
                    st.markdown('<div class="alert-green">✅ No overdue payments (beyond 30 days).</div>', unsafe_allow_html=True)
                else:
                    for _, _r in _overdue.head(10).iterrows():
                        _days = (pd.Timestamp.today() - _r["invoice_date"]).days if pd.notna(_r.get("invoice_date")) else "?"
                        _cl   = _r.get("client_name", _r.get("company","?"))
                        _amt  = float(_r.get("outstanding_amount", _r.get("amount",0)) or 0)
                        st.markdown(f'<div class="alert-red">🚨 <b>{_cl}</b> — Rs {_amt:,.0f} | {_days} days pending | Call immediately!</div>', unsafe_allow_html=True)
            else:
                st.info("Billing data not found.")
        except Exception as _e:
            st.caption(f"Billing load error: {_e}")

        # Low stock → Desk 1 can't sell
        st.markdown("**📦 Desk 1 — Stock Alert (Check stock before selling):**")
        try:
            _oos = stock_summ.get("out_of_stock", [])
            _low = stock_summ.get("low_stock", [])
            if not _oos and not _low:
                st.markdown('<div class="alert-green">✅ All products are in stock.</div>', unsafe_allow_html=True)
            else:
                if _oos:
                    _oos_list = _oos if isinstance(_oos, list) else []
                    for _p in _oos_list[:5]:
                        _pn = _p.get("product_name", str(_p)) if isinstance(_p, dict) else str(_p)
                        st.markdown(f'<div class="alert-red">❌ OUT OF STOCK: <b>{_pn}</b> — Do not sell this product!</div>', unsafe_allow_html=True)
                if _low:
                    _low_list = _low if isinstance(_low, list) else []
                    for _p in _low_list[:5]:
                        _pn = _p.get("product_name", str(_p)) if isinstance(_p, dict) else str(_p)
                        st.markdown(f'<div class="alert-amber">⚠️ LOW STOCK: <b>{_pn}</b> — Reorder urgently!</div>', unsafe_allow_html=True)
        except: pass

    if _role_now in ("desk4", "md"):
        st.markdown("**🏭 Desk 4 — Pending Stock Updates (from Desk 1 sales):**")
        _desk4_notifs = [n for n in _cdn_load() if "desk4" in n.get("to_desks",[]) and n.get("type") == "sale_dispatch"]
        if not _desk4_notifs:
            st.markdown('<div class="alert-green">✅ All stock entries are up to date.</div>', unsafe_allow_html=True)
        else:
            for _n in reversed(_desk4_notifs[-10:]):
                _read = "desk4" in _n.get("read_by",[])
                _prefix = "" if _read else "🆕 "
                st.markdown(f'<div class="alert-amber">{_prefix}{_n["message"]} <i>({_n["created_at"]})</i></div>', unsafe_allow_html=True)

    if _role_now in ("desk3", "md"):
        st.markdown("**💳 Desk 3 — Pending Invoice Notifications (from Desk 2):**")
        _desk3_notifs = [n for n in _cdn_load() if "desk3" in n.get("to_desks",[]) and n.get("type") == "tender_won_accounts"]
        if not _desk3_notifs:
            st.markdown('<div class="alert-green">✅ No pending invoice notifications.</div>', unsafe_allow_html=True)
        else:
            for _n in reversed(_desk3_notifs[-10:]):
                _read = "desk3" in _n.get("read_by",[])
                _prefix = "" if _read else "🆕 "
                st.markdown(f'<div class="alert-green">{_prefix}{_n["message"]} <i>({_n["created_at"]})</i></div>', unsafe_allow_html=True)

    st.markdown("---")

    # ── SECTION 5: Send Email Alerts ─────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="section-header">📧 Send Email Alerts</div>', unsafe_allow_html=True)
    c1,c2,c3,c4,c5 = st.columns(5)
    if c1.button("💸 Payment",         use_container_width=True, type="primary", key="alt_pay"):
        with st.spinner("Checking..."):
            try:
                from alerts.alert_agent import AlertAgent
                sent = AlertAgent().check_payment_overdue()
                st.success("✅ Sent!" if sent else "ℹ️ No pending payments")
            except ImportError:
                billing = load_billing()
                if not billing.empty and "payment_status" in billing.columns:
                    pend = len(billing[billing["payment_status"].astype(str).str.lower()=="pending"])
                    st.markdown(f'<div class="alert-amber">⚠️ {pend} pending payment(s). Setup alert_agent.py to send emails.</div>', unsafe_allow_html=True)
                else:
                    st.info("ℹ️ No pending payments found")
            except Exception as e: st.error(f"Error: {e}")

    if c2.button("🚨 Outstanding",     use_container_width=True, type="primary", key="alt_out"):
        with st.spinner("Checking..."):
            try:
                from alerts.alert_agent import AlertAgent
                sent = AlertAgent().check_outstanding_critical()
                st.success("✅ Sent!" if sent else "ℹ️ No critical outstanding")
            except ImportError:
                try:
                    from smart_accounts import load_outstanding as _lo
                    df_out = _dedup_df(_lo())
                    if not df_out.empty and "pending_amount" in df_out.columns:
                        total = float(df_out["pending_amount"].sum())
                        st.markdown(f'<div class="alert-red">🚨 Total Outstanding: Rs {total:,.0f}. Setup alert_agent.py to send emails.</div>', unsafe_allow_html=True)
                except: st.info("ℹ️ No outstanding data found")
            except Exception as e: st.error(f"Error: {e}")

    if c3.button("📦 Stock",           use_container_width=True, type="primary", key="alt_stk"):
        with st.spinner("Checking..."):
            try:
                from alerts.alert_agent import AlertAgent
                sent = AlertAgent().check_stock()
                st.success("✅ Sent!" if sent else "ℹ️ All in stock")
            except ImportError:
                try:
                    from utils.stock_loader import get_stock_summary
                    ss  = get_stock_summary()
                    oos = ss.get("out_of_stock", 0)
                    low = ss.get("low_stock", 0)
                    oos = oos if isinstance(oos, int) else len(oos) if oos else 0
                    low = low if isinstance(low, int) else len(low) if low else 0
                    if oos > 0 or low > 0:
                        st.markdown(f'<div class="alert-red">❌ {oos} OOS, ⚠️ {low} Low Stock. Setup alert_agent.py to send emails.</div>', unsafe_allow_html=True)
                    else:
                        st.success("✅ All products in stock!")
                except: st.info("ℹ️ Could not load stock data")
            except Exception as e: st.error(f"Error: {e}")

    if c4.button("📝 Tender",          use_container_width=True, type="primary", key="alt_ten"):
        with st.spinner("Checking..."):
            try:
                from alerts.alert_agent import AlertAgent
                sent = AlertAgent().check_tender_deadlines()
                st.success("✅ Sent!" if sent else "ℹ️ All tenders have PO")
            except ImportError:
                st.info("ℹ️ Setup alerts/alert_agent.py to send tender alerts via email/WhatsApp")
            except Exception as e: st.error(f"Error: {e}")
    if c5.button("🚀 Send ALL",        use_container_width=True, type="primary", key="alt_all"):
        with st.spinner("Checking all alerts..."):
            try:
                from alerts.alert_agent import AlertAgent
                ag = AlertAgent()
                results = ag.run_all_checks()
                alerts_sent = getattr(ag, "alerts_sent", [])
                sent_count  = len(alerts_sent) if hasattr(alerts_sent, "__len__") else int(alerts_sent or 0)
                if sent_count > 0:
                    st.success(f"✅ {sent_count} alert email(s) sent!")
                else:
                    st.info("ℹ️ No alerts to send — everything looks good!")
            except ImportError:
                # alert_agent not available — show summary instead
                st.markdown('<div class="section-header">📊 Alert Summary</div>', unsafe_allow_html=True)
                alert_lines = []
                try:
                    from utils.stock_loader import get_stock_summary
                    ss = get_stock_summary()
                    oos = ss.get("out_of_stock", 0)
                    if isinstance(oos, int) and oos > 0:
                        alert_lines.append(f"❌ {oos} products OUT OF STOCK")
                    low = ss.get("low_stock", 0)
                    if isinstance(low, int) and low > 0:
                        alert_lines.append(f"⚠️ {low} products LOW stock")
                except: pass
                try:
                    from smart_accounts import load_outstanding as _lo
                    df_out = _lo()
                    if not df_out.empty and "pending_amount" in df_out.columns:
                        total = float(df_out["pending_amount"].sum())
                        if total > 0:
                            alert_lines.append(f"💳 Outstanding: Rs {total:,.0f}")
                except: pass
                if alert_lines:
                    for line in alert_lines:
                        st.markdown(f'<div class="alert-amber">⚠️ {line}</div>', unsafe_allow_html=True)
                    st.info("💡 To send WhatsApp/Email alerts — setup alerts/alert_agent.py with Twilio/Gmail credentials")
                else:
                    st.success("✅ All systems healthy — no critical alerts!")
            except Exception as e:
                st.error(f"Error: {e}")

    # ── SECTION 6: Auto Alert Settings ───────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="section-header">🤖 Auto Alert Settings — Daily Scheduled Email</div>', unsafe_allow_html=True)

    _TASK_NAME    = "PermaweldDailyAlert"
    _PYTHON_EXE   = r"C:\Users\LENOVO\AppData\Local\Programs\Python\Python311\python.exe"
    _ALERT_SCRIPT = r"C:\Users\rajpu\Desktop\permaweld_ai\run_daily_alerts.py"
    _ALERT_LOG    = r"C:\Users\rajpu\Desktop\permaweld_ai\logs\alert_run.log"

    def _get_task_status():
        try:
            import subprocess
            result = subprocess.run(
                ["schtasks", "/query", "/tn", _TASK_NAME, "/fo", "CSV", "/nh"],
                capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                parts = result.stdout.strip().strip('"').split('","')
                status   = parts[2].strip('"') if len(parts) > 2 else "Unknown"
                next_run = parts[1].strip('"') if len(parts) > 1 else "Unknown"
                return True, status, next_run
        except: pass
        return False, "Not Found", "—"

    def _get_task_time():
        try:
            import subprocess
            result = subprocess.run(
                ["schtasks", "/query", "/tn", _TASK_NAME, "/fo", "LIST"],
                capture_output=True, text=True, timeout=5
            )
            for line in result.stdout.splitlines():
                if "Start Time" in line:
                    return line.split(":", 1)[1].strip()
        except: pass
        return "09:30:00 AM"

    def _get_last_log():
        try:
            if os.path.exists(_ALERT_LOG):
                with open(_ALERT_LOG, encoding="utf-8") as _lf:
                    lines = _lf.readlines()
                last_lines = [l.rstrip() for l in lines[-8:] if l.strip()]
                return last_lines
        except: pass
        return []

    _task_exists, _task_status, _task_next = _get_task_status()
    _task_time = _get_task_time()
    _last_log  = _get_last_log()

    # Status banner
    if _task_exists:
        st.markdown(f'<div class="alert-green">✅ <b>Auto Alert is ACTIVE</b> — Daily email sent automatically every morning | Status: {_task_status}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="alert-red">❌ <b>Auto Alert is NOT SET UP</b> — Click "Setup Auto Alert" below to activate</div>', unsafe_allow_html=True)

    _ac1, _ac2, _ac3 = st.columns(3)
    _ac1.metric("📅 Next Run", _task_next.split(" ")[0] if _task_exists else "—")
    _ac2.metric("⏰ Scheduled Time", _task_time[:8] if _task_time else "09:30 AM")
    _ac3.metric("📋 Task Status", _task_status if _task_exists else "Not Configured")

    st.markdown("<br>", unsafe_allow_html=True)
    _col1, _col2, _col3, _col4 = st.columns(4)

    # Setup / Re-setup button
    if _col1.button("⚙️ Setup Auto Alert", use_container_width=True, type="primary", key="auto_setup"):
        with st.spinner("Setting up auto alert..."):
            try:
                import subprocess
                _new_time = st.session_state.get("_auto_alert_time", "09:30")
                subprocess.run(["schtasks", "/delete", "/tn", _TASK_NAME, "/f"], capture_output=True)
                result = subprocess.run([
                    "schtasks", "/create",
                    "/tn", _TASK_NAME,
                    "/tr", f'"{_PYTHON_EXE}" "{_ALERT_SCRIPT}"',
                    "/sc", "daily",
                    "/st", _new_time,
                    "/f"
                ], capture_output=True, text=True, timeout=15)
                if result.returncode == 0:
                    st.success(f"✅ Auto Alert activated! Daily email at {_new_time} AM")
                    st.rerun()
                else:
                    st.error(f"Setup failed: {result.stderr}")
            except Exception as _e:
                st.error(f"Error: {_e}")

    # Send Now button
    if _col2.button("🚀 Send Now", use_container_width=True, type="primary", key="auto_send_now"):
        with st.spinner("Sending full alert email..."):
            try:
                import subprocess
                result = subprocess.run(
                    [_PYTHON_EXE, _ALERT_SCRIPT],
                    capture_output=True, text=True, timeout=60,
                    cwd=r"C:\Users\rajpu\Desktop\permaweld_ai",
                    env={**os.environ, "PYTHONPATH": r"C:\Users\rajpu\Desktop\permaweld_ai"}
                )
                if "Email sent" in result.stdout or "sent" in result.stdout.lower():
                    st.success("✅ Alert email sent successfully!")
                elif result.returncode == 0:
                    st.success("✅ Alert check completed!")
                else:
                    st.error(f"Error: {result.stderr[:200] if result.stderr else 'Unknown error'}")
                st.rerun()
            except Exception as _e:
                st.error(f"Error: {_e}")

    # Change time
    if _col3.button("🕐 Change Time", use_container_width=True, key="auto_chg_time"):
        st.session_state["_show_time_picker"] = not st.session_state.get("_show_time_picker", False)

    # Disable button
    if _task_exists:
        if _col4.button("🔴 Disable Auto Alert", use_container_width=True, key="auto_disable"):
            try:
                import subprocess
                subprocess.run(["schtasks", "/delete", "/tn", _TASK_NAME, "/f"], capture_output=True)
                st.warning("⚠️ Auto Alert disabled.")
                st.rerun()
            except Exception as _e:
                st.error(f"Error: {_e}")

    # Time picker (toggle)
    if st.session_state.get("_show_time_picker", False):
        with st.form("auto_time_form"):
            _new_hr  = st.selectbox("Hour:", [f"{h:02d}" for h in range(6, 22)], index=3, key="auto_hr")
            _new_min = st.selectbox("Minute:", ["00", "15", "30", "45"], index=2, key="auto_min")
            if st.form_submit_button("✅ Apply New Time", type="primary"):
                _new_time_val = f"{_new_hr}:{_new_min}"
                try:
                    import subprocess
                    subprocess.run(["schtasks", "/delete", "/tn", _TASK_NAME, "/f"], capture_output=True)
                    result = subprocess.run([
                        "schtasks", "/create",
                        "/tn", _TASK_NAME,
                        "/tr", f'"{_PYTHON_EXE}" "{_ALERT_SCRIPT}"',
                        "/sc", "daily",
                        "/st", _new_time_val,
                        "/f"
                    ], capture_output=True, text=True, timeout=15)
                    if result.returncode == 0:
                        st.success(f"✅ Auto Alert rescheduled to {_new_time_val} daily!")
                        st.session_state["_show_time_picker"] = False
                        st.rerun()
                    else:
                        st.error(f"Failed: {result.stderr}")
                except Exception as _te:
                    st.error(f"Error: {_te}")

    # Last run log
    if _last_log:
        st.markdown("**📋 Last Run Log:**")
        _log_txt = "\n".join(_last_log)
        _log_color = "#1B5E20" if any("✅" in l or "sent" in l.lower() for l in _last_log) else "#B71C1C"
        st.markdown(f'<pre style="background:#f8f9fa;padding:10px;border-radius:5px;font-size:11px;color:{_log_color};border-left:4px solid {_log_color};max-height:150px;overflow-y:auto">{_log_txt}</pre>', unsafe_allow_html=True)
    else:
        st.caption("No log yet — auto alert has not run yet. Click 'Send Now' to test.")

    _to_email = os.getenv("ALERT_TO_EMAIL", "—")
    st.caption(f"📧 Alert emails go to: **{_to_email}** | Change in .env file → ALERT_TO_EMAIL")

    # ── Evening Summary sub-panel ─────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="section-header">🌆 Evening Summary — Auto WhatsApp + Email at 7 PM</div>', unsafe_allow_html=True)

    _EVE_TASK  = "PermaweldEveningSummary"
    _EVE_SCRIPT= r"C:\Users\rajpu\Desktop\permaweld_ai\run_evening_summary.py"
    _EVE_LOG   = r"C:\Users\rajpu\Desktop\permaweld_ai\logs\evening_summary_log.txt"

    _eve_exists, _eve_status, _eve_next = _get_task_status.__wrapped__(_EVE_TASK) if hasattr(_get_task_status, '__wrapped__') else (False, "—", "—")

    def _eve_task_status():
        try:
            import subprocess
            r = subprocess.run(["schtasks", "/query", "/tn", _EVE_TASK, "/fo", "CSV", "/nh"],
                               capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                parts = r.stdout.strip().strip('"').split('","')
                return True, parts[2].strip('"') if len(parts) > 2 else "Ready", parts[1].strip('"') if len(parts) > 1 else "—"
        except: pass
        return False, "Not Found", "—"

    _e_exists, _e_status, _e_next = _eve_task_status()

    if _e_exists:
        st.markdown(f'<div class="alert-green">✅ <b>Evening Summary ACTIVE</b> — WhatsApp + Email auto-sent every day at 7:00 PM | Status: {_e_status}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="alert-amber">⚠️ Evening Summary not set up. Click Setup below.</div>', unsafe_allow_html=True)

    _ec1, _ec2, _ec3 = st.columns(3)

    if _ec1.button("⚙️ Setup Evening Summary", use_container_width=True, key="eve_setup"):
        try:
            import subprocess
            result = subprocess.run([
                "schtasks", "/create", "/tn", _EVE_TASK,
                "/tr", f'"{_PYTHON_EXE}" "{_EVE_SCRIPT}"',
                "/sc", "daily", "/st", "19:00", "/f"
            ], capture_output=True, text=True, timeout=15)
            if result.returncode == 0:
                st.success("✅ Evening Summary activated! WhatsApp + Email at 7 PM daily.")
                st.rerun()
            else:
                st.error(f"Setup failed: {result.stderr}")
        except Exception as _ee: st.error(f"Error: {_ee}")

    if _ec2.button("🚀 Send Evening Summary Now", use_container_width=True, key="eve_send_now"):
        with st.spinner("Sending evening summary..."):
            try:
                import subprocess
                result = subprocess.run(
                    [_PYTHON_EXE, _EVE_SCRIPT],
                    capture_output=True, text=True, timeout=60,
                    cwd=r"C:\Users\rajpu\Desktop\permaweld_ai",
                    env={**os.environ, "PYTHONPATH": r"C:\Users\rajpu\Desktop\permaweld_ai"}
                )
                if result.returncode == 0 or "sent" in result.stdout.lower():
                    st.success("✅ Evening summary sent!")
                else:
                    st.error(f"Error: {result.stderr[:200] if result.stderr else result.stdout[-200:]}")
                st.rerun()
            except Exception as _ee: st.error(f"Error: {_ee}")

    # Last evening log
    _eve_log_lines = []
    try:
        if os.path.exists(_EVE_LOG):
            with open(_EVE_LOG, encoding="utf-8") as _el: _eve_log_lines = _el.readlines()[-6:]
    except: pass
    if _eve_log_lines:
        _eve_color = "#1B5E20" if any("sent" in l.lower() for l in _eve_log_lines) else "#E65100"
        st.markdown(f'<pre style="background:#f8f9fa;padding:8px;border-radius:5px;font-size:11px;color:{_eve_color};border-left:4px solid {_eve_color}">' + "".join(_eve_log_lines) + '</pre>', unsafe_allow_html=True)
    else:
        st.caption("Evening summary has not run yet. Click 'Send Now' to test.")

    # ── WhatsApp Setup Wizard ─────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown('<div class="section-header">📱 WhatsApp Setup</div>', unsafe_allow_html=True)

    # Always reload .env fresh so dashboard picks up latest credentials
    try:
        from dotenv import load_dotenv as _reload_env
        _reload_env(r"C:\Users\rajpu\Desktop\permaweld_ai\.env", override=True)
        import importlib, utils.whatsapp_sender as _wm_mod
        importlib.reload(_wm_mod)
        _wa_cfg  = _wm_mod.get_setup_status()
        _wa_send = _wm_mod.send_whatsapp
    except Exception as _we:
        _wa_cfg  = {"any_configured": False, "active_provider": "none",
                    "green_api": {"configured": False}, "callmebot": {"configured": False},
                    "twilio": {"configured": False}}
        _wa_send = lambda m, **kw: {"success": False, "message": str(_we)}

    if _wa_cfg["any_configured"]:
        _prov = _wa_cfg["active_provider"].replace("_", " ").title()
        _to_display = _wa_cfg.get("twilio",{}).get("to") or _wa_cfg.get("green_api",{}).get("to") or _wa_cfg.get("callmebot",{}).get("phone","")
        st.markdown(f'<div class="alert-green">✅ <b>WhatsApp ACTIVE</b> — Provider: <b>{_prov}</b> | Sending to: <b>+{_to_display}</b></div>', unsafe_allow_html=True)
        if _wa_cfg.get("twilio", {}).get("configured"):
            st.caption(f"Twilio Sandbox → Account: {_wa_cfg['twilio']['sid']} | From: {_wa_cfg['twilio']['from']}")
        elif _wa_cfg.get("green_api", {}).get("configured"):
            st.caption(f"Green API → To: {_wa_cfg['green_api']['to']} | Instance: {_wa_cfg['green_api']['id']}")
        elif _wa_cfg.get("callmebot", {}).get("configured"):
            st.caption(f"CallMeBot → Phone: {_wa_cfg['callmebot']['phone']}")

        st.markdown("**📤 Send Alerts via WhatsApp:**")
        _wa1, _wa2, _wa3, _wa4, _wa5 = st.columns(5)

        # Outstanding Alert
        if _wa1.button("💳 Outstanding", use_container_width=True, type="primary", key="wa_outstanding_btn"):
            with st.spinner("Sending..."):
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")
                    _lines = [
                        "━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "📊 Outstanding Payment Report",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━",
                    ]
                    # Load fresh data directly
                    try:
                        from smart_accounts import load_outstanding as _lo_fn
                        df3 = _dedup_df(_lo_fn())
                    except:
                        try:
                            from utils.outstanding_loader import load_outstanding as _lo2
                            df3 = _lo2().get("sheet1", pd.DataFrame())
                        except: pass
                    if df3 is not None and not df3.empty and "pending_amount" in df3.columns:
                        _total = float(df3["pending_amount"].sum())
                        _lines.append(f"\n💰 *Total Outstanding:* Rs {_total:,.0f}")
                        if "payment_status" in df3.columns:
                            _overdue = df3[df3["payment_status"] == "overdue"]
                            _pending = df3[df3["payment_status"] == "pending"]
                            if not _overdue.empty:
                                _lines.append(f"🚨 *Overdue Accounts:* {len(_overdue)} parties")
                            if not _pending.empty:
                                _lines.append(f"⏳ *Pending Bills:* {len(_pending)} parties")
                            if not _overdue.empty:
                                _lines.append("\n*Overdue Party Details:*")
                                for _, _r in _overdue.head(5).iterrows():
                                    _nm = _r.get("customer_name", _r.get("party_name", "Unknown"))
                                    _am = float(_r.get("pending_amount", 0))
                                    _lines.append(f"  ▪ {_nm}  —  Rs {_am:,.0f}")
                                if len(_overdue) > 5:
                                    _lines.append(f"  _...and {len(_overdue)-5} more_")
                        _lines.append("\n_Immediate follow-up recommended._")
                    else:
                        _lines.append("\nNo outstanding data available at this time.")
                    _lines.append("━━━━━━━━━━━━━━━━━━━━━")
                    _lines.append("_Permaweld AI Dashboard_")
                    _res = _wa_send("\n".join(_lines))
                    if _res["success"]: st.success("✅ Outstanding alert sent!")
                    else: st.error(f"❌ {_res['message']}")
                except Exception as _e: st.error(f"Error: {_e}")

        # Stock Alert
        if _wa2.button("📦 Stock", use_container_width=True, type="primary", key="wa_stock_btn"):
            with st.spinner("Sending..."):
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")
                    _lines = [
                        "━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "📦 Inventory Status Report",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━",
                    ]
                    try:
                        from utils.stock_loader import load_stock_data as _lsd
                        df1 = _lsd()
                    except:
                        pass
                    if df1 is not None and not df1.empty:
                        _oos = df1[df1["stock_status"] == "out_of_stock"] if "stock_status" in df1.columns else pd.DataFrame()
                        _low = df1[df1["stock_status"] == "low_stock"] if "stock_status" in df1.columns else pd.DataFrame()
                        _lines.append(f"\n❌ *Out of Stock:* {len(_oos)} items")
                        _lines.append(f"⚠️ *Low Stock:* {len(_low)} items")
                        if not _oos.empty:
                            _lines.append("\n*Items Requiring Immediate Reorder:*")
                            _nm_col = "product_name" if "product_name" in _oos.columns else _oos.columns[0]
                            for _, _r in _oos.head(6).iterrows():
                                _lines.append(f"  ▪ {_r[_nm_col]}")
                            if len(_oos) > 6:
                                _lines.append(f"  _...and {len(_oos)-6} more items_")
                        _lines.append("\n_Please arrange procurement at the earliest._")
                    else:
                        _lines.append("\nStock data is not available at this time.")
                    _lines.append("━━━━━━━━━━━━━━━━━━━━━")
                    _lines.append("_Permaweld AI Dashboard_")
                    _res = _wa_send("\n".join(_lines))
                    if _res["success"]: st.success("✅ Stock alert sent!")
                    else: st.error(f"❌ {_res['message']}")
                except Exception as _e: st.error(f"Error: {_e}")

        # Billing Alert
        if _wa3.button("💰 Billing", use_container_width=True, type="primary", key="wa_billing_btn"):
            with st.spinner("Sending..."):
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")
                    _lines = [
                        "━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "💰 Billing & OD Status Report",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━",
                    ]
                    try:
                        _bill_fresh = load_billing()
                        if not _bill_fresh.empty: df3 = _bill_fresh
                    except: pass
                    if df3 is not None and not df3.empty:
                        if "od_used" in df3.columns and "od_limit" in df3.columns:
                            _od_tot  = float(df3["od_limit"].sum())
                            _od_used = float(df3["od_used"].sum())
                            _od_free = _od_tot - _od_used
                            _od_pct  = (_od_used / _od_tot * 100) if _od_tot > 0 else 0
                            _lines.append(f"\n📊 *OD Utilisation:* {_od_pct:.1f}%")
                            _lines.append(f"💳 *OD Used:*    Rs {_od_used:,.0f}")
                            _lines.append(f"🏦 *OD Limit:*   Rs {_od_tot:,.0f}")
                            _lines.append(f"✅ *Available:*  Rs {_od_free:,.0f}")
                            if _od_pct >= 80:
                                _lines.append("\n⚠️ *OD limit is critically high. Immediate review required.*")
                        if "payment_status" in df3.columns:
                            _pend = df3[df3["payment_status"] == "pending"]
                            _over = df3[df3["payment_status"] == "overdue"]
                            if not _pend.empty:
                                _lines.append(f"\n⏳ *Pending Bills:* {len(_pend)}")
                            if not _over.empty:
                                _lines.append(f"🚨 *Overdue Bills:* {len(_over)}")
                    else:
                        _lines.append("\nBilling data is not available at this time.")
                    _lines.append("━━━━━━━━━━━━━━━━━━━━━")
                    _lines.append("_Permaweld AI Dashboard_")
                    _res = _wa_send("\n".join(_lines))
                    if _res["success"]: st.success("✅ Billing alert sent!")
                    else: st.error(f"❌ {_res['message']}")
                except Exception as _e: st.error(f"Error: {_e}")

        # Tender Alert
        if _wa4.button("📝 Tender", use_container_width=True, type="primary", key="wa_tender_btn"):
            with st.spinner("Sending..."):
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")
                    _lines = [
                        "━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "📝 Tender Deadline Report",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━",
                    ]
                    try:
                        from utils.tender_loader import load_tender_data as _ltd
                        _td = _ltd()
                        _tf = [v for v in _td.values() if isinstance(v, pd.DataFrame) and not v.empty]
                        if _tf: df2 = pd.concat(_tf, ignore_index=True)
                    except: pass
                    if df2 is not None and not df2.empty:
                        _upcoming = get_upcoming_tenders(df2)
                        if not _upcoming.empty:
                            _lines.append(f"\n📋 *Upcoming Tenders:* {len(_upcoming)}\n")
                            for _, _r in _upcoming.head(5).iterrows():
                                _tn = _r.get("tender_name", _r.get("name", "Unknown"))
                                _dd = _r.get("deadline", _r.get("due_date", "N/A"))
                                _lines.append(f"  ▪ {_tn}")
                                _lines.append(f"    Deadline: {_dd}")
                            if len(_upcoming) > 5:
                                _lines.append(f"\n  _...and {len(_upcoming)-5} more tenders_")
                            _lines.append("\n_Please ensure timely submission of documents._")
                        else:
                            _lines.append("\n✅ No urgent tender deadlines at this time.")
                    else:
                        _lines.append("\nTender data is not available at this time.")
                    _lines.append("━━━━━━━━━━━━━━━━━━━━━")
                    _lines.append("_Permaweld AI Dashboard_")
                    _res = _wa_send("\n".join(_lines))
                    if _res["success"]: st.success("✅ Tender alert sent!")
                    else: st.error(f"❌ {_res['message']}")
                except Exception as _e: st.error(f"Error: {_e}")

        # Test Message
        if _wa5.button("🧪 Test Msg", use_container_width=True, key="wa_test_btn"):
            with st.spinner("Sending test..."):
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")
                    _test_msg = "\n".join([
                        "━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "✅ WhatsApp Connection Test",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━",
                        "\nYour WhatsApp alert system is working correctly.",
                        "You will receive business alerts on this number.",
                        "\n_Permaweld AI Dashboard_",
                    ])
                    _res = _wa_send(_test_msg)
                    if _res["success"]: st.success(f"✅ Test sent via {_res.get('provider','').replace('_',' ').title()}!")
                    else: st.error(f"❌ Failed: {_res['message']}")
                except Exception as _te: st.error(f"Error: {_te}")

        # Send ALL + PDF
        st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
        _allcol1, _allcol2 = st.columns([2, 1])
        _send_all_clicked = _allcol1.button("🚀 Send Full Report via WhatsApp", use_container_width=True, type="primary", key="wa_all_btn")
        _pdf_dl_clicked   = _allcol2.button("📄 PDF + Email + WhatsApp", use_container_width=True, key="wa_pdf_btn")

        if _pdf_dl_clicked:
            with st.spinner("Generating PDF..."):
                try:
                    import datetime as _dt
                    from utils.pdf_generator import PermaweldPDFGenerator
                    _pdf_path = PermaweldPDFGenerator().generate_stock_report()

                    # Step 1 — Download button in dashboard
                    with open(_pdf_path, "rb") as _pf:
                        _pdf_bytes = _pf.read()
                    st.download_button(
                        label="⬇️ Download PDF Report",
                        data=_pdf_bytes,
                        file_name=os.path.basename(_pdf_path),
                        mime="application/pdf",
                        use_container_width=True,
                        key="wa_pdf_dl_btn",
                    )
                    st.success("✅ PDF ready — Download it using the button above!")

                    # Step 2 — Email with PDF attached
                    _email_to = os.getenv("ALERT_TO_EMAIL", os.getenv("REPORT_EMAIL_TO",""))
                    if _email_to:
                        try:
                            from report_sender import send_email_with_pdf
                            _now_str  = _dt.datetime.now().strftime("%d %b %Y")
                            _subj     = f"Permaweld — Stock & Billing Report | {_now_str}"
                            _body_html= f"""
                            <div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto">
                              <div style="background:linear-gradient(135deg,#1B5E20,#2E7D32);padding:20px;border-radius:10px 10px 0 0">
                                <h2 style="color:white;margin:0">📄 Permaweld — Daily Stock & Billing Report</h2>
                                <p style="color:#A5D6A7;margin:5px 0 0">{_now_str}</p>
                              </div>
                              <div style="background:#fff;padding:20px;border:1px solid #e0e0e0;border-radius:0 0 10px 10px">
                                <p>Please find the attached PDF report containing:</p>
                                <ul>
                                  <li>📦 Full Stock Status (Out of Stock, Low Stock, In Stock)</li>
                                  <li>🚚 Dispatch Log</li>
                                  <li>💰 Billing & OD Status</li>
                                </ul>
                                <p style="color:#888;font-size:12px">Auto-generated by Permaweld AI Dashboard</p>
                              </div>
                            </div>"""
                            _email_ok = send_email_with_pdf(
                                to_emails   = [_email_to],
                                subject     = _subj,
                                body_html   = _body_html,
                                pdf_path    = _pdf_path,
                            )
                            if _email_ok:
                                st.success(f"✅ PDF Email sent to {_email_to}!")
                            else:
                                st.warning("Email sending failed — check Gmail credentials in .env")
                        except Exception as _em_e:
                            st.warning(f"Email error: {_em_e}")
                    else:
                        st.info("💡 To send email, set ALERT_TO_EMAIL in your .env file")

                    # Step 2 — send 2 WhatsApp messages (Stock + Alerts)
                    try:
                        import importlib, utils.whatsapp_sender as _wm_mod
                        importlib.reload(_wm_mod)
                        if not _wm_mod.get_setup_status()["any_configured"]:
                            st.warning("WhatsApp not configured.")
                        else:
                            _now_wa = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")

                            # ── MSG 1: Full Stock Report ──────────────────────
                            _m1 = [
                                "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                                "*PERMAWELD PVT. LTD.*",
                                "📦 Full Stock Report",
                                f"_{_now_wa}_",
                                "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                            ]
                            try:
                                from utils.stock_loader import load_stock_data as _lsd2, get_dispatch_df as _gdd2
                                _s2  = _lsd2()
                                _dd2 = _gdd2()
                                if not _s2.empty and "stock_status" in _s2.columns:
                                    _nc2  = "product_name" if "product_name" in _s2.columns else _s2.columns[0]
                                    _oos2 = _s2[_s2["stock_status"]=="out_of_stock"]
                                    _low2 = _s2[_s2["stock_status"]=="low_stock"]
                                    _ok2  = _s2[_s2["stock_status"]=="in_stock"]
                                    _m1.append(f"\n📊 *Summary:* Total {len(_s2)} items")
                                    _m1.append(f"  ✅ In Stock: {len(_ok2)}  |  ❌ OOS: {len(_oos2)}  |  ⚠️ Low: {len(_low2)}")

                                    if not _oos2.empty:
                                        _m1.append(f"\n❌ *OUT OF STOCK — {len(_oos2)} items*")
                                        for _, _r2 in _oos2.iterrows():
                                            _m1.append(f"  ▪ {str(_r2[_nc2])[:35]} [{str(_r2.get('category',''))}]")

                                    if not _low2.empty:
                                        _m1.append(f"\n⚠️ *LOW STOCK — {len(_low2)} items*")
                                        for _, _r2 in _low2.iterrows():
                                            _bl2 = float(_r2.get("current_stock",_r2.get("balance",0)) or 0)
                                            _m1.append(f"  ▪ {str(_r2[_nc2])[:35]} — Bal: {_bl2:.0f}")

                                    # Recent dispatches
                                    if not _dd2.empty and "product" in _dd2.columns:
                                        _tot_d = len(_dd2)
                                        _m1.append(f"\n🚚 *Recent Dispatches: {_tot_d} entries*")
                                        if "qty" in _dd2.columns:
                                            _tq = pd.to_numeric(_dd2["qty"], errors="coerce").sum()
                                            _m1.append(f"  Total Qty Shipped: {_tq:,.0f} units")
                                        _top_d = _dd2.groupby("product").size().nlargest(5)
                                        _m1.append("  *Top dispatched:*")
                                        for _pn, _pc in _top_d.items():
                                            _m1.append(f"  ▪ {str(_pn)[:30]} — {_pc} dispatches")
                                else:
                                    _m1.append("\nNo stock data found. Please upload stock Excel file.")
                            except Exception as _se2:
                                _m1.append(f"\nStock load error: {_se2}")

                            _m1 += ["━━━━━━━━━━━━━━━━━━━━━━━━━━", "_Permaweld AI Dashboard_"]
                            _r1 = _wm_mod.send_whatsapp("\n".join(_m1))

                            # ── MSG 2: Full Alert Report ──────────────────────
                            _m2 = [
                                "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                                "*PERMAWELD PVT. LTD.*",
                                "🔔 Full Alert Report",
                                f"_{_now_wa}_",
                                "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                            ]

                            # Outstanding — all overdue + pending
                            try:
                                from smart_accounts import load_outstanding as _lo3
                                _od3 = _dedup_df(_lo3())
                                if not _od3.empty and "pending_amount" in _od3.columns:
                                    _tot3 = float(_od3["pending_amount"].sum())
                                    _m2.append(f"\n💳 *Outstanding Dues*")
                                    _m2.append(f"  Total: *Rs {_tot3:,.0f}*")
                                    if "payment_status" in _od3.columns:
                                        _ov3 = _od3[_od3["payment_status"]=="overdue"]
                                        _pe3 = _od3[_od3["payment_status"]=="pending"]
                                        if not _ov3.empty:
                                            _m2.append(f"  🚨 *Overdue — {len(_ov3)} parties:*")
                                            for _, _r3 in _ov3.nlargest(8,"pending_amount").iterrows():
                                                _n3 = _r3.get("customer_name",_r3.get("party_name","?"))
                                                _a3 = float(_r3.get("pending_amount",0))
                                                _m2.append(f"  ▪ {str(_n3)[:28]}: Rs {_a3:,.0f}")
                                        if not _pe3.empty:
                                            _m2.append(f"  ⏳ Pending: {len(_pe3)} parties")
                            except: _m2.append("\n💳 Outstanding: No data")

                            # Billing OD
                            try:
                                _b2 = load_billing()
                                if not _b2.empty and "od_used" in _b2.columns and "od_limit" in _b2.columns:
                                    _ou2 = float(_b2["od_used"].sum())
                                    _ol2 = float(_b2["od_limit"].sum())
                                    _op2 = (_ou2/_ol2*100) if _ol2>0 else 0
                                    _of2 = _ol2 - _ou2
                                    _m2.append(f"\n📊 *OD / Billing Status*")
                                    _m2.append(f"  Utilisation: *{_op2:.1f}%*")
                                    _m2.append(f"  Used: Rs {_ou2:,.0f}")
                                    _m2.append(f"  Limit: Rs {_ol2:,.0f}")
                                    _m2.append(f"  Available: Rs {_of2:,.0f}")
                                    if _op2 >= 80:
                                        _m2.append("  ⚠️ *OD limit critically high!*")
                            except: pass

                            # Tenders
                            try:
                                from utils.tender_loader import load_tender_data as _ltd2
                                _td2 = _ltd2()
                                _tf2 = [v for v in _td2.values() if isinstance(v,pd.DataFrame) and not v.empty]
                                if _tf2:
                                    _tdf2 = pd.concat(_tf2, ignore_index=True)
                                    _upc2 = get_upcoming_tenders(_tdf2)
                                    if not _upc2.empty:
                                        _m2.append(f"\n📝 *Upcoming Tenders — {len(_upc2)}*")
                                        for _, _r4 in _upc2.head(5).iterrows():
                                            _tn4 = _r4.get("tender_name",_r4.get("name","Unknown"))
                                            _dd4 = _r4.get("deadline",_r4.get("due_date",""))
                                            _m2.append(f"  ▪ {str(_tn4)[:30]} — {_dd4}")
                                    else:
                                        _m2.append("\n📝 *Tenders:* No urgent deadlines")
                            except: pass

                            _m2 += [
                                "",
                                "📥 *PDF Report: Download from Dashboard*",
                                "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                                "_Permaweld AI Dashboard_"
                            ]
                            _r2 = _wm_mod.send_whatsapp("\n".join(_m2))

                            if _r1["success"] and _r2["success"]:
                                st.success("✅ 2 WhatsApp messages sent! (Stock Report + Full Alert Report)")
                            elif _r1["success"]:
                                st.warning("✅ Stock report sent. Alert report failed.")
                            elif _r2["success"]:
                                st.warning("✅ Alert report sent. Stock report failed.")
                            else:
                                st.error(f"WhatsApp failed: {_r1.get('message','')}")
                    except Exception as _upe:
                        st.warning(f"WhatsApp error: {_upe}")

                except Exception as _pe:
                    st.error(f"PDF error: {_pe}")

        if _send_all_clicked:
            with st.spinner("Loading all data and sending report..."):
                try:
                    import datetime as _dt
                    _now = _dt.datetime.now().strftime("%d %b %Y  |  %I:%M %p")

                    # ── Load all data fresh ───────────────────────────────
                    # Stock
                    try:
                        from utils.stock_loader import load_stock_data as _lsd, get_dispatch_df as _gdd
                        _stk_df  = _lsd()
                        _disp_df = _gdd()
                    except:
                        _stk_df  = df1 if df1 is not None else pd.DataFrame()
                        _disp_df = pd.DataFrame()

                    # Outstanding
                    try:
                        from smart_accounts import load_outstanding as _lo_fn
                        _out_df = _dedup_df(_lo_fn())
                        if _out_df.empty: raise Exception()
                    except:
                        try:
                            from utils.outstanding_loader import load_outstanding as _lo2
                            _out_df = _lo2().get("sheet1", pd.DataFrame())
                        except:
                            _out_df = df3 if df3 is not None else pd.DataFrame()

                    # Billing
                    try:
                        _bill_df = load_billing()
                    except:
                        _bill_df = pd.DataFrame()

                    # ── MSG 1: Stock Report ───────────────────────────────
                    _msg1 = [
                        "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "📦 Stock & Inventory Report",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                    ]
                    if not _stk_df.empty and "stock_status" in _stk_df.columns:
                        _oos_df = _stk_df[_stk_df["stock_status"] == "out_of_stock"]
                        _low_df = _stk_df[_stk_df["stock_status"] == "low_stock"]
                        _msg1.append(f"\n❌ *OUT OF STOCK — {len(_oos_df)} items*")
                        _nm_col = "product_name" if "product_name" in _oos_df.columns else _oos_df.columns[0]
                        for _, _r in _oos_df.iterrows():
                            _nm  = str(_r.get(_nm_col, ""))[:35]
                            _cat = str(_r.get("category",""))
                            _bal = float(_r.get("current_stock", _r.get("balance", 0)) or 0)
                            _msg1.append(f"  ▪ {_nm} ({_cat}) — Bal: {_bal:.0f}")

                        _msg1.append(f"\n⚠️ *LOW STOCK — {len(_low_df)} items*")
                        for _, _r in _low_df.iterrows():
                            _nm  = str(_r.get(_nm_col, ""))[:35]
                            _cat = str(_r.get("category",""))
                            _bal = float(_r.get("current_stock", _r.get("balance", 0)) or 0)
                            _msg1.append(f"  ▪ {_nm} ({_cat}) — Bal: {_bal:.0f}")
                    else:
                        _msg1.append("\nNo stock data available.")

                    _msg1.append("\n_Permaweld AI Dashboard_")
                    _r1 = _wa_send("\n".join(_msg1))

                    # ── MSG 2: Dispatch + Billing ────────────────────────
                    _msg2 = [
                        "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                        "*PERMAWELD PVT. LTD.*",
                        "🚚 Dispatch & Billing Report",
                        f"_{_now}_",
                        "━━━━━━━━━━━━━━━━━━━━━━━━━━",
                    ]

                    # Dispatch summary
                    if not _disp_df.empty:
                        _tot_disp = len(_disp_df)
                        _tot_qty  = float(pd.to_numeric(_disp_df.get("qty", pd.Series(dtype=float)), errors="coerce").sum()) if "qty" in _disp_df.columns else 0
                        _msg2.append(f"\n🚚 *Recent Dispatches: {_tot_disp}*")
                        _msg2.append(f"   Total Qty Shipped: {_tot_qty:,.0f} units")
                        if "product" in _disp_df.columns:
                            _msg2.append("   *Top dispatched items:*")
                            _prod_grp = _disp_df.groupby("product")["qty"].apply(lambda x: pd.to_numeric(x, errors="coerce").sum()).nlargest(5) if "qty" in _disp_df.columns else pd.Series()
                            for _pnm, _pqty in _prod_grp.items():
                                _msg2.append(f"   ▪ {str(_pnm)[:30]} — {_pqty:,.0f} units")
                    else:
                        _msg2.append("\n🚚 *Dispatch:* No dispatch records found.")

                    # Billing / OD
                    if not _bill_df.empty and "od_used" in _bill_df.columns and "od_limit" in _bill_df.columns:
                        _od_lim  = float(_bill_df["od_limit"].sum())
                        _od_used = float(_bill_df["od_used"].sum())
                        _od_free = _od_lim - _od_used
                        _od_pct  = (_od_used / _od_lim * 100) if _od_lim > 0 else 0
                        _msg2.append(f"\n📊 *OD / Billing Status*")
                        _msg2.append(f"   Utilisation: *{_od_pct:.1f}%*")
                        _msg2.append(f"   OD Used:  Rs {_od_used:,.0f}")
                        _msg2.append(f"   OD Limit: Rs {_od_lim:,.0f}")
                        _msg2.append(f"   Available: Rs {_od_free:,.0f}")
                        if _od_pct >= 80:
                            _msg2.append("   ⚠️ *OD limit critically high — review required!*")

                    # Outstanding
                    if not _out_df.empty and "pending_amount" in _out_df.columns:
                        _total = float(_out_df["pending_amount"].sum())
                        _msg2.append(f"\n💳 *Outstanding Dues*")
                        _msg2.append(f"   Total: *Rs {_total:,.0f}*")
                        if "payment_status" in _out_df.columns:
                            _ov_df = _out_df[_out_df["payment_status"] == "overdue"]
                            if not _ov_df.empty:
                                _msg2.append(f"   🚨 Overdue Parties: {len(_ov_df)}")
                                for _, _r in _ov_df.nlargest(5, "pending_amount").iterrows():
                                    _nm = _r.get("customer_name", _r.get("party_name","Unknown"))
                                    _am = float(_r.get("pending_amount", 0))
                                    _msg2.append(f"   ▪ {str(_nm)[:28]}: Rs {_am:,.0f}")

                    _msg2.append("\n━━━━━━━━━━━━━━━━━━━━━━━━━━")
                    _msg2.append("_Permaweld AI Dashboard_")
                    _r2 = _wa_send("\n".join(_msg2))

                    if _r1["success"] and _r2["success"]:
                        st.success("✅ Full report sent via WhatsApp — 2 messages (Stock + Dispatch & Billing)!")
                    elif _r1["success"]:
                        st.warning("✅ Stock report sent. ⚠️ Dispatch/Billing message failed.")
                    else:
                        st.error(f"❌ Failed: {_r1.get('message','')}")
                except Exception as _ae:
                    st.error(f"Error: {_ae}")
    else:
        st.markdown('<div class="alert-amber">⚠️ <b>WhatsApp not configured</b> — Choose a method below to set up.</div>', unsafe_allow_html=True)

    # ── Auto PDF Report Scheduler ─────────────────────────────
    if _wa_cfg["any_configured"]:
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown('<div class="section-header">⏰ Auto PDF Report — Daily WhatsApp Schedule</div>', unsafe_allow_html=True)

        _PDF_TASK   = "PermaweldAutoPDFReport"
        _PDF_SCRIPT = r"C:\Users\rajpu\Desktop\permaweld_ai\run_pdf_report.py"

        def _pdf_task_status():
            try:
                import subprocess
                r = subprocess.run(["schtasks", "/query", "/tn", _PDF_TASK, "/fo", "CSV", "/nh"],
                                   capture_output=True, text=True, timeout=5)
                if r.returncode == 0 and r.stdout.strip():
                    parts = r.stdout.strip().strip('"').split('","')
                    return True, parts[2].strip('"') if len(parts)>2 else "Ready", parts[1].strip('"') if len(parts)>1 else "—"
            except: pass
            return False, "Not Found", "—"

        _pt_exists, _pt_status, _pt_next = _pdf_task_status()

        if _pt_exists:
            st.markdown(f'<div class="alert-green">✅ <b>Auto PDF ACTIVE</b> — PDF + WhatsApp link sent daily | Next: {_pt_next} | Status: {_pt_status}</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-amber">⚠️ Auto PDF not scheduled. Select time and click Setup below.</div>', unsafe_allow_html=True)

        _pc1, _pc2, _pc3, _pc4 = st.columns([1.2, 1, 1, 1])
        _pdf_time = _pc1.selectbox("Send time:", ["07:00 AM","08:00 AM","09:00 AM","10:00 AM","06:00 PM","07:00 PM","08:00 PM"], index=6, key="pdf_sched_time", label_visibility="collapsed")
        _pdf_hr   = {"07:00 AM":"07:00","08:00 AM":"08:00","09:00 AM":"09:00","10:00 AM":"10:00","06:00 PM":"18:00","07:00 PM":"19:00","08:00 PM":"20:00"}.get(_pdf_time,"08:00")

        if _pc2.button("⚙️ Setup Schedule", use_container_width=True, type="primary", key="pdf_sched_setup"):
            try:
                import subprocess
                _PYTHON_EXE = sys.executable
                r = subprocess.run([
                    "schtasks","/create","/tn",_PDF_TASK,
                    "/tr", f'"{_PYTHON_EXE}" "{_PDF_SCRIPT}"',
                    "/sc","daily","/st",_pdf_hr,"/f"
                ], capture_output=True, text=True, timeout=15)
                if r.returncode == 0:
                    st.success(f"✅ Auto PDF scheduled! PDF + WhatsApp link daily at {_pdf_time}.")
                    st.rerun()
                else:
                    st.error(f"Setup failed: {r.stderr}")
            except Exception as _se: st.error(f"Error: {_se}")

        if _pc3.button("🚀 Send Now", use_container_width=True, key="pdf_send_now"):
            with st.spinner("Generating & sending PDF..."):
                try:
                    import subprocess
                    _PYTHON_EXE = sys.executable
                    r = subprocess.run([_PYTHON_EXE, _PDF_SCRIPT], capture_output=True, text=True, timeout=120)
                    if r.returncode == 0:
                        st.success("✅ PDF sent via WhatsApp!")
                    else:
                        st.error(f"Error: {r.stderr[-300:] if r.stderr else 'Unknown'}")
                except Exception as _re: st.error(f"Error: {_re}")

        if _pc4.button("🗑️ Remove Schedule", use_container_width=True, key="pdf_sched_del"):
            try:
                import subprocess
                r = subprocess.run(["schtasks","/delete","/tn",_PDF_TASK,"/f"], capture_output=True, text=True, timeout=10)
                if r.returncode == 0:
                    st.success("✅ Schedule removed.")
                    st.rerun()
            except Exception as _de: st.error(f"Error: {_de}")

    # Setup options
    with st.expander("📋 WhatsApp Setup Instructions", expanded=not _wa_cfg["any_configured"]):
        _opt = st.radio("Choose Method:", [
            "💬 Twilio (Recommended — Most Reliable)",
            "🟢 Green API (Free — 1500 msg/month)",
            "📞 CallMeBot (Free Alternative)"
        ], key="wa_method_sel")

        _env_path = r"C:\Users\rajpu\Desktop\permaweld_ai\.env"

        # ── Twilio ──────────────────────────────────────────
        if "Twilio" in _opt:
            st.markdown("""
**Twilio WhatsApp Setup — 4 Steps:**

**Step 1:** Go to **twilio.com/try-twilio** → Sign Up free (you get $15 free credit)

**Step 2:** After login → Left menu → **Messaging** → **Try it out** → **Send a WhatsApp message**

**Step 3:** Sandbox setup — Send this message from recipient's WhatsApp to **+1 415 523 8886**:
> `join <your-sandbox-keyword>`
*(Twilio will show you the exact keyword on their page)*

**Step 4:** From Twilio Console homepage → Copy **Account SID** and **Auth Token** → paste below
""")
            st.info("💡 Twilio sandbox is free. For production (sending to any number without join), upgrade when ready.")
            with st.form("twilio_form"):
                _tw_sid   = st.text_input("Account SID:", placeholder="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx", key="tw_sid")
                _tw_token = st.text_input("Auth Token:", placeholder="your_auth_token", key="tw_token", type="password")
                _tw_from  = st.text_input("From number:", value="whatsapp:+14155238886", key="tw_from",
                                          help="Sandbox: whatsapp:+14155238886 | Production: your approved number")
                _tw_to    = st.text_input("WhatsApp number to receive alerts (with country code, no + sign):",
                                          placeholder="919876543210", key="tw_to",
                                          help="Example: 919876543210 for +91 98765 43210")
                if st.form_submit_button("💾 Save & Send Test Message", type="primary", use_container_width=True):
                    if _tw_sid and _tw_token and _tw_to:
                        try:
                            import re as _re
                            with open(_env_path, encoding="utf-8") as _ef: _env_txt = _ef.read()
                            _env_txt = _re.sub(r"TWILIO_ACCOUNT_SID=.*",    f"TWILIO_ACCOUNT_SID={_tw_sid.strip()}",    _env_txt)
                            _env_txt = _re.sub(r"TWILIO_AUTH_TOKEN=.*",     f"TWILIO_AUTH_TOKEN={_tw_token.strip()}",   _env_txt)
                            _env_txt = _re.sub(r"TWILIO_WHATSAPP_FROM=.*",  f"TWILIO_WHATSAPP_FROM={_tw_from.strip()}", _env_txt)
                            _env_txt = _re.sub(r"WHATSAPP_TO=.*",           f"WHATSAPP_TO={_tw_to.strip()}",            _env_txt)
                            with open(_env_path, "w", encoding="utf-8") as _ef: _ef.write(_env_txt)
                            st.success("✅ Twilio credentials saved!")
                            # Test immediately
                            import importlib, utils.whatsapp_sender as _wm
                            importlib.reload(_wm)
                            _test = _wm._send_twilio(
                                "✅ Permaweld AI — WhatsApp via Twilio is working! Daily alerts active.",
                                _tw_to.strip()
                            )
                            if _test["success"]:
                                st.success(f"✅ Test message sent! {_test['message']}")
                                st.balloons()
                            else:
                                st.error(f"Saved but test failed: {_test['message']}")
                                st.info("Check: Did you send 'join <keyword>' to the Twilio sandbox number from your WhatsApp?")
                            st.rerun()
                        except Exception as _se: st.error(f"Save error: {_se}")
                    else:
                        st.warning("Please fill Account SID, Auth Token, and recipient number.")

        # ── Green API ────────────────────────────────────────
        elif "Green API" in _opt:
            st.markdown("""
**Green API Setup — 3 Steps:**

**Step 1:** Go to **console.green-api.com** → Sign Up free

**Step 2:** Click **"Create Instance"** → Choose **Developer** (free) → **Connect** → Scan QR code with WhatsApp

**Step 3:** Copy **idInstance** and **apiTokenInstance** from dashboard → paste below
""")
            with st.form("green_api_form"):
                _ga_id    = st.text_input("idInstance:", placeholder="1101234567", key="ga_id")
                _ga_token = st.text_input("apiTokenInstance:", placeholder="abc123...", key="ga_token", type="password")
                _ga_to    = st.text_input("Recipient WhatsApp number (country code, no +):",
                                          placeholder="919876543210", key="ga_to")
                if st.form_submit_button("💾 Save & Activate", type="primary", use_container_width=True):
                    if _ga_id and _ga_token and _ga_to:
                        try:
                            import re as _re
                            with open(_env_path, encoding="utf-8") as _ef: _env_txt = _ef.read()
                            _env_txt = _re.sub(r"GREENAPI_ID=.*",    f"GREENAPI_ID={_ga_id.strip()}",    _env_txt)
                            _env_txt = _re.sub(r"GREENAPI_TOKEN=.*", f"GREENAPI_TOKEN={_ga_token.strip()}", _env_txt)
                            _env_txt = _re.sub(r"WHATSAPP_TO=.*",    f"WHATSAPP_TO={_ga_to.strip()}",    _env_txt)
                            with open(_env_path, "w", encoding="utf-8") as _ef: _ef.write(_env_txt)
                            import importlib, utils.whatsapp_sender as _wm
                            importlib.reload(_wm)
                            _test = _wm._send_green_api("✅ Permaweld AI — Green API WhatsApp working!", _ga_to.strip())
                            if _test["success"]:
                                st.success("✅ Test message sent! Check your WhatsApp.")
                            else:
                                st.error(f"Saved but test failed: {_test['message']}")
                            st.rerun()
                        except Exception as _se: st.error(f"Save error: {_se}")
                    else:
                        st.warning("Please fill all 3 fields.")

        # ── CallMeBot ────────────────────────────────────────
        else:
            st.markdown("""
**CallMeBot Setup:**

**Step 1:** Save **+34 644 39 00 01** in your phone contacts

**Step 2:** Send this EXACT message from the WhatsApp that should receive alerts:
> `I allow callmebot to send me messages`

**Step 3:** Wait 2-3 minutes → You'll receive an API key → Enter below
""")
            with st.form("callmebot_form"):
                _cmb_phone  = st.text_input("WhatsApp number (country code, no +):",
                                             placeholder="919876543210", key="cmb_phone")
                _cmb_apikey = st.text_input("API Key (received via WhatsApp):",
                                             placeholder="1234567", key="cmb_key", type="password")
                if st.form_submit_button("💾 Save & Test", type="primary", use_container_width=True):
                    if _cmb_phone and _cmb_apikey:
                        try:
                            import re as _re
                            with open(_env_path, encoding="utf-8") as _ef: _env_txt = _ef.read()
                            _env_txt = _re.sub(r"WHATSAPP_PHONE=.*",  f"WHATSAPP_PHONE={_cmb_phone.strip()}",  _env_txt)
                            _env_txt = _re.sub(r"WHATSAPP_APIKEY=.*", f"WHATSAPP_APIKEY={_cmb_apikey.strip()}", _env_txt)
                            with open(_env_path, "w", encoding="utf-8") as _ef: _ef.write(_env_txt)
                            from utils.whatsapp_sender import _send_callmebot
                            _test = _send_callmebot("✅ Permaweld AI test via CallMeBot!", _cmb_phone.strip(), _cmb_apikey.strip())
                            if _test["success"]:
                                st.success("✅ Test message sent!")
                            else:
                                st.error(f"Test failed: {_test['message']}")
                            st.rerun()
                        except Exception as _se: st.error(f"Save error: {_se}")
                    else:
                        st.warning("Please fill both fields.")

# ════════════════════════════════════════════════════════════
# AI ANALYSIS — Direct Real Data
# ════════════════════════════════════════════════════════════
def show_ai_analysis(role,df1=None,df2=None,df3=None):
    ph("🤖 AI Analysis","Real data — Sales, Billing, Tender, Stock insights")

    from utils.ai_helper import ask_claude

    # ── Load real data ────────────────────────────────────────
    def get_ai_context():
        sales_reg = _load_register(sheet_name=_get_available_years()[-1])
        billing   = load_billing()

        tender_df = pd.DataFrame()
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            if frames: tender_df = pd.concat(frames, ignore_index=True)
        except: pass

        out_df = pd.DataFrame()
        try:
            from smart_accounts import load_outstanding as _lo
            out_df = _dedup_df(_lo())
        except:
            try:
                from utils.outstanding_loader import load_outstanding
                out_data = load_outstanding()
                out_df = _dedup_df(out_data.get("sheet1", pd.DataFrame()))
            except: pass

        stock_summ = {}
        try:
            from utils.stock_loader import get_stock_summary
            stock_summ = get_stock_summary()
        except: pass

        # Build context string
        ctx = ""

        # Sales summary
        if not sales_reg.empty:
            total_rev = pd.to_numeric(sales_reg.get("gross_total", pd.Series()), errors="coerce").sum()
            total_cl  = sales_reg["client_name"].dropna().nunique() if "client_name" in sales_reg.columns else 0
            top_cl    = "N/A"
            if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
                t = sales_reg.groupby("client_name")["gross_total"].sum()
                if not t.empty: top_cl = str(t.idxmax())
            ctx += f"""
SALES DATA (23-24):
- Total Revenue: Rs {total_rev:,.0f} ({total_rev/100000:.1f}L)
- Total Clients: {total_cl}
- Total Transactions: {len(sales_reg)}
- Top Client: {top_cl}
"""
            if "client_name" in sales_reg.columns and "gross_total" in sales_reg.columns:
                top5 = sales_reg.groupby("client_name")["gross_total"].sum().nlargest(5)
                ctx += "- Top 5 Clients by Revenue:\n"
                for cl, rv in top5.items():
                    ctx += f"  * {cl}: Rs {rv:,.0f}\n"

        # Billing summary
        if not billing.empty:
            total_billed = pd.to_numeric(billing.get("invoice_amount", pd.Series()), errors="coerce").sum()
            total_out    = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum()
            pending      = len(billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]) if "payment_status" in billing.columns else 0
            ctx += f"""
BILLING DATA:
- Total Billed: Rs {total_billed:,.0f} ({total_billed/100000:.1f}L)
- Outstanding: Rs {total_out:,.0f} ({total_out/100000:.1f}L)
- Pending Invoices: {pending}
"""

        # Outstanding summary
        if not out_df.empty:
            total_outstanding = pd.to_numeric(out_df.get("total_outstanding", pd.Series()), errors="coerce").sum()
            critical = len(out_df[out_df["aging_category"].str.contains("Critical", na=False)]) if "aging_category" in out_df.columns else 0
            ctx += f"""
OUTSTANDING AGING:
- Total Outstanding: Rs {total_outstanding:,.0f}
- Critical (360+ days): {critical} clients
"""
            if "client_name" in out_df.columns and "total_outstanding" in out_df.columns:
                top3 = out_df.nlargest(3, "total_outstanding")[["client_name","total_outstanding"]]
                ctx += "- Top Outstanding Clients:\n"
                for _, row in top3.iterrows():
                    ctx += f"  * {row['client_name']}: Rs {row['total_outstanding']:,.0f}\n"

        # Tender summary
        if not tender_df.empty:
            total_tender_val = pd.to_numeric(tender_df.get("tender_value", pd.Series()), errors="coerce").sum()
            po_recv = 0
            if "po_status" in tender_df.columns:
                po_recv = len(tender_df[tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)])
            ctx += f"""
TENDER DATA:
- Total Tenders: {len(tender_df)}
- Total Value: Rs {total_tender_val:,.0f} ({total_tender_val/100000:.1f}L)
- PO Received: {po_recv}
- PO Pending: {len(tender_df) - po_recv}
"""

        # Stock summary
        if stock_summ:
            _oos_v = stock_summ.get("out_of_stock", 0)
            _low_v = stock_summ.get("low_stock", 0)
            oos = _oos_v if isinstance(_oos_v, int) else len(_oos_v) if _oos_v else 0
            low = _low_v if isinstance(_low_v, int) else len(_low_v) if _low_v else 0
            ctx += f"""
STOCK DATA:
- Total Products: {stock_summ.get("total_products", 0)}
- Out of Stock: {oos}
- Low Stock: {low}
"""

        return ctx

    # ── UI ────────────────────────────────────────────────────
    query = st.text_input("💬 Ask anything:", placeholder="e.g. How are sales? / Who are top clients?")

    if role == "md":
        ca,cb,cc,cd = st.columns(4)
        r_all = ca.button("📊 Full Analysis",  key="ai_all", use_container_width=True, type="primary")
        r_d1  = cb.button("📦 Sales",          key="ai_s",   use_container_width=True)
        r_d2  = cc.button("📝 Tender",         key="ai_t",   use_container_width=True)
        r_d3  = cd.button("💳 Accounts",       key="ai_a",   use_container_width=True)
    else:
        r_all = st.button("🔍 Analyze", use_container_width=True, type="primary", key="ai_go")
        r_d1 = r_d2 = r_d3 = False

    if r_all or r_d1 or r_d2 or r_d3 or query:
        with st.spinner("🤖 AI analyzing your business data..."):
            try:
                ctx = get_ai_context()

                if r_d1:
                    focus = "Focus ONLY on Sales data. Analyze revenue trends, top clients, salesperson performance."
                elif r_d2:
                    focus = "Focus ONLY on Tender data. Analyze PO received vs pending, tender values, client-wise status."
                elif r_d3:
                    focus = "Focus ONLY on Billing and Outstanding data. Analyze pending payments, critical outstanding clients."
                else:
                    focus = "Give a complete business health analysis covering Sales, Billing, Outstanding, Tender, and Stock."

                user_q = query if query else focus

                prompt = f"""You are a senior business analyst for Permaweld Pvt Ltd, an industrial products company.

Here is the current business data:
{ctx}

User Question / Analysis Request: {user_q}

Instructions:
- Give specific insights with actual numbers from the data
- Highlight any risks or urgent actions needed
- Keep response clear and actionable
- Use bullet points for clarity
- Response in English (mix Hindi if needed)
- Maximum 300 words
"""
                response = ask_claude(prompt)
                st.markdown(f'<div class="pred-box">{response}</div>', unsafe_allow_html=True)

            except Exception as e:
                st.error(f"Error: {e}")
                st.info("Check: C:\\Users\\rajpu\\Desktop\\permaweld_ai\\utils\\ai_helper.py and ANTHROPIC_API_KEY in .env file")

# ════════════════════════════════════════════════════════════
# AI PREDICTIONS
# ════════════════════════════════════════════════════════════
def show_predictions(df1=None,df2=None,df3=None):
    ph("🔮 AI Predictions","Win probability, cash flow & pricing")

    # Real data load
    sales_reg = _load_register(sheet_name=_get_available_years()[-1])
    billing   = load_billing()
    tender_df = pd.DataFrame()
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if frames: tender_df = pd.concat(frames, ignore_index=True)
    except: pass

    # Client list
    sales_clients  = sorted(sales_reg["client_name"].dropna().unique().tolist()) if "client_name" in sales_reg.columns else []
    tender_clients = sorted(tender_df["client_name"].dropna().unique().tolist()) if not tender_df.empty and "client_name" in tender_df.columns else []
    all_clients    = sorted(list(set(sales_clients + tender_clients))) or ["No clients found"]

    t1,t2,t3 = st.tabs(["🏆 Tender Win","💰 Cash Flow","💡 Best Pricing"])

    with t1:
        st.markdown('<div class="section-header">🏆 Tender Win Probability</div>', unsafe_allow_html=True)
        c1,c2 = st.columns(2)
        with c1:
            cn = st.selectbox("👤 Client", all_clients, key="pc")
            tv = st.number_input("💰 Tender Value (Rs)", min_value=10000, max_value=50000000, value=500000, step=10000)
        with c2:
            pt   = st.text_input("📦 Product/Service", placeholder="OMEGA / TLV / Steam Trap Survey", key="pp")
            comp = st.selectbox("⚔️ Competition", ["low","medium","high"], index=1)
        if cn and cn != "No clients found":
            c1,c2,c3 = st.columns(3)
            cl_tx  = len(sales_reg[sales_reg["client_name"]==cn]) if "client_name" in sales_reg.columns else 0
            cl_rev = pd.to_numeric(sales_reg[sales_reg["client_name"]==cn].get("gross_total", pd.Series()), errors="coerce").sum() if "client_name" in sales_reg.columns else 0
            cl_ten = len(tender_df[tender_df["client_name"]==cn]) if not tender_df.empty and "client_name" in tender_df.columns else 0
            c1.metric("Past Transactions", cl_tx)
            c2.metric("Total Revenue",     fmt_inr(cl_rev))
            c3.metric("Past Tenders",      cl_ten)
        if st.button("🔮 Predict Win Probability", use_container_width=True, type="primary", key="bw"):
            if not pt:
                st.warning("⚠️ Please enter Product/Service!")
            else:
                with st.spinner("🤖 Analyzing..."):
                    try:
                        from agents.prediction_agent import PredictionAgent
                        r = PredictionAgent().predict_tender_win(cn, tv, pt, comp)
                        st.markdown(f'<div class="pred-box">{r["analysis"]}</div>', unsafe_allow_html=True)
                    except Exception as e: st.error(f"Error: {e}")

    with t2:
        st.markdown('<div class="section-header">💰 Cash Flow Prediction</div>', unsafe_allow_html=True)
        total_out   = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum() if not billing.empty else 0
        pending_inv = len(billing[billing["payment_status"].astype(str).str.lower().isin(["pending","Pending"])]) if not billing.empty and "payment_status" in billing.columns else 0
        c1,c2 = st.columns(2)
        c1.metric("⚠️ Total Outstanding", fmt_inr(total_out), delta_color="inverse")
        c2.metric("🚨 Pending Invoices",  pending_inv,                    delta_color="inverse")
        months = st.slider("📅 Predict for months ahead:", 1, 3, 1)
        if st.button("💰 Forecast Cash Flow", use_container_width=True, type="primary", key="bc"):
            with st.spinner("🤖 Forecasting cash flow..."):
                try:
                    from agents.prediction_agent import PredictionAgent
                    r = PredictionAgent().predict_cash_flow(months_ahead=months)
                    st.markdown(f'<div class="pred-box">{r["prediction"]}</div>', unsafe_allow_html=True)
                except Exception as e: st.error(f"Error: {e}")

    with t3:
        st.markdown('<div class="section-header">💡 Best Pricing Strategy</div>', unsafe_allow_html=True)
        c1,c2 = st.columns(2)
        with c1:
            pc2 = st.selectbox("👤 Client", all_clients, key="prc")
            st2 = st.text_input("🔧 Service Type", placeholder="Steam Trap Survey / Air Audit")
        with c2:
            tm = st.slider("🎯 Target Margin %", 10, 50, 30)
            sc = st.text_area("📋 Scope Details", placeholder="Full plant audit, 50 leak points...", height=80)
        if pc2 and pc2 != "No clients found" and not billing.empty and "client_name" in billing.columns:
            cl_bill = billing[billing["client_name"]==pc2]
            if not cl_bill.empty and "payment_status" in cl_bill.columns:
                ps  = cl_bill["payment_status"].value_counts().idxmax()
                clr = {"paid":"🟢","received":"🟢","Received":"🟢","pending":"🔴","Pending":"🔴","partial":"🟡"}.get(ps,"⚪")
                st.caption(f"Payment History: {clr} {ps.upper()}")
        if st.button("💡 Get Best Pricing", use_container_width=True, type="primary", key="bp"):
            if not st2 or not sc:
                st.warning("⚠️ Please enter service type and scope details!")
            else:
                with st.spinner("🤖 Calculating..."):
                    try:
                        from agents.prediction_agent import PredictionAgent
                        r = PredictionAgent().suggest_best_pricing(pc2, st2, sc, float(tm))
                        c1,c2 = st.columns(2)
                        c1.metric("Avg Margin", r["avg_margin"])
                        c2.metric("Target",     r["target_margin"])
                        st.markdown(f'<div class="pred-box">{r["suggestion"]}</div>', unsafe_allow_html=True)
                    except Exception as e: st.error(f"Error: {e}")

# ════════════════════════════════════════════════════════════
# GMAIL INTELLIGENCE — Multi Account Version
# ════════════════════════════════════════════════════════════
def show_gmail():
    ph("📧 Gmail Intelligence","Role-based multi-account email management")

    from agents.gmail_agent import GmailAccount, CATEGORIES, is_authenticated, ACCOUNT_LABELS, MD_VISIBLE_ACCOUNTS
    role = st.session_state.role

    # ── Setup: Connect Account ────────────────────────────────
    st.markdown('<div class="section-header">🔗 Gmail Account Setup</div>', unsafe_allow_html=True)

    # Show all accounts for MD
    if role == "md":
        accounts_to_show = MD_VISIBLE_ACCOUNTS
    else:
        accounts_to_show = [role]

    # Account connection status
    cols = st.columns(len(accounts_to_show))
    for i, acc_role in enumerate(accounts_to_show):
        with cols[i]:
            label      = ACCOUNT_LABELS.get(acc_role, acc_role)
            is_conn    = is_authenticated(acc_role)
            status_clr = "alert-green" if is_conn else "alert-red"
            status_txt = "✅ Connected" if is_conn else "❌ Not Connected"
            st.markdown(f'<div class="{status_clr}"><b>{label}</b><br>{status_txt}</div>', unsafe_allow_html=True)
            if not is_conn:
                if st.button(f"🔗 Connect {label}", key=f"conn_{acc_role}", use_container_width=True, type="primary"):
                    with st.spinner(f"Connecting {label}..."):
                        try:
                            GmailAccount(acc_role)
                            st.success(f"✅ {label} connected!"); st.rerun()
                        except Exception as e:
                            st.error(f"❌ Error: {e}")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Active account selector (MD sees all accounts) ────────
    connected_accounts = [r for r in accounts_to_show if is_authenticated(r)]
    if not connected_accounts:
        st.warning("⚠️ No Gmail account connected! Click 'Connect' button above.")
        return

    if role == "md":
        sel_options = {ACCOUNT_LABELS[r]: r for r in connected_accounts}
        sel_options["👁️ All Accounts"] = "all"
        sel_label = st.selectbox("📧 Select account to view:",
                                  list(sel_options.keys()), key="gmail_acc_sel")
        selected_acc = sel_options[sel_label]
    else:
        selected_acc = role
        st.markdown(f'<div class="alert-green">📧 {ACCOUNT_LABELS.get(role,role)} — Your Inbox</div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Show ALL accounts (MD only) ───────────────────────────
    if selected_acc == "all":
        st.markdown('<div class="section-header">👁️ All Accounts — Summary</div>', unsafe_allow_html=True)

        # Stats for all accounts
        stat_cols = st.columns(len(connected_accounts))
        for i, acc_role in enumerate(connected_accounts):
            with stat_cols[i]:
                try:
                    acc   = GmailAccount(acc_role)
                    stats = acc.get_stats()
                    label = ACCOUNT_LABELS.get(acc_role, acc_role)
                    st.metric(f"{label}", stats.get("unread_count",0), "unread")
                    st.caption(stats.get("email","")[:25])
                except: pass

        st.markdown("<br>", unsafe_allow_html=True)

        # Fetch all emails
        max_e = st.slider("Emails per account:", 1, 10, 3, key="all_max")
        if st.button("📥 Fetch All Accounts", use_container_width=True, type="primary", key="fetch_all"):
            all_emails = []
            for acc_role in connected_accounts:
                with st.spinner(f"Fetching {ACCOUNT_LABELS.get(acc_role,acc_role)}..."):
                    try:
                        acc    = GmailAccount(acc_role)
                        emails = acc.get_emails(max_results=max_e, unread_only=True)
                        all_emails.extend(emails)
                    except Exception as e:
                        st.error(f"{acc_role}: {e}")

            st.session_state["all_emails"] = all_emails

        if "all_emails" in st.session_state and st.session_state["all_emails"]:
            emails = st.session_state["all_emails"]
            st.success(f"📬 {len(emails)} total unread emails across all accounts")

            # Group by account
            from collections import defaultdict
            by_account = defaultdict(list)
            for e in emails:
                by_account[e['account_role']].append(e)

            for acc_role, acc_emails in by_account.items():
                label = ACCOUNT_LABELS.get(acc_role, acc_role)
                st.markdown(f'<div class="section-header">{label} — {len(acc_emails)} unread</div>', unsafe_allow_html=True)
                _render_email_list(acc_emails, acc_role, key_prefix=f"all_{acc_role}")

        return

    # ── Single Account View ───────────────────────────────────
    try:
        acc   = GmailAccount(selected_acc)
        stats = acc.get_stats()
    except Exception as e:
        st.error(f"❌ Account connect error: {e}"); return

    # Stats
    c1,c2,c3 = st.columns(3)
    c1.metric("📧 Email",         stats.get("email","")[:30])
    c2.metric("📬 Unread",        stats.get("unread_count",0),
              delta_color="inverse" if stats.get("unread_count",0)>0 else "normal")
    c3.metric("📨 Total Messages",stats.get("total_messages",0))
    st.markdown("<br>", unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs(["📬 Inbox", "🔍 Search", "✍️ Compose"])

    # ════ TAB 1: INBOX ════════════════════════════════════════
    with tab1:
        c1,c2,c3 = st.columns([2,2,1])
        max_e     = c1.slider("Emails:", 1, 15, 5, key=f"max_{selected_acc}")
        show_type = c2.selectbox("Show:", ["Unread Only","All Emails"], key=f"type_{selected_acc}")
        fetch_btn = c3.button("📥 Fetch", use_container_width=True, type="primary", key=f"fetch_{selected_acc}")

        if fetch_btn:
            with st.spinner("📥 Fetching..."):
                unread_only = show_type == "Unread Only"
                emails      = acc.get_emails(max_results=max_e, unread_only=unread_only)
                st.session_state[f"emails_{selected_acc}"] = emails

        if f"emails_{selected_acc}" in st.session_state:
            emails = st.session_state[f"emails_{selected_acc}"]
            if not emails:
                st.markdown('<div class="alert-green">✅ No unread emails!</div>', unsafe_allow_html=True)
            else:
                st.success(f"📬 {len(emails)} email(s)")
                _render_email_list(emails, selected_acc, acc=acc, key_prefix=f"inbox_{selected_acc}")

    # ════ TAB 2: SEARCH ═══════════════════════════════════════
    with tab2:
        st.markdown('<div class="section-header">🔍 Search Emails</div>', unsafe_allow_html=True)
        c1,c2 = st.columns([3,1])
        sq    = c1.text_input("Search:", placeholder="payment / tender ONGC / overdue...", key=f"sq_{selected_acc}")
        sb    = c2.button("🔍 Search", use_container_width=True, type="primary", key=f"srch_{selected_acc}")

        # Quick search
        st.markdown("**Quick:**")
        qc1,qc2,qc3,qc4 = st.columns(4)
        if qc1.button("💰 Payments",   key=f"qs1_{selected_acc}", use_container_width=True):
            sq = "payment invoice outstanding"; sb = True
        if qc2.button("📝 Tenders",    key=f"qs2_{selected_acc}", use_container_width=True):
            sq = "tender quotation RFQ"; sb = True
        if qc3.button("🚨 Complaints", key=f"qs3_{selected_acc}", use_container_width=True):
            sq = "complaint issue problem"; sb = True
        if qc4.button("📦 Orders",     key=f"qs4_{selected_acc}", use_container_width=True):
            sq = "order PO purchase"; sb = True

        if sb and sq:
            with st.spinner(f"Searching '{sq}'..."):
                results = acc.search_emails(sq, max_results=8)
            if not results:
                st.info("No emails found.")
            else:
                st.success(f"Found {len(results)} email(s)")
                _render_email_list(results, selected_acc, acc=acc, key_prefix=f"search_{selected_acc}")

    # ════ TAB 3: COMPOSE ══════════════════════════════════════
    with tab3:
        st.markdown('<div class="section-header">✍️ Compose New Email</div>', unsafe_allow_html=True)
        c1,c2   = st.columns(2)
        to_addr = c1.text_input("To:", placeholder="client@company.com", key=f"cto_{selected_acc}")
        subject = c2.text_input("Subject:", placeholder="Subject line...", key=f"csub_{selected_acc}")
        purpose = st.text_area("What do you want to say?",
                               placeholder="e.g. Payment of Rs 50,000 is pending since March, request payment.",
                               height=80, key=f"cpurp_{selected_acc}")
        tone_c  = st.selectbox("Tone:", ["professional","friendly","urgent","apologetic"],
                                key=f"ctone_{selected_acc}")

        if st.button("🤖 Generate Email", use_container_width=True, type="primary", key=f"cgen_{selected_acc}"):
            if not purpose:
                st.warning("⚠️ Please enter what you want to say!")
            else:
                with st.spinner("🤖 Drafting email..."):
                    label = ACCOUNT_LABELS.get(selected_acc, selected_acc)
                    prompt = f"""You are Permaweld's professional email writer.
Company: Permaweld Pvt Ltd — 36 years industrial energy solutions.
Sender: {label}
To: {to_addr}
Subject: {subject}
Purpose: {purpose}
Tone: {tone_c}
Write complete professional email with greeting, message, and sign off as Permaweld {label.split()[-1]} Team."""
                    drafted = ask_claude(prompt)
                    st.session_state[f"composed_{selected_acc}"] = drafted

        if f"composed_{selected_acc}" in st.session_state:
            composed = st.text_area("📝 Edit before sending:",
                                    value=st.session_state[f"composed_{selected_acc}"],
                                    height=300, key=f"cedit_{selected_acc}")
            sc1,sc2 = st.columns(2)
            if sc1.button("📤 Confirm & Send", use_container_width=True, type="primary", key=f"csend_{selected_acc}"):
                if not to_addr or not subject:
                    st.warning("⚠️ To and Subject are required!")
                else:
                    st.session_state[f"compose_confirm_{selected_acc}"] = True

            if st.session_state.get(f"compose_confirm_{selected_acc}"):
                st.markdown(f'<div class="alert-amber">⚠️ <b>Confirm Send?</b><br>To: <b>{to_addr}</b><br>Subject: <b>{subject}</b></div>', unsafe_allow_html=True)
                ca,cb = st.columns(2)
                if ca.button("✅ Yes, Send Now!", key=f"cyes_{selected_acc}", use_container_width=True, type="primary"):
                    if acc.send_new_email(to_addr, subject, composed):
                        st.success(f"✅ Email sent to {to_addr}!")
                        del st.session_state[f"compose_confirm_{selected_acc}"]
                        del st.session_state[f"composed_{selected_acc}"]
                        st.rerun()
                    else:
                        st.error("❌ Send failed!")
                if cb.button("❌ Cancel, Edit", key=f"cno_{selected_acc}", use_container_width=True):
                    del st.session_state[f"compose_confirm_{selected_acc}"]
                    st.rerun()

            if sc2.button("🗑️ Clear", use_container_width=True, key=f"cclr_{selected_acc}"):
                del st.session_state[f"composed_{selected_acc}"]
                st.rerun()


def _render_email_list(emails, role, acc=None, key_prefix=""):
    """Helper: render email list with reply functionality"""
    from agents.gmail_agent import GmailAccount, CATEGORIES

    for i, email in enumerate(emails, 1):
        cat_info  = email.get("category_info", {})
        category  = cat_info.get("category", "general")
        priority  = cat_info.get("priority", "normal")
        sentiment = cat_info.get("sentiment", "neutral")
        key_pts   = cat_info.get("key_points", [])
        next_act  = cat_info.get("suggested_action", "")
        action    = cat_info.get("action_required", False)
        cat_meta  = CATEGORIES.get(category, CATEGORIES["general"])
        is_unread = email.get("is_unread", True)

        priority_badge = {"urgent":"🔴 URGENT","normal":"🟡 Normal","low":"🟢 Low"}.get(priority,"🟡")
        sentiment_icon = {"positive":"😊","neutral":"😐","negative":"😟"}.get(sentiment,"😐")
        unread_badge   = "🔵 " if is_unread else ""
        acc_badge      = f"[{email.get('account_label','')}] " if email.get('account_label') else ""

        with st.expander(f"{unread_badge}{cat_meta['icon']} {acc_badge}{i}. {email['subject'][:55]} — {priority_badge}", expanded=(i==1)):
            c1,c2,c3,c4 = st.columns(4)
            c1.markdown(f"**From:** {email['from'][:35]}")
            c2.markdown(f"**Date:** {email.get('date','')[:20]}")
            c3.markdown(f"**Category:** {cat_meta['icon']} {cat_meta['label']}")
            c4.markdown(f"**Sentiment:** {sentiment_icon} {sentiment.title()}")

            if key_pts:
                st.markdown("**📌 Key Points:**")
                for pt in key_pts: st.markdown(f"• {pt}")
            if next_act:
                cls  = "alert-red" if action else "alert-amber"
                icon = "⚡" if action else "💡"
                st.markdown(f'<div class="{cls}">{icon} <b>Action:</b> {next_act}</div>', unsafe_allow_html=True)

            with st.expander("📖 Full Email"):
                st.text_area("", value=email['body'], height=150, key=f"{key_prefix}_body_{i}", disabled=True)

            st.markdown("**🤖 Generate Reply:**")
            rc1,rc2,rc3 = st.columns(3)
            tone    = rc1.selectbox("Tone:", ["professional","friendly","urgent","apologetic"], key=f"{key_prefix}_tone_{i}")
            extra   = rc2.text_input("Extra context:", placeholder="e.g. Payment received / Stock available", key=f"{key_prefix}_ctx_{i}")

            if rc3.button("✍️ Generate", key=f"{key_prefix}_gen_{i}", use_container_width=True, type="primary"):
                with st.spinner("🤖 Generating..."):
                    email_acc = acc or GmailAccount(email.get('account_role', role))
                    reply = email_acc.generate_reply(email, tone, extra)
                    st.session_state[f"{key_prefix}_reply_{i}"] = reply

            if f"{key_prefix}_reply_{i}" in st.session_state:
                reply_text = st.text_area("📝 Edit reply:",
                                          value=st.session_state[f"{key_prefix}_reply_{i}"],
                                          height=250, key=f"{key_prefix}_edit_{i}")
                sc1,sc2,sc3 = st.columns(3)

                if sc1.button("📤 Confirm & Send", key=f"{key_prefix}_send_{i}", use_container_width=True, type="primary"):
                    st.session_state[f"{key_prefix}_confirm_{i}"] = True

                if st.session_state.get(f"{key_prefix}_confirm_{i}"):
                    import re as _re
                    m = _re.search(r'<(.+?)>', email['from'])
                    to_addr = m.group(1) if m else email['from']
                    st.markdown(f'<div class="alert-amber">⚠️ <b>Confirm Send?</b><br>To: <b>{to_addr}</b><br>Subject: <b>Re: {email["subject"][:40]}</b></div>', unsafe_allow_html=True)
                    ca,cb = st.columns(2)
                    if ca.button("✅ Yes, Send Now!", key=f"{key_prefix}_yes_{i}", use_container_width=True, type="primary"):
                        with st.spinner("Sending..."):
                            email_acc = acc or GmailAccount(email.get('account_role', role))
                            sent = email_acc.send_reply(email['id'], email['thread_id'], to_addr, email['subject'], reply_text)
                            if sent:
                                st.success("✅ Reply sent successfully!")
                                for k in [f"{key_prefix}_confirm_{i}", f"{key_prefix}_reply_{i}"]:
                                    if k in st.session_state: del st.session_state[k]
                                st.rerun()
                            else:
                                st.error("❌ Send failed!")
                    if cb.button("✏️ Edit", key=f"{key_prefix}_no_{i}", use_container_width=True):
                        del st.session_state[f"{key_prefix}_confirm_{i}"]
                        st.rerun()

                if sc2.button("✅ Mark Read", key=f"{key_prefix}_read_{i}", use_container_width=True):
                    email_acc = acc or GmailAccount(email.get('account_role', role))
                    if email_acc.mark_as_read(email['id']): st.success("✅ Marked as read!")
                sc3.info("📋 Copy text above")

# ════════════════════════════════════════════════════════════
# FINANCE
# ════════════════════════════════════════════════════════════
def show_finance(df1,df2,df3):
    ph("💹 Financial Dashboard","P&L, Balance Sheet, Cash Flow, GST & Salary")
    try:
        from agents.financial_agent import FinancialAgent
        agent=FinancialAgent()
    except Exception as e:
        st.error(f"Financial Agent error: {e}"); return
    tab1,tab2,tab3,tab4,tab5,tab6=st.tabs(["📊 P&L","📋 Balance Sheet","💸 Cash Flow","🧾 GST","👥 Salary","🤖 AI Insights"])
    with tab1:
        try:
            pl=agent.get_pl_statement()
            c1,c2,c3,c4=st.columns(4)
            c1.metric("💰 Revenue",fmt_inr(pl['revenue']))
            c2.metric("📉 COGS",fmt_inr(pl['cogs']),delta_color="inverse")
            c3.metric("✅ Gross Profit",fmt_inr(pl['gross_profit']),f"{pl['gross_margin']:.1f}%")
            c4.metric("📈 EBITDA",fmt_inr(pl['ebitda']),f"{pl['ebitda_margin']:.1f}%")
        except Exception as e: st.error(f"P&L Error: {e}")
    with tab2:
        try:
            bs=agent.get_balance_sheet()
            c1,c2=st.columns(2)
            with c1:
                st.metric("📥 Receivable",fmt_inr(bs['accounts_receivable']))
                st.metric("🏦 Bank Balance",fmt_inr(bs['bank_balance']))
                st.metric("📦 Inventory",fmt_inr(bs['inventory_value']))
            with c2:
                st.metric("💸 Payables",fmt_inr(bs['total_payables']),delta_color="inverse")
                st.metric("🏦 OD Used",fmt_inr(bs['od_liability']),delta_color="inverse")
                nw_cls="alert-green" if bs["net_worth"]>0 else "alert-red"
                st.markdown(f'<div class="{nw_cls}"><b>NET WORTH: Rs {bs["net_worth"]/100000:.1f}L</b></div>',unsafe_allow_html=True)
        except Exception as e: st.error(f"Balance Sheet Error: {e}")
    with tab3:
        try:
            cf=agent.get_cash_flow()
            c1,c2,c3,c4=st.columns(4)
            c1.metric("✅ Collected",fmt_inr(cf['cash_collected']))
            c2.metric("📤 Outflow",fmt_inr(cf['total_outflow']),delta_color="inverse")
            c3.metric("💹 Net",fmt_inr(cf['net_operating']),delta_color="normal" if cf["net_operating"]>0 else "inverse")
            c4.metric("🏦 Balance",fmt_inr(cf['bank_balance']))
        except Exception as e: st.error(f"Cash Flow Error: {e}")
    with tab4:
        try:
            gst=agent.get_gst_report()
            c1,c2,c3=st.columns(3)
            c1.metric("📤 Output GST",fmt_inr(gst['gst_on_sales'], exact=True))
            c2.metric("📥 Input Credit",fmt_inr(gst['gst_input_credit'], exact=True))
            c3.metric("💸 Net Payable",fmt_inr(gst['net_gst_payable'], exact=True),delta_color="inverse")
        except Exception as e: st.error(f"GST Error: {e}")
    with tab5:
        try:
            sal=agent.get_salary_expense_report()
            c1,c2,c3=st.columns(3)
            c1.metric("👥 Salary",fmt_inr(sal['total_salary']),delta_color="inverse")
            c2.metric("💼 Expenses",fmt_inr(sal['total_expenses']),delta_color="inverse")
            c3.metric("💸 Total OpEx",fmt_inr(sal['total_opex']),delta_color="inverse")
        except Exception as e: st.error(f"Salary Error: {e}")
    with tab6:
        query=st.text_input("💬 Ask the CFO AI:",placeholder="e.g. What is the cash flow risk?")
        if st.button("🤖 Get AI Insights",use_container_width=True,type="primary"):
            with st.spinner("Analyzing..."):
                try:
                    result=agent.get_ai_insights(query)
                    st.markdown(f'<div class="pred-box">{result}</div>',unsafe_allow_html=True)
                except Exception as e: st.error(f"Error: {e}")

# ════════════════════════════════════════════════════════════
# PDF
# ════════════════════════════════════════════════════════════
# ════════════════════════════════════════════════════════════
# USER MANAGEMENT — MD Only
# ════════════════════════════════════════════════════════════
# ════════════════════════════════════════════════════════════
# GLOBAL SEARCH
# ════════════════════════════════════════════════════════════
def _gs_build_context(query: str) -> tuple:
    """Gather ALL business data and return (context_str, results_dict)."""
    import pandas as pd, json, os
    ctx_parts = []
    results = {}

    # ── Sales ──────────────────────────────────────────────
    try:
        reg = _load_register(sheet_name=_get_available_years()[-1])
        if not reg.empty:
            if "gross_total" in reg.columns:
                total_rev = reg["gross_total"].sum()
                ctx_parts.append(f"SALES (current year): Total revenue Rs {total_rev:,.0f}")
                if "client_name" in reg.columns:
                    top = reg.groupby("client_name")["gross_total"].sum().nlargest(5)
                    ctx_parts.append("Top 5 clients by revenue: " + "; ".join(f"{n}: Rs {v:,.0f}" for n, v in top.items()))
            mask = pd.Series([False]*len(reg), index=reg.index)
            for col in ["client_name","product","narration","voucher_no"]:
                if col in reg.columns:
                    mask |= reg[col].astype(str).str.contains(query, case=False, na=False)
            if any(c.isdigit() for c in query):
                if "gross_total" in reg.columns:
                    mask |= reg["gross_total"].astype(str).str.contains(query, na=False)
            sales_res = reg[mask]
            if not sales_res.empty:
                results["sales"] = sales_res
                sample = sales_res.head(10)
                rows = []
                for _, r in sample.iterrows():
                    rows.append(f"  - {r.get('client_name','?')} | {r.get('product','?')} | Rs {r.get('gross_total',0):,.0f} | {r.get('date','')}")
                ctx_parts.append(f"SALES matching '{query}' ({len(sales_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Sales data: unavailable ({e})")

    # ── Billing / Outstanding ──────────────────────────────
    try:
        billing = load_billing()
        if not billing.empty:
            if "outstanding_amount" in billing.columns:
                total_out = billing["outstanding_amount"].sum()
                ctx_parts.append(f"BILLING: Total outstanding Rs {total_out:,.0f}")
                if "payment_status" in billing.columns:
                    overdue = billing[billing["payment_status"].astype(str).str.contains("overdue|pending|unpaid", case=False, na=False)]
                    if not overdue.empty:
                        ctx_parts.append(f"Overdue invoices: {len(overdue)} | Rs {overdue['outstanding_amount'].sum():,.0f}")
            mask = pd.Series([False]*len(billing), index=billing.index)
            for col in ["client_name","invoice_no","payment_status","product","centre","month"]:
                if col in billing.columns:
                    mask |= billing[col].astype(str).str.contains(query, case=False, na=False)
            if any(c.isdigit() for c in query):
                for col in ["invoice_amount","outstanding_amount"]:
                    if col in billing.columns:
                        mask |= billing[col].astype(str).str.contains(query, na=False)
            bill_res = billing[mask]
            if not bill_res.empty:
                results["billing"] = bill_res
                sample = bill_res.head(10)
                rows = []
                for _, r in sample.iterrows():
                    rows.append(f"  - {r.get('client_name','?')} | Inv: {r.get('invoice_no','?')} | Rs {r.get('outstanding_amount',0):,.0f} | {r.get('payment_status','?')}")
                ctx_parts.append(f"BILLING matching '{query}' ({len(bill_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Billing data: unavailable ({e})")

    # ── Tender ────────────────────────────────────────────
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if frames:
            tender_all = pd.concat(frames, ignore_index=True)
            if "tender_value" in tender_all.columns:
                ctx_parts.append(f"TENDER: {len(tender_all)} total tenders | Value Rs {tender_all['tender_value'].sum():,.0f}")
            if "po_status" in tender_all.columns:
                won = tender_all[tender_all["po_status"].astype(str).str.contains("received|won|order", case=False, na=False)]
                ctx_parts.append(f"PO Received: {len(won)}")
            mask = pd.Series([False]*len(tender_all), index=tender_all.index)
            for col in ["client_name","product","po_status","po_number","details","employee"]:
                if col in tender_all.columns:
                    mask |= tender_all[col].astype(str).str.contains(query, case=False, na=False)
            tend_res = tender_all[mask]
            if not tend_res.empty:
                results["tender"] = tend_res
                sample = tend_res.head(10)
                rows = []
                for _, r in sample.iterrows():
                    rows.append(f"  - {r.get('client_name','?')} | {r.get('product','?')} | Rs {r.get('tender_value',0):,.0f} | {r.get('po_status','?')}")
                ctx_parts.append(f"TENDER matching '{query}' ({len(tend_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Tender data: unavailable ({e})")

    # ── Stock ─────────────────────────────────────────────
    try:
        from utils.stock_loader import get_combined_stock_df
        stock_all = get_combined_stock_df()
        if not stock_all.empty:
            bal_col = next((c for c in ["balance","bal","qty","closing"] if c in stock_all.columns), None)
            if bal_col:
                ctx_parts.append(f"STOCK: {len(stock_all)} products | Total balance {stock_all[bal_col].sum():,.0f} units")
                low = stock_all[stock_all[bal_col] <= 0]
                if not low.empty:
                    ctx_parts.append(f"Out of stock: {len(low)} products")
            mask = pd.Series([False]*len(stock_all), index=stock_all.index)
            for col in ["product","category","pack","grade"]:
                if col in stock_all.columns:
                    mask |= stock_all[col].astype(str).str.contains(query, case=False, na=False)
            stk_res = stock_all[mask]
            if not stk_res.empty:
                results["stock"] = stk_res
                sample = stk_res.head(10)
                rows = []
                for _, r in sample.iterrows():
                    bal = r.get("balance", r.get("bal", r.get("qty", "?")))
                    rows.append(f"  - {r.get('product','?')} | {r.get('category','?')} | Balance: {bal}")
                ctx_parts.append(f"STOCK matching '{query}' ({len(stk_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Stock data: unavailable ({e})")

    # ── Quotations ────────────────────────────────────────
    try:
        QUOTE_LOG = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations\quote_log.json"
        if os.path.exists(QUOTE_LOG):
            with open(QUOTE_LOG, "r", encoding='utf-8') as f:
                quotes = json.load(f)
            ctx_parts.append(f"QUOTATIONS: {len(quotes)} total quotes")
            matched_q = [q for q in quotes if
                query.lower() in str(q.get("client_name","")).lower() or
                query.lower() in str(q.get("client","")).lower() or
                query.lower() in str(q.get("quote_no","")).lower() or
                query.lower() in str(q.get("grand_total","")).lower()]
            if matched_q:
                rows = []
                for q in matched_q[:8]:
                    rows.append(f"  - {q.get('quote_no','?')} | {q.get('client_name',q.get('client','?'))} | Rs {q.get('grand_total',0):,.0f} | {q.get('date','')[:10]}")
                ctx_parts.append(f"QUOTATIONS matching '{query}':\n" + "\n".join(rows))
                results["quotations"] = matched_q
    except Exception as e:
        ctx_parts.append(f"Quotations: unavailable ({e})")

    return "\n\n".join(ctx_parts), results


def _gs_ask_claude(query: str, context: str, chat_history: list = None) -> str:
    """Ask Claude with full business context + conversation history."""
    try:
        from utils.ai_helper import ask_claude
        system_prompt = """You are Permaweld's intelligent business assistant — 36-year-old industrial energy solutions company in Karnataka, India.
You have access to real business data: Sales, Billing, Tender, Stock, Quotations.

Answer rules:
- Give DETAILED, ACCURATE answers using the data provided
- Use specific numbers, client names, amounts from the data
- Format with markdown: use **bold** for key figures, bullet points for lists
- For financial queries: show exact rupee amounts
- For stock queries: show product details, balances
- Be conversational and precise — like a smart business advisor
- If data not found for query, say so clearly
- Remember previous questions in the conversation for context
- Maximum 4-5 paragraphs or bullet points — comprehensive but concise
- When asked to calculate — calculate exactly from the data"""

        # Build conversation context from history
        conv_context = ""
        if chat_history:
            prev = chat_history[-6:]  # last 3 exchanges
            conv_context = "\n\nConversation so far:\n"
            for m in prev:
                role = "User" if m["role"] == "user" else "Assistant"
                conv_context += f"{role}: {m['text'][:200]}\n"

        prompt = f"""Business data context:
{context}
{conv_context}
Current question: {query}

Give a comprehensive, helpful answer based on the data above."""

        return ask_claude(prompt, system=system_prompt)
    except Exception as e:
        return f"AI Error: {str(e)}"


def show_global_search():
    ph("🤖 AI Business Assistant", "Ask anything — voice or text — instant intelligent answers from your data")

    st.markdown("""<style>
    .chat-user {
        background: #e8f5e9; border-radius: 16px 16px 4px 16px;
        padding: 10px 16px; margin: 6px 0 6px 80px;
        font-size: 14px; color: #1b5e20; border: 1px solid #c8e6c9;
    }
    .chat-user::before { content: "You"; font-weight:700; display:block; font-size:11px; color:#388e3c; margin-bottom:3px; }
    .chat-ai {
        background: linear-gradient(135deg,#f8f9ff,#eef2ff);
        border-radius: 16px 16px 16px 4px;
        padding: 12px 16px; margin: 6px 80px 6px 0;
        font-size: 14px; color: #1e1e2e; border: 1.5px solid #c7d2fe;
    }
    .chat-ai::before { content: "AI Assistant"; font-weight:700; display:block; font-size:11px; color:#6366f1; margin-bottom:3px; }
    .voice-badge { background:#dc2626; color:white; border-radius:20px; padding:3px 12px; font-size:12px; font-weight:700; }
    </style>""", unsafe_allow_html=True)

    # Top controls
    tc1, tc2, tc3, tc4 = st.columns([4, 1.3, 1.3, 0.8])
    voice_mode = tc2.toggle("🎤 Voice Mode", key="gs_voice_mode",
                            value=st.session_state.get("_gs_voice_mode_val", False))
    st.session_state["_gs_voice_mode_val"] = voice_mode
    voice_sel = tc3.selectbox("", ["Female (Neerja)", "Male (Prabhat)"],
                              key="gs_voice_sel", label_visibility="collapsed")
    if tc4.button("🗑️ Clear", use_container_width=True, key="gs_clear"):
        for k in ["_gs_chat","_gs_last_query","_gs_last_answer","_gs_last_results","_gs_pending_audio","global_search_input"]:
            st.session_state.pop(k, None)
        st.rerun()
    if voice_mode:
        tc1.markdown('<span class="voice-badge">🔴 VOICE MODE ON — speak your question</span>', unsafe_allow_html=True)

    # Chat history
    chat = st.session_state.get("_gs_chat", [])
    if chat:
        for msg in chat[-16:]:
            if msg["role"] == "user":
                st.markdown(f'<div class="chat-user">{msg["text"]}</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="chat-ai">{msg["text"].replace(chr(10), "<br>")}</div>', unsafe_allow_html=True)
        st.markdown("")

    # Play pending audio from previous voice rerun
    if "_gs_pending_audio" in st.session_state:
        _aud = st.session_state.pop("_gs_pending_audio")
        if _aud:
            st.audio(_aud, format="audio/mp3", autoplay=True)

    # Voice pending inject
    _auto_speak = False
    if st.session_state.get("_gs_voice_pending"):
        st.session_state["global_search_input"] = st.session_state.pop("_gs_voice_pending")
        _auto_speak = True

    # Input bar
    ic1, ic2 = st.columns([6, 1])
    query = ic1.text_input("Ask:", placeholder="What is total outstanding? / OMEGA 46 stock? / Revenue this month?",
                           key="global_search_input", label_visibility="collapsed")
    voice_btn = ic2.button("🎤 Mic", use_container_width=True, key="gs_voice",
                           type="primary" if voice_mode else "secondary")

    # Quick chips only when chat is empty
    if not chat and not query:
        st.markdown("**Quick questions:**")
        qc1, qc2, qc3, qc4, qc5 = st.columns(5)
        if qc1.button("💰 Outstanding",  use_container_width=True, key="qs_out"):
            query = "Total outstanding amount and which clients have pending payments"
        if qc2.button("📦 Stock status", use_container_width=True, key="qs_stk"):
            query = "Current stock status and low stock products"
        if qc3.button("📈 Revenue",      use_container_width=True, key="qs_rev"):
            query = "Total revenue this year and top clients"
        if qc4.button("📝 Tender",       use_container_width=True, key="qs_tend"):
            query = "Tender win rate and PO received status"
        if qc5.button("📋 Quotations",   use_container_width=True, key="qs_quo"):
            query = "Recent quotations and their total value"
        st.markdown('<div class="alert-green">Ask anything — client outstanding, stock balance, revenue, tenders, quotations — all business data available here.</div>', unsafe_allow_html=True)

    # Voice recording
    if voice_btn:
        _vbox = st.empty()
        _vbox.info("🎤 Calibrating microphone... (1 second)")
        try:
            from voice_assistant import speech_to_text
            _vbox.warning("🔴 Recording — Speak your question clearly...")
            _heard = speech_to_text(7)
            if _heard:
                _vbox.success(f"Heard: **{_heard}**")
                st.session_state["_gs_voice_pending"] = _heard
                st.rerun()
            else:
                _vbox.error("Nothing heard — speak clearly near the mic and try again.")
        except Exception as _ve:
            _vbox.error(f"Voice error: {_ve}")

    # Process query
    if query and query.strip() and query != st.session_state.get("_gs_last_query", ""):
        with st.spinner("Thinking..."):
            _context, _results = _gs_build_context(query)
            _answer = _gs_ask_claude(query, _context, chat_history=chat)

        chat.append({"role": "user",      "text": query})
        chat.append({"role": "assistant", "text": _answer})
        st.session_state["_gs_chat"]         = chat[-40:]
        st.session_state["_gs_last_query"]   = query
        st.session_state["_gs_last_answer"]  = _answer
        st.session_state["_gs_last_results"] = _results

        # Auto-speak if voice mode ON or came from voice
        if voice_mode or _auto_speak:
            try:
                from voice_assistant import tts_indian_bytes, INDIAN_VOICE_FEMALE, INDIAN_VOICE_MALE
                import re as _re
                _clean = _re.sub(r'\*\*(.+?)\*\*', r'\1', _answer)
                _clean = _re.sub(r'\*(.+?)\*',     r'\1', _clean)
                _clean = _re.sub(r'#{1,3}\s',       '',   _clean)
                _clean = _re.sub(r'[-•]\s',          '',   _clean)
                _clean = _clean[:700].strip()
                _voice = INDIAN_VOICE_FEMALE if "Female" in voice_sel else INDIAN_VOICE_MALE
                _audio = tts_indian_bytes(_clean, voice=_voice)
                if _audio:
                    st.session_state["_gs_pending_audio"] = _audio
            except Exception:
                pass
        st.rerun()

    # Manual speak button (voice mode OFF)
    _last_ans = st.session_state.get("_gs_last_answer", "")
    if _last_ans and not voice_mode:
        if st.button("🔊 Speak last answer", key="gs_speak_manual", type="secondary"):
            try:
                from voice_assistant import tts_indian_bytes, INDIAN_VOICE_FEMALE, INDIAN_VOICE_MALE
                import re as _re
                _clean = _re.sub(r'[*#\-•]', '', _last_ans)[:700].strip()
                _voice = INDIAN_VOICE_FEMALE if "Female" in voice_sel else INDIAN_VOICE_MALE
                with st.spinner(""):
                    _audio = tts_indian_bytes(_clean, voice=_voice)
                if _audio:
                    st.audio(_audio, format="audio/mp3", autoplay=True)
            except Exception as _e:
                st.error(f"Voice error: {_e}")

    # Raw data expanders
    _results = st.session_state.get("_gs_last_results", {})
    if _results:
        _total_recs = sum(len(v) if hasattr(v, '__len__') else 0 for v in _results.values())
        st.markdown(f"**Data — {_total_recs} matching records:**")

        if "sales" in _results:
            _df = _results["sales"]
            with st.expander(f"📦 Sales — {len(_df)} records"):
                _sc = [c for c in ["date","client_name","product","quantity","gross_total","voucher_no"] if c in _df.columns]
                st.dataframe(_df[_sc] if _sc else _df, use_container_width=True, hide_index=True)

        if "billing" in _results:
            _df = _results["billing"]
            with st.expander(f"💳 Billing / Outstanding — {len(_df)} records"):
                _sc = [c for c in ["client_name","invoice_no","invoice_amount","outstanding_amount","payment_status"] if c in _df.columns]
                st.dataframe(_df[_sc] if _sc else _df, use_container_width=True, hide_index=True)

        if "tender" in _results:
            _df = _results["tender"]
            with st.expander(f"📝 Tender — {len(_df)} records"):
                _sc = [c for c in ["client_name","product","tender_value","po_status","po_number"] if c in _df.columns]
                st.dataframe(_df[_sc] if _sc else _df, use_container_width=True, hide_index=True)

        if "stock" in _results:
            _df = _results["stock"]
            with st.expander(f"📦 Stock — {len(_df)} records"):
                _sc = [c for c in ["product","category","qty","dispatch","balance","bal"] if c in _df.columns]
                st.dataframe(_df[_sc] if _sc else _df, use_container_width=True, hide_index=True)

        if "quotations" in _results:
            import pandas as _pd
            _ql = _results["quotations"]
            with st.expander(f"📋 Quotations — {len(_ql)} records"):
                _qdf = _pd.DataFrame([{
                    "Quote No": q.get("quote_no",""),
                    "Client":   q.get("client_name", q.get("client","")),
                    "Date":     q.get("date","")[:10] if q.get("date") else "",
                    "Total":    q.get("grand_total",0),
                } for q in _ql])
                st.dataframe(_qdf, use_container_width=True, hide_index=True)

        if "sales" in _results and "client_name" in _results["sales"].columns:
            _cl = _results["sales"]["client_name"].dropna().unique().tolist()
            if _cl:
                st.markdown("---")
                _pa1, _pa2 = st.columns([3,1])
                _sel = _pa1.selectbox("View client profile:", _cl, key="search_to_profile")
                if _pa2.button("👤 Profile", use_container_width=True, type="primary", key="go_profile"):
                    st.session_state["profile_client"] = _sel
                    st.session_state.active_page = "client_profile"
                    st.rerun()


# ════════════════════════════════════════════════════════════
# CLIENT PROFILE
# ════════════════════════════════════════════════════════════
def show_client_profile():
    ph("👤 Client Profile", "Complete client history — Sales, Billing, Tender, Outstanding")

    # Client selector
    reg     = _load_register(sheet_name=_get_available_years()[-1])
    billing = load_billing()

    clients = []
    if "client_name" in reg.columns:     clients += reg["client_name"].dropna().unique().tolist()
    if "client_name" in billing.columns: clients += billing["client_name"].dropna().unique().tolist()
    clients = sorted(list(set(clients)))

    # Check if coming from search
    default_client = st.session_state.get("profile_client", clients[0] if clients else "")
    if default_client and default_client in clients:
        idx = clients.index(default_client)
    else:
        idx = 0

    sel_client = st.selectbox("👤 Select Client:", clients, index=idx, key="profile_client_sel")

    if not sel_client:
        st.info("Please select a client")
        return

    # Save selection
    st.session_state["profile_client"] = sel_client
    st.markdown("<br>", unsafe_allow_html=True)

    # ── Load client data ──────────────────────────────────────
    with st.spinner(f"Loading {sel_client} profile..."):
        # Sales
        client_sales = pd.DataFrame()
        if not reg.empty and "client_name" in reg.columns:
            client_sales = reg[reg["client_name"].astype(str).str.contains(sel_client, case=False, na=False)]

        # Billing
        client_billing = pd.DataFrame()
        if not billing.empty and "client_name" in billing.columns:
            client_billing = billing[billing["client_name"].astype(str).str.contains(sel_client, case=False, na=False)]

        # Tender
        client_tender = pd.DataFrame()
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            if frames:
                all_t = pd.concat(frames, ignore_index=True)
                if "client_name" in all_t.columns:
                    client_tender = all_t[all_t["client_name"].astype(str).str.contains(sel_client, case=False, na=False)]
        except: pass

        # Outstanding
        client_out = pd.DataFrame()
        try:
            from utils.outstanding_loader import load_outstanding
            out_data = load_outstanding()
            out_df   = out_data.get("sheet1", pd.DataFrame())
            if not out_df.empty and "client_name" in out_df.columns:
                client_out = out_df[out_df["client_name"].astype(str).str.contains(sel_client, case=False, na=False)]
        except: pass

    # ── KPI Summary ───────────────────────────────────────────
    total_sales_rev = pd.to_numeric(client_sales.get("gross_total", pd.Series()), errors="coerce").sum() if not client_sales.empty else 0
    total_billed    = pd.to_numeric(client_billing.get("invoice_amount", pd.Series()), errors="coerce").sum() if not client_billing.empty else 0
    total_collected = pd.to_numeric(client_billing.get("payment_received", pd.Series()), errors="coerce").sum() if not client_billing.empty else 0
    total_out       = pd.to_numeric(client_billing.get("outstanding_amount", pd.Series()), errors="coerce").sum() if not client_billing.empty else 0
    total_tenders   = len(client_tender)
    total_out_aging = pd.to_numeric(client_out.get("total_outstanding", pd.Series()), errors="coerce").sum() if not client_out.empty else total_out

    # Client banner
    st.markdown(f"""
    <div style="background:linear-gradient(135deg,#1B5E20,#2E7D32);border-radius:12px;padding:16px 20px;margin-bottom:16px">
      <h2 style="color:white;margin:0;font-size:1.4rem">🏢 {sel_client}</h2>
      <p style="color:#A5D6A7;margin:4px 0 0 0;font-size:0.85rem">Complete Business Profile</p>
    </div>
    """, unsafe_allow_html=True)

    c1,c2,c3,c4,c5,c6 = st.columns(6)
    c1.metric("💰 Sales Revenue",   fmt_inr(total_sales_rev))
    c2.metric("📄 Total Billed",    fmt_inr(total_billed))
    c3.metric("✅ Collected",       fmt_inr(total_collected))
    c4.metric("⚠️ Outstanding",     fmt_inr(total_out),  delta_color="inverse" if total_out>0 else "normal")
    c5.metric("📝 Tenders",         total_tenders)
    c6.metric("📋 Transactions",    len(client_sales))
    st.markdown("<br>", unsafe_allow_html=True)

    # Alert if outstanding
    if total_out > 0:
        st.markdown(f'<div class="alert-red">🚨 Outstanding Amount: Rs {total_out:,.0f}</div>', unsafe_allow_html=True)
    if not client_out.empty and "aging_category" in client_out.columns:
        for _, row in client_out.iterrows():
            if "Critical" in str(row.get("aging_category","")):
                st.markdown(f'<div class="alert-red">🚨 Critical Aging: Rs {row.get("days_360_plus",0):,.0f} overdue 360+ days</div>', unsafe_allow_html=True)

    # ── Tabs ──────────────────────────────────────────────────
    tab1,tab2,tab3,tab4,tab5 = st.tabs([
        "📊 Overview","📦 Sales History","💳 Billing","📝 Tenders","⏰ Outstanding"
    ])

    # ── TAB 1: Overview ───────────────────────────────────────
    with tab1:
        c1,c2 = st.columns(2)

        with c1:
            # Sales trend
            if not client_sales.empty and "date" in client_sales.columns and "gross_total" in client_sales.columns:
                cs = client_sales.copy()
                cs["date"]      = pd.to_datetime(cs["date"], errors="coerce")
                cs["month"]     = cs["date"].dt.strftime("%b-%Y")
                cs["month_num"] = cs["date"].dt.to_period("M")
                cs["gross_total"] = pd.to_numeric(cs["gross_total"], errors="coerce").fillna(0)
                monthly = cs.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")
                fig = px.bar(monthly, x="month", y="gross_total",
                             title=f"Monthly Sales — {sel_client[:20]}",
                             color="gross_total",
                             color_continuous_scale=["#A5D6A7","#1B5E20"])
                fig.update_layout(**PL, xaxis_tickangle=-35, height=280, coloraxis_showscale=False)
                st.plotly_chart(fig, use_container_width=True)

        with c2:
            # Payment status
            if not client_billing.empty and "payment_status" in client_billing.columns:
                ps = client_billing["payment_status"].value_counts().reset_index()
                ps.columns = ["Status","Count"]
                fig2 = px.pie(ps, values="Count", names="Status",
                              title="Payment Status",
                              color_discrete_map={
                                  "paid":"#2E7D32","Received":"#2E7D32",
                                  "pending":"#C62828","Pending":"#C62828",
                                  "partial":"#F57F17","Partial":"#F57F17"
                              }, hole=0.4)
                fig2.update_layout(**PL, height=280)
                st.plotly_chart(fig2, use_container_width=True)

        # Products bought
        if not client_sales.empty and "product" in client_sales.columns:
            st.markdown('<div class="section-header">📦 Products Purchased</div>', unsafe_allow_html=True)
            prod_cnt = client_sales["product"].value_counts().reset_index()
            prod_cnt.columns = ["Product","Times Ordered"]
            if "gross_total" in client_sales.columns:
                prod_rev = client_sales.groupby("product")["gross_total"].sum().reset_index()
                prod_cnt = prod_cnt.merge(prod_rev, on="product", how="left")
                prod_cnt.columns = ["Product","Times Ordered","Revenue"]
                prod_cnt["Revenue"] = prod_cnt["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
            st.dataframe(prod_cnt, use_container_width=True, hide_index=True)

    # ── TAB 2: Sales History ──────────────────────────────────
    with tab2:
        if client_sales.empty:
            st.info(f"No sales records found for {sel_client}")
        else:
            st.markdown(f'<div class="section-header">📦 Sales History — {len(client_sales)} transactions | Rs {total_sales_rev:,.0f}</div>', unsafe_allow_html=True)
            show_cols = [c for c in ["date","product","narration","quantity","rate","gross_total","voucher_no"] if c in client_sales.columns]
            st.dataframe(client_sales[show_cols] if show_cols else client_sales,
                         use_container_width=True, hide_index=True)
            # Export
            csv = client_sales.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Sales CSV", data=csv,
                               file_name=f"{sel_client}_sales.csv", mime="text/csv",
                               key="dl_client_sales")

    # ── TAB 3: Billing ────────────────────────────────────────
    with tab3:
        if client_billing.empty:
            st.info(f"No billing records found for {sel_client}")
        else:
            st.markdown(f'<div class="section-header">💳 Billing — {len(client_billing)} invoices</div>', unsafe_allow_html=True)
            c1,c2,c3 = st.columns(3)
            c1.metric("Total Billed",  fmt_inr(total_billed, exact=True))
            c2.metric("Collected",     fmt_inr(total_collected, exact=True))
            c3.metric("Outstanding",   fmt_inr(total_out, exact=True), delta_color="inverse" if total_out>0 else "normal")
            st.markdown("<br>", unsafe_allow_html=True)
            show_cols = [c for c in ["invoice_no","invoice_date","invoice_amount","payment_received","outstanding_amount","payment_status","product","centre","month"] if c in client_billing.columns]
            st.dataframe(client_billing[show_cols] if show_cols else client_billing,
                         use_container_width=True, hide_index=True)
            csv = client_billing.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Billing CSV", data=csv,
                               file_name=f"{sel_client}_billing.csv", mime="text/csv",
                               key="dl_client_billing")

    # ── TAB 4: Tenders ────────────────────────────────────────
    with tab4:
        if client_tender.empty:
            st.info(f"No tender records found for {sel_client}")
        else:
            tv = pd.to_numeric(client_tender.get("tender_value", pd.Series()), errors="coerce").sum()
            po = len(client_tender[client_tender["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]) if "po_status" in client_tender.columns else 0
            st.markdown(f'<div class="section-header">📝 Tenders — {len(client_tender)} total | Rs {tv:,.0f}</div>', unsafe_allow_html=True)
            c1,c2,c3 = st.columns(3)
            c1.metric("Total Tenders",  len(client_tender))
            c2.metric("Total Value",    fmt_inr(tv, exact=True))
            c3.metric("PO Received",    po)
            st.markdown("<br>", unsafe_allow_html=True)
            show_cols = [c for c in ["date","product","tender_value","po_status","po_number","po_date","sheet_name"] if c in client_tender.columns]
            st.dataframe(client_tender[show_cols] if show_cols else client_tender,
                         use_container_width=True, hide_index=True)

    # ── TAB 5: Outstanding ────────────────────────────────────
    with tab5:
        if client_out.empty and total_out == 0:
            st.markdown('<div class="alert-green">✅ No outstanding amount for this client!</div>', unsafe_allow_html=True)
        else:
            if not client_out.empty:
                st.markdown(f'<div class="section-header">⏰ Outstanding Aging — Rs {total_out_aging:,.0f}</div>', unsafe_allow_html=True)
                aging_cols = {
                    "days_0_30":   "0-30 Days",
                    "days_30_60":  "30-60 Days",
                    "days_60_90":  "60-90 Days",
                    "days_90_180": "90-180 Days",
                    "days_180_360":"180-360 Days",
                    "days_360_plus":">360 Days"
                }
                c1,c2,c3,c4,c5,c6 = st.columns(6)
                cols_list = [c1,c2,c3,c4,c5,c6]
                for (col_key, col_label), col_widget in zip(aging_cols.items(), cols_list):
                    if col_key in client_out.columns:
                        val = pd.to_numeric(client_out[col_key], errors="coerce").sum()
                        col_widget.metric(col_label, fmt_inr(val, exact=True),
                                          delta_color="inverse" if val>0 else "normal")
                st.markdown("<br>", unsafe_allow_html=True)
                show_cols = [c for c in ["client_name","po_number","total_outstanding","days_0_30","days_30_60","days_60_90","days_90_180","days_180_360","days_360_plus","aging_category"] if c in client_out.columns]
                st.dataframe(client_out[show_cols] if show_cols else client_out,
                             use_container_width=True, hide_index=True)
            elif total_out > 0:
                st.markdown(f'<div class="alert-amber">⚠️ Outstanding: Rs {total_out:,.0f}</div>', unsafe_allow_html=True)
                if not client_billing.empty:
                    pend = client_billing[client_billing.get("payment_status","").astype(str).str.lower().isin(["pending","Pending"])] if "payment_status" in client_billing.columns else pd.DataFrame()
                    if not pend.empty:
                        show_cols = [c for c in ["invoice_no","invoice_date","invoice_amount","outstanding_amount","payment_status"] if c in pend.columns]
                        st.dataframe(pend[show_cols] if show_cols else pend,
                                     use_container_width=True, hide_index=True)

    # ── Generate Client PDF ───────────────────────────────────
    st.markdown("---")
    if st.button("📄 Generate Client PDF Report", use_container_width=True, type="primary", key="profile_pdf"):
        with st.spinner(f"Generating {sel_client} PDF..."):
            try:
                from utils.pdf_generator import PermaweldPDFGenerator
                path = PermaweldPDFGenerator().generate_client_report(client_name=sel_client)
                with open(path, "rb") as f:
                    st.download_button(
                        f"📥 Download — {sel_client[:30]} Report",
                        data=f, file_name=os.path.basename(path),
                        mime="application/pdf",
                        use_container_width=True, key="dl_profile_pdf"
                    )
                st.success("✅ PDF ready!")
            except Exception as e:
                st.error(f"Error: {e}")


# ════════════════════════════════════════════════════════════
# DASHBOARD ANALYTICS
# ════════════════════════════════════════════════════════════
def show_analytics():
    ph("📈 Dashboard Analytics", "Sales | Billing | Tender | Product | Client Analytics")

    # ── Year Selector ──────────────────────────────────────────
    try:
        from utils.sales_loader import get_available_years, load_register_by_year, load_salesperson_data, load_group_sales
        available_years = get_available_years()
    except:
        available_years = ["2023-24"]

    c1,_ = st.columns([2,5])
    sel_year = c1.selectbox("📅 Financial Year:", available_years,
                             index=len(available_years)-1,
                             key="analytics_year_sel")

    # ── Load all data ──────────────────────────────────────────
    with st.spinner("Loading analytics data..."):
        try:
            from utils.sales_loader import load_register_by_year, load_salesperson_data, load_group_sales
            reg  = load_register_by_year(sel_year)
            sp_df= load_salesperson_data(sel_year)
            grp  = load_group_sales(sel_year)
        except:
            reg  = _load_register(sheet_name=sel_year)
            sp_df= _load_salesperson()
            grp  = _load_group()
        billing = load_billing()

        tender_df = pd.DataFrame()
        try:
            from utils.tender_loader import load_tender_data
            td = load_tender_data()
            frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
            if frames: tender_df = pd.concat(frames, ignore_index=True)
        except: pass

        stock_summ = {}
        try:
            from utils.stock_loader import get_stock_summary, get_combined_stock_df
            stock_summ = get_stock_summary()
            stock_df   = get_combined_stock_df()
        except:
            stock_df = pd.DataFrame()

    # ── KPI Summary Row ────────────────────────────────────────
    total_rev     = pd.to_numeric(reg.get("gross_total",     pd.Series()), errors="coerce").sum() if not reg.empty else 0
    total_billed  = pd.to_numeric(billing.get("invoice_amount", pd.Series()), errors="coerce").sum() if not billing.empty else 0
    total_out     = pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum() if not billing.empty else 0
    total_clients = reg["client_name"].dropna().nunique() if "client_name" in reg.columns else 0
    total_tenders = len(tender_df)
    po_received   = len(tender_df[tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]) if not tender_df.empty and "po_status" in tender_df.columns else 0
    _oos_raw = stock_summ.get("out_of_stock", 0)
    oos_count     = _oos_raw if isinstance(_oos_raw, int) else len(_oos_raw) if _oos_raw else 0

    c1,c2,c3,c4,c5,c6,c7 = st.columns(7)
    c1.metric("💰 Revenue",       fmt_inr(total_rev))
    c2.metric("📄 Billed",        fmt_inr(total_billed))
    c3.metric("⚠️ Outstanding",   fmt_inr(total_out),   delta_color="inverse")
    c4.metric("🏢 Clients",       total_clients)
    c5.metric("📝 Tenders",       total_tenders)
    c6.metric("✅ PO Received",   po_received)
    c7.metric("❌ OOS",           oos_count,                        delta_color="inverse" if oos_count>0 else "normal")
    st.markdown("<br>", unsafe_allow_html=True)

    # ── Tabs ──────────────────────────────────────────────────
    tab1,tab2,tab3,tab4,tab5,tab6,tab7,tab8 = st.tabs([
        "📦 Sales Analytics",
        "🏢 Client Analytics",
        "📦 Product Analytics",
        "💳 Billing Analytics",
        "📝 Tender Analytics",
        "📊 Year Comparison",
        "📈 Growth Dashboard",
        "🌦️ Seasonal Trends",
    ])

    # ════ TAB 1: SALES ANALYTICS ══════════════════════════════
    with tab1:
        st.markdown('<div class="section-header">📦 Sales Analytics — 23-24</div>', unsafe_allow_html=True)

        if reg.empty:
            st.info("No sales data available")
        else:
            if "date" in reg.columns and "gross_total" in reg.columns:
                reg2 = reg.copy()
                reg2["date"]      = pd.to_datetime(reg2["date"], errors="coerce")
                reg2["month_num"] = reg2["date"].dt.to_period("M")
                reg2["month"]     = reg2["date"].dt.strftime("%b-%Y")
                reg2["quarter"]   = reg2["date"].dt.to_period("Q").astype(str)
                reg2["gross_total"] = pd.to_numeric(reg2["gross_total"], errors="coerce").fillna(0)

                # Monthly Revenue
                monthly = reg2.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")
                monthly["growth_%"] = monthly["gross_total"].pct_change() * 100

                c1,c2 = st.columns(2)
                with c1:
                    fig = go.Figure()
                    fig.add_trace(go.Bar(name="Revenue", x=monthly["month"],
                                        y=monthly["gross_total"], marker_color="#2E7D32"))
                    fig.add_trace(go.Scatter(name="Trend", x=monthly["month"],
                                             y=monthly["gross_total"], mode="lines+markers",
                                             line=dict(color="#F57F17", width=2)))
                    fig.update_layout(**PL, title="Monthly Revenue Trend", xaxis_tickangle=-35, height=300)
                    st.plotly_chart(fig, use_container_width=True)

                with c2:
                    # Growth % chart
                    monthly_clean = monthly.dropna(subset=["growth_%"])
                    colors = ["#2E7D32" if v >= 0 else "#C62828" for v in monthly_clean["growth_%"]]
                    fig2 = px.bar(monthly_clean, x="month", y="growth_%",
                                  title="Month-on-Month Growth %",
                                  color="growth_%",
                                  color_continuous_scale=["#C62828","#FFFFFF","#2E7D32"])
                    fig2.update_layout(**PL, xaxis_tickangle=-35, height=300)
                    st.plotly_chart(fig2, use_container_width=True)

                # Quarterly
                quarterly = reg2.groupby("quarter")["gross_total"].sum().reset_index()
                quarterly.columns = ["Quarter","Revenue"]
                c1,c2 = st.columns(2)
                with c1:
                    fig3 = px.bar(quarterly, x="Quarter", y="Revenue",
                                  title="Quarterly Revenue",
                                  color="Revenue",
                                  color_continuous_scale=["#A5D6A7","#1B5E20"])
                    fig3.update_layout(**PL, height=280, coloraxis_showscale=False)
                    st.plotly_chart(fig3, use_container_width=True)

                with c2:
                    # Best & Worst months
                    best_month  = monthly.loc[monthly["gross_total"].idxmax()]
                    worst_month = monthly.loc[monthly["gross_total"].idxmin()]
                    avg_monthly = monthly["gross_total"].mean()

                    st.markdown('<div class="section-header">📊 Key Metrics</div>', unsafe_allow_html=True)
                    st.metric("📈 Best Month",    f"{best_month['month']}",  fmt_inr(best_month['gross_total']))
                    st.metric("📉 Worst Month",   f"{worst_month['month']}", fmt_inr(worst_month['gross_total']))
                    st.metric("📊 Monthly Average", fmt_inr(avg_monthly))
                    collection_eff = (pd.to_numeric(billing.get("payment_received", pd.Series()), errors="coerce").sum() / total_billed * 100) if total_billed > 0 else 0
                    st.metric("💰 Collection Efficiency", f"{collection_eff:.1f}%",
                              delta_color="normal" if collection_eff > 70 else "inverse")

            # Salesperson analytics
            if not grp.empty:
                sp_col  = next((c for c in grp.columns if any(k in c.lower() for k in ["person","area","salesman"])), None)
                val_col = next((c for c in grp.columns if any(k in c.lower() for k in ["total sales","total","sales"])), None)
                if sp_col and val_col:
                    st.markdown('<div class="section-header">👤 Salesperson Performance</div>', unsafe_allow_html=True)
                    g = grp.copy()
                    g[val_col] = pd.to_numeric(g[val_col], errors="coerce").fillna(0)
                    g = g[g[sp_col].notna()]
                    g = g[~g[sp_col].astype(str).str.lower().str.contains("grand total|total|nan")]
                    g = g.sort_values(val_col, ascending=False)

                    c1,c2 = st.columns(2)
                    with c1:
                        fig4 = px.bar(g, x=sp_col, y=val_col,
                                      title="Salesperson-wise Revenue",
                                      color=val_col,
                                      color_continuous_scale=["#A5D6A7","#1B5E20"])
                        fig4.update_layout(**PL, height=300, coloraxis_showscale=False)
                        st.plotly_chart(fig4, use_container_width=True)
                    with c2:
                        total_sp = g[val_col].sum()
                        g["share_%"] = (g[val_col] / total_sp * 100).round(1)
                        fig5 = px.pie(g, values=val_col, names=sp_col,
                                      title="Revenue Share by Salesperson",
                                      color_discrete_sequence=GC, hole=0.4)
                        fig5.update_layout(**PL, height=300)
                        st.plotly_chart(fig5, use_container_width=True)

                    # Table
                    g["Revenue"] = g[val_col].apply(lambda x: fmt_inr(x, exact=True))
                    st.dataframe(g[[sp_col,"Revenue","share_%"]].rename(
                        columns={sp_col:"Salesperson","share_%":"Share %"}),
                        use_container_width=True, hide_index=True)

    # ════ TAB 2: CLIENT ANALYTICS ═════════════════════════════
    with tab2:
        st.markdown('<div class="section-header">🏢 Client Analytics</div>', unsafe_allow_html=True)

        if not reg.empty and "client_name" in reg.columns and "gross_total" in reg.columns:
            reg3 = reg.copy()
            reg3["gross_total"] = pd.to_numeric(reg3["gross_total"], errors="coerce").fillna(0)

            # Top clients
            client_rev = reg3.groupby("client_name")["gross_total"].agg(
                Revenue="sum", Transactions="count"
            ).reset_index().sort_values("Revenue", ascending=False)

            c1,c2 = st.columns(2)
            with c1:
                fig6 = px.bar(client_rev.head(15), x="Revenue", y="client_name",
                              orientation="h", title="Top 15 Clients by Revenue",
                              color="Revenue",
                              color_continuous_scale=["#A5D6A7","#1B5E20"])
                fig6.update_layout(**PL, height=400, coloraxis_showscale=False)
                st.plotly_chart(fig6, use_container_width=True)
            with c2:
                fig7 = px.pie(client_rev.head(10), values="Revenue", names="client_name",
                              title="Top 10 Clients — Revenue Share",
                              color_discrete_sequence=GC, hole=0.4)
                fig7.update_layout(**PL, height=400)
                st.plotly_chart(fig7, use_container_width=True)

            # Client segments
            st.markdown('<div class="section-header">📊 Client Segmentation</div>', unsafe_allow_html=True)
            total_cr = client_rev["Revenue"].sum()
            client_rev["Cumulative %"] = (client_rev["Revenue"].cumsum() / total_cr * 100).round(1)
            client_rev["Segment"] = client_rev["Cumulative %"].apply(
                lambda x: "🥇 Top (A)" if x <= 70 else ("🥈 Mid (B)" if x <= 90 else "🥉 Others (C)")
            )
            seg_counts = client_rev.groupby("Segment").agg(
                Clients=("client_name","count"),
                Revenue=("Revenue","sum")
            ).reset_index()

            c1,c2,c3 = st.columns(3)
            for col, (_, row) in zip([c1,c2,c3], seg_counts.iterrows()):
                col.metric(row["Segment"], f"{row['Clients']} clients",
                           fmt_inr(row['Revenue']))

            # Client transaction frequency
            c1,c2 = st.columns(2)
            with c1:
                freq = client_rev[["client_name","Transactions","Revenue","Segment"]].copy()
                freq["Revenue"] = freq["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
                st.dataframe(freq.head(20), use_container_width=True, hide_index=True)
            with c2:
                # Only show names for top 10 by revenue
                scatter_df = client_rev.head(30).copy()
                top10 = scatter_df.nlargest(10, "Revenue")["client_name"].tolist()
                scatter_df["label"] = scatter_df["client_name"].apply(
                    lambda x: x[:20] if x in top10 else ""
                )
                fig8 = px.scatter(scatter_df,
                                  x="Transactions", y="Revenue",
                                  text="label",
                                  title="Transactions vs Revenue (Top 30 Clients)",
                                  color="Segment",
                                  size="Revenue",
                                  size_max=25,
                                  color_discrete_map={
                                      "🥇 Top (A)":"#1B5E20",
                                      "🥈 Mid (B)":"#F57F17",
                                      "🥉 Others (C)":"#9E9E9E"
                                  },
                                  hover_data={"client_name":True,"label":False})
                fig8.update_traces(textposition="top center", textfont_size=8)
                fig8.update_layout(**PL, height=380)
                st.plotly_chart(fig8, use_container_width=True)

    # ════ TAB 3: PRODUCT ANALYTICS ════════════════════════════
    with tab3:
        st.markdown('<div class="section-header">📦 Product Analytics</div>', unsafe_allow_html=True)

        # Use register data — product/consignee column se
        prod_source = reg.copy() if not reg.empty else pd.DataFrame()

        if not prod_source.empty and "product" in prod_source.columns and "gross_total" in prod_source.columns:
            prod_source["gross_total"] = pd.to_numeric(prod_source["gross_total"], errors="coerce").fillna(0)
            prod_source["quantity"]    = pd.to_numeric(prod_source.get("quantity", pd.Series()), errors="coerce").fillna(0)

            # Remove blank products
            prod_source = prod_source[prod_source["product"].notna()]
            prod_source = prod_source[prod_source["product"].astype(str).str.strip() != ""]

            # Product summary
            prod_summary = prod_source.groupby("product").agg(
                Revenue    = ("gross_total","sum"),
                Quantity   = ("quantity","sum"),
                Clients    = ("client_name","nunique") if "client_name" in prod_source.columns else ("gross_total","count"),
                Transactions = ("gross_total","count")
            ).reset_index().sort_values("Revenue", ascending=False)

            prod_summary["Share %"] = (prod_summary["Revenue"] / prod_summary["Revenue"].sum() * 100).round(1)

            c1,c2 = st.columns(2)
            with c1:
                fig9 = px.pie(prod_summary.head(10), values="Revenue", names="product",
                              title="Top 10 Products — Revenue Share",
                              color_discrete_sequence=GC, hole=0.4)
                fig9.update_layout(**PL, height=320)
                st.plotly_chart(fig9, use_container_width=True)
            with c2:
                fig10 = px.bar(prod_summary.head(15), x="product", y="Revenue",
                               title="Top 15 Products by Revenue",
                               color="Revenue",
                               color_continuous_scale=["#A5D6A7","#1B5E20"])
                fig10.update_layout(**PL, height=320, xaxis_tickangle=-35,
                                     coloraxis_showscale=False)
                st.plotly_chart(fig10, use_container_width=True)

            # Product × Salesperson heatmap
            if "salesperson" in prod_source.columns:
                st.markdown('<div class="section-header">🔥 Product × Salesperson Matrix</div>', unsafe_allow_html=True)
                top_prods = prod_summary.head(8)["product"].tolist()
                top_sps   = prod_source[prod_source["salesperson"].notna()]["salesperson"].value_counts().head(8).index.tolist()
                matrix_df = prod_source[
                    prod_source["product"].isin(top_prods) &
                    prod_source["salesperson"].isin(top_sps)
                ].groupby(["salesperson","product"])["gross_total"].sum().unstack(fill_value=0)

                if not matrix_df.empty:
                    fig11 = px.imshow(matrix_df,
                                      title="Revenue Heatmap — Product × Salesperson",
                                      color_continuous_scale=["white","#A5D6A7","#1B5E20"],
                                      text_auto=".0f")
                    fig11.update_layout(**PL, height=350)
                    st.plotly_chart(fig11, use_container_width=True)

            # Summary table
            prod_summary["Revenue"] = prod_summary["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
            prod_summary["Quantity"] = prod_summary["Quantity"].apply(lambda x: f"{x:,.0f}")
            st.dataframe(prod_summary[["product","Revenue","Quantity","Clients","Transactions","Share %"]],
                         use_container_width=True, hide_index=True)
        else:
            st.info("No product data found in sales register.")

        # Stock product analysis
        if not stock_df.empty and "product" in stock_df.columns and "balance" in stock_df.columns:
            st.markdown('<div class="section-header">📊 Stock Balance by Product</div>', unsafe_allow_html=True)
            stock_df["balance"] = pd.to_numeric(stock_df["balance"], errors="coerce").fillna(0)
            top_stock = stock_df.nlargest(20, "balance")
            fig12 = px.bar(top_stock, x="product", y="balance",
                           color="category" if "category" in top_stock.columns else "balance",
                           title="Top 20 Products by Stock Balance",
                           color_discrete_sequence=GC)
            fig12.update_layout(**PL, xaxis_tickangle=-35, height=320)
            st.plotly_chart(fig12, use_container_width=True)

    # ════ TAB 4: BILLING ANALYTICS ════════════════════════════
    with tab4:
        st.markdown('<div class="section-header">💳 Billing & Collection Analytics</div>', unsafe_allow_html=True)

        if billing.empty:
            st.info("No billing data available")
        else:
            bill2 = billing.copy()

            # Collection efficiency
            total_inv2  = pd.to_numeric(bill2.get("invoice_amount",     pd.Series()), errors="coerce").sum()
            total_rec2  = pd.to_numeric(bill2.get("payment_received",   pd.Series()), errors="coerce").sum()
            total_out2  = pd.to_numeric(bill2.get("outstanding_amount", pd.Series()), errors="coerce").sum()
            coll_eff    = (total_rec2 / total_inv2 * 100) if total_inv2 > 0 else 0

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📄 Total Billed",     fmt_inr(total_inv2))
            c2.metric("✅ Collected",         fmt_inr(total_rec2))
            c3.metric("⚠️ Outstanding",       fmt_inr(total_out2), delta_color="inverse")
            c4.metric("📊 Collection Rate",  f"{coll_eff:.1f}%",
                      delta_color="normal" if coll_eff>=70 else "inverse")
            st.markdown("<br>", unsafe_allow_html=True)

            c1,c2 = st.columns(2)

            # Payment status pie
            with c1:
                if "payment_status" in bill2.columns:
                    ps = bill2["payment_status"].value_counts().reset_index()
                    ps.columns = ["Status","Count"]
                    fig13 = px.pie(ps, values="Count", names="Status",
                                   title="Payment Status Distribution",
                                   color_discrete_map={
                                       "paid":"#2E7D32","Received":"#2E7D32",
                                       "pending":"#C62828","Pending":"#C62828",
                                       "partial":"#F57F17","Partial":"#F57F17"
                                   }, hole=0.4)
                    fig13.update_layout(**PL, height=300)
                    st.plotly_chart(fig13, use_container_width=True)

            # Monthly billing trend
            with c2:
                if "month" in bill2.columns and "invoice_amount" in bill2.columns:
                    month_order = ["April","May","June","July","August","September",
                                   "October","November","December","January","February","March"]
                    bill2["invoice_amount"]   = pd.to_numeric(bill2["invoice_amount"],   errors="coerce").fillna(0)
                    bill2["payment_received"] = pd.to_numeric(bill2.get("payment_received", pd.Series()), errors="coerce").fillna(0)
                    mdf = bill2.groupby("month").agg(
                        Billed=("invoice_amount","sum"),
                        Collected=("payment_received","sum")
                    ).reset_index()
                    mdf["month"] = pd.Categorical(mdf["month"], categories=month_order, ordered=True)
                    mdf = mdf.sort_values("month").dropna()
                    fig14 = go.Figure()
                    fig14.add_trace(go.Bar(name="Billed",    x=mdf["month"], y=mdf["Billed"],    marker_color="#2E7D32"))
                    fig14.add_trace(go.Bar(name="Collected", x=mdf["month"], y=mdf["Collected"], marker_color="#43A047"))
                    fig14.update_layout(**PL, title="Monthly Billing vs Collection",
                                        barmode="group", xaxis_tickangle=-35, height=300)
                    st.plotly_chart(fig14, use_container_width=True)

            # Outstanding by client
            if "client_name" in bill2.columns and "outstanding_amount" in bill2.columns:
                bill2["outstanding_amount"] = pd.to_numeric(bill2["outstanding_amount"], errors="coerce").fillna(0)
                out_clients = bill2[bill2["outstanding_amount"]>0].groupby("client_name")["outstanding_amount"].sum().nlargest(10).reset_index()
                out_clients.columns = ["Client","Outstanding"]
                fig15 = px.bar(out_clients, x="Outstanding", y="Client",
                               orientation="h", title="Top 10 Outstanding Clients",
                               color="Outstanding",
                               color_continuous_scale=["#FFCDD2","#C62828"])
                fig15.update_layout(**PL, height=320, coloraxis_showscale=False)
                st.plotly_chart(fig15, use_container_width=True)

    # ════ TAB 5: TENDER ANALYTICS ═════════════════════════════
    with tab5:
        st.markdown('<div class="section-header">📝 Tender Analytics</div>', unsafe_allow_html=True)

        if tender_df.empty:
            st.info("No tender data available")
        else:
            # KPIs
            tv_total = pd.to_numeric(tender_df.get("tender_value", pd.Series()), errors="coerce").sum()
            po_rate  = (po_received / total_tenders * 100) if total_tenders > 0 else 0

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📋 Total Tenders",  total_tenders)
            c2.metric("💰 Total Value",    fmt_inr(tv_total))
            c3.metric("✅ PO Received",    po_received)
            c4.metric("📊 PO Rate",        f"{po_rate:.1f}%",
                      delta_color="normal" if po_rate>=50 else "inverse")
            st.markdown("<br>", unsafe_allow_html=True)

            c1,c2 = st.columns(2)

            # PO Status pie
            with c1:
                if "po_status" in tender_df.columns:
                    ps2 = tender_df["po_status"].value_counts().reset_index()
                    ps2.columns = ["Status","Count"]
                    fig16 = px.pie(ps2, values="Count", names="Status",
                                   title="PO Status Distribution",
                                   color_discrete_sequence=GC, hole=0.4)
                    fig16.update_layout(**PL, height=300)
                    st.plotly_chart(fig16, use_container_width=True)

            # Category wise
            with c2:
                if "sheet_name" in tender_df.columns and "tender_value" in tender_df.columns:
                    tender_df["tender_value"] = pd.to_numeric(tender_df["tender_value"], errors="coerce").fillna(0)
                    cat_val = tender_df.groupby("sheet_name")["tender_value"].sum().reset_index()
                    cat_val.columns = ["Category","Value"]
                    fig17 = px.pie(cat_val, values="Value", names="Category",
                                   title="Tender Value by Category",
                                   color_discrete_sequence=GC, hole=0.4)
                    fig17.update_layout(**PL, height=300)
                    st.plotly_chart(fig17, use_container_width=True)

            # Top clients by tender value
            if "client_name" in tender_df.columns and "tender_value" in tender_df.columns:
                top_t = tender_df.groupby("client_name")["tender_value"].sum().nlargest(10).reset_index()
                top_t.columns = ["Client","Tender Value"]
                fig18 = px.bar(top_t, x="Tender Value", y="Client",
                               orientation="h", title="Top 10 Clients by Tender Value",
                               color="Tender Value",
                               color_continuous_scale=["#A5D6A7","#1B5E20"])
                fig18.update_layout(**PL, height=320, coloraxis_showscale=False)
                st.plotly_chart(fig18, use_container_width=True)

            # Conversion analysis
            st.markdown('<div class="section-header">📊 PO Conversion Analysis</div>', unsafe_allow_html=True)
            if "po_status" in tender_df.columns:
                received = tender_df[tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]
                pending  = tender_df[~tender_df["po_status"].astype(str).str.lower().str.contains("order received|received", na=False)]
                recv_val = pd.to_numeric(received.get("tender_value", pd.Series()), errors="coerce").sum()
                pend_val = pd.to_numeric(pending.get("tender_value", pd.Series()), errors="coerce").sum()

                conv_data = pd.DataFrame({
                    "Status": ["PO Received","PO Pending"],
                    "Count":  [len(received), len(pending)],
                    "Value":  [recv_val, pend_val]
                })
                c1,c2 = st.columns(2)
                with c1:
                    fig19 = px.bar(conv_data, x="Status", y="Count",
                                   title="PO Count: Received vs Pending",
                                   color="Status",
                                   color_discrete_map={"PO Received":"#2E7D32","PO Pending":"#C62828"})
                    fig19.update_layout(**PL, height=280)
                    st.plotly_chart(fig19, use_container_width=True)
                with c2:
                    fig20 = px.bar(conv_data, x="Status", y="Value",
                                   title="PO Value: Received vs Pending",
                                   color="Status",
                                   color_discrete_map={"PO Received":"#2E7D32","PO Pending":"#C62828"})
                    fig20.update_layout(**PL, height=280)
                    st.plotly_chart(fig20, use_container_width=True)

    # ════ TAB 6: YEAR COMPARISON ══════════════════════════════
    with tab6:
        st.markdown('<div class="section-header">📊 Year-wise Comparison</div>', unsafe_allow_html=True)

        try:
            from utils.sales_loader import get_available_years, load_register_by_year
            all_years = get_available_years()

            if len(all_years) < 2:
                st.info("Need at least 2 years of data for comparison.")
            else:
                c1,c2 = st.columns(2)
                yr1 = c1.selectbox("Year 1:", all_years, index=0, key="cmp_yr1")
                yr2 = c2.selectbox("Year 2:", all_years, index=len(all_years)-1, key="cmp_yr2")

                with st.spinner("Loading comparison data..."):
                    df1 = load_register_by_year(yr1)
                    df2 = load_register_by_year(yr2)

                if not df1.empty and not df2.empty:
                    # KPI Comparison
                    rev1 = df1["gross_total"].sum() if "gross_total" in df1.columns else 0
                    rev2 = df2["gross_total"].sum() if "gross_total" in df2.columns else 0
                    cl1  = df1["client_name"].nunique() if "client_name" in df1.columns else 0
                    cl2  = df2["client_name"].nunique() if "client_name" in df2.columns else 0
                    tr1  = len(df1)
                    tr2  = len(df2)

                    rev_growth = ((rev2-rev1)/rev1*100) if rev1>0 else 0
                    cl_growth  = ((cl2-cl1)/cl1*100) if cl1>0 else 0

                    st.markdown(f"### {yr1} vs {yr2}")
                    c1,c2,c3 = st.columns(3)
                    c1.metric("💰 Revenue",
                              fmt_inr(rev2),
                              f"{rev_growth:+.1f}% vs {yr1}")
                    c2.metric("🏢 Clients",
                              cl2,
                              f"{cl_growth:+.1f}% vs {yr1}")
                    c3.metric("📋 Transactions",
                              tr2,
                              f"{tr2-tr1:+d} vs {yr1}")
                    st.markdown("<br>", unsafe_allow_html=True)

                    # Monthly comparison
                    if "date" in df1.columns and "date" in df2.columns:
                        df1["date"] = pd.to_datetime(df1["date"], errors="coerce")
                        df2["date"] = pd.to_datetime(df2["date"], errors="coerce")
                        df1["month_num"] = df1["date"].dt.month
                        df2["month_num"] = df2["date"].dt.month
                        df1["month"]     = df1["date"].dt.strftime("%b")
                        df2["month"]     = df2["date"].dt.strftime("%b")

                        month_order = ["Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec","Jan","Feb","Mar"]

                        m1 = df1.groupby("month_num")["gross_total"].sum().reset_index()
                        m2 = df2.groupby("month_num")["gross_total"].sum().reset_index()
                        month_names = {1:"Jan",2:"Feb",3:"Mar",4:"Apr",5:"May",6:"Jun",
                                       7:"Jul",8:"Aug",9:"Sep",10:"Oct",11:"Nov",12:"Dec"}
                        m1["month"] = m1["month_num"].map(month_names)
                        m2["month"] = m2["month_num"].map(month_names)

                        fig_cmp = go.Figure()
                        fig_cmp.add_trace(go.Bar(name=yr1, x=m1["month"], y=m1["gross_total"],
                                                  marker_color="#90A4AE"))
                        fig_cmp.add_trace(go.Bar(name=yr2, x=m2["month"], y=m2["gross_total"],
                                                  marker_color="#2E7D32"))
                        fig_cmp.update_layout(**PL, title="Monthly Revenue Comparison",
                                               barmode="group", height=350)
                        st.plotly_chart(fig_cmp, use_container_width=True)

                    # Top clients comparison
                    st.markdown('<div class="section-header">🏢 Top Clients Comparison</div>', unsafe_allow_html=True)
                    if "client_name" in df1.columns and "client_name" in df2.columns:
                        top1 = df1.groupby("client_name")["gross_total"].sum().nlargest(10).reset_index()
                        top2 = df2.groupby("client_name")["gross_total"].sum().nlargest(10).reset_index()
                        top1.columns = ["Client", yr1]
                        top2.columns = ["Client", yr2]
                        merged = top1.merge(top2, on="Client", how="outer").fillna(0)
                        merged["Growth %"] = ((merged[yr2]-merged[yr1])/merged[yr1].replace(0,1)*100).round(1)
                        merged = merged.sort_values(yr2, ascending=False)
                        merged[yr1] = merged[yr1].apply(lambda x: fmt_inr(x, exact=True))
                        merged[yr2] = merged[yr2].apply(lambda x: fmt_inr(x, exact=True))
                        st.dataframe(merged, use_container_width=True, hide_index=True)

                    # New vs Lost clients
                    if "client_name" in df1.columns and "client_name" in df2.columns:
                        clients1 = set(df1["client_name"].dropna().unique())
                        clients2 = set(df2["client_name"].dropna().unique())
                        new_clients  = clients2 - clients1
                        lost_clients = clients1 - clients2
                        retained     = clients1 & clients2

                        c1,c2,c3 = st.columns(3)
                        c1.metric("🆕 New Clients",     len(new_clients),  f"+{len(new_clients)}")
                        c2.metric("❌ Lost Clients",    len(lost_clients), f"-{len(lost_clients)}", delta_color="inverse")
                        c3.metric("🔄 Retained Clients",len(retained))

        except Exception as e:
            st.error(f"Year comparison error: {e}")

    # ════ TAB 7: GROWTH DASHBOARD ═════════════════════════════
    with tab7:
        st.markdown('<div class="section-header">📈 Growth Dashboard</div>', unsafe_allow_html=True)

        if not reg.empty and "date" in reg.columns and "gross_total" in reg.columns:
            reg_g = reg.copy()
            reg_g["date"]      = pd.to_datetime(reg_g["date"], errors="coerce")
            reg_g["month_num"] = reg_g["date"].dt.to_period("M")
            reg_g["month"]     = reg_g["date"].dt.strftime("%b-%Y")
            reg_g["gross_total"] = pd.to_numeric(reg_g["gross_total"], errors="coerce").fillna(0)

            monthly = reg_g.groupby(["month_num","month"])["gross_total"].sum().reset_index().sort_values("month_num")
            monthly["growth_%"]    = monthly["gross_total"].pct_change() * 100
            monthly["cumulative"]  = monthly["gross_total"].cumsum()
            monthly["rolling_avg"] = monthly["gross_total"].rolling(3).mean()

            # Growth % chart
            c1,c2 = st.columns(2)
            with c1:
                colors_g = ["#2E7D32" if v >= 0 else "#C62828"
                            for v in monthly["growth_%"].fillna(0)]
                fig_g = go.Figure(go.Bar(
                    x=monthly["month"],
                    y=monthly["growth_%"],
                    marker_color=colors_g
                ))
                fig_g.update_layout(**PL, title="Month-on-Month Growth %",
                                     xaxis_tickangle=-35, height=300)
                st.plotly_chart(fig_g, use_container_width=True)

            with c2:
                # Cumulative revenue
                fig_cum = go.Figure()
                fig_cum.add_trace(go.Scatter(
                    x=monthly["month"], y=monthly["cumulative"],
                    fill="tozeroy", mode="lines+markers",
                    line=dict(color="#2E7D32", width=2),
                    name="Cumulative"
                ))
                fig_cum.update_layout(**PL, title="Cumulative Revenue",
                                       xaxis_tickangle=-35, height=300)
                st.plotly_chart(fig_cum, use_container_width=True)

            # Best/Worst months
            best  = monthly.loc[monthly["gross_total"].idxmax()]
            worst = monthly.loc[monthly["gross_total"].idxmin()]
            avg   = monthly["gross_total"].mean()

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📈 Best Month",    best["month"],  fmt_inr(best['gross_total']))
            c2.metric("📉 Worst Month",   worst["month"], fmt_inr(worst['gross_total']))
            c3.metric("📊 Monthly Avg",   fmt_inr(avg))
            c4.metric("📊 3M Rolling Avg",fmt_inr(monthly['rolling_avg'].iloc[-1]) if not monthly["rolling_avg"].isna().all() else "N/A")

            # Client growth
            if "client_name" in reg_g.columns:
                st.markdown('<div class="section-header">🏢 Client Growth</div>', unsafe_allow_html=True)
                reg_g["month_yr"] = reg_g["date"].dt.to_period("M").astype(str)
                client_monthly = reg_g.groupby("month_yr")["client_name"].nunique().reset_index()
                client_monthly.columns = ["Month","Unique Clients"]
                fig_cl = px.line(client_monthly, x="Month", y="Unique Clients",
                                  title="Monthly Unique Clients",
                                  markers=True, color_discrete_sequence=["#2E7D32"])
                fig_cl.update_layout(**PL, xaxis_tickangle=-35, height=280)
                st.plotly_chart(fig_cl, use_container_width=True)

            # Monthly table
            monthly_show = monthly[["month","gross_total","growth_%","cumulative"]].copy()
            monthly_show.columns = ["Month","Revenue","Growth %","Cumulative"]
            monthly_show["Revenue"]    = monthly_show["Revenue"].apply(lambda x: fmt_inr(x, exact=True))
            monthly_show["Cumulative"] = monthly_show["Cumulative"].apply(lambda x: fmt_inr(x, exact=True))
            monthly_show["Growth %"]   = monthly_show["Growth %"].apply(lambda x: f"{x:+.1f}%" if pd.notna(x) else "—")
            st.dataframe(monthly_show, use_container_width=True, hide_index=True)
        else:
            st.info("No sales data available for growth analysis.")

    # ════ TAB 8: SEASONAL TRENDS ══════════════════════════════
    with tab8:
        st.markdown('<div class="section-header">🌦️ Seasonal Trends</div>', unsafe_allow_html=True)
        st.markdown("Which months have highest sales? Plan better with seasonal insights!")

        if not reg.empty and "date" in reg.columns and "gross_total" in reg.columns:
            reg_s = reg.copy()
            reg_s["date"]      = pd.to_datetime(reg_s["date"], errors="coerce")
            reg_s["month_name"]= reg_s["date"].dt.strftime("%B")
            reg_s["month_num"] = reg_s["date"].dt.month
            reg_s["quarter"]   = reg_s["date"].dt.quarter
            reg_s["gross_total"] = pd.to_numeric(reg_s["gross_total"], errors="coerce").fillna(0)

            month_order = ["April","May","June","July","August","September",
                           "October","November","December","January","February","March"]

            # Month-wise average
            season = reg_s.groupby(["month_num","month_name"])["gross_total"].agg(
                Avg_Revenue="mean", Total_Revenue="sum", Transactions="count"
            ).reset_index().sort_values("month_num")
            season["month_name"] = pd.Categorical(season["month_name"],
                                                   categories=month_order, ordered=True)

            # Heatmap style bar chart
            max_rev = season["Total_Revenue"].max()
            season["intensity"] = season["Total_Revenue"] / max_rev

            fig_s = px.bar(season, x="month_name", y="Total_Revenue",
                           title="Monthly Revenue Pattern (Seasonal)",
                           color="Total_Revenue",
                           color_continuous_scale=["#E8F5E9","#1B5E20"])
            fig_s.update_layout(**PL, xaxis_tickangle=-35, height=320,
                                 coloraxis_showscale=False)
            st.plotly_chart(fig_s, use_container_width=True)

            # Quarter analysis
            st.markdown('<div class="section-header">📊 Quarterly Performance</div>', unsafe_allow_html=True)
            qtr = reg_s.groupby("quarter")["gross_total"].agg(
                Revenue="sum", Transactions="count"
            ).reset_index()
            qtr["Quarter"] = qtr["quarter"].apply(lambda x: f"Q{x}")

            c1,c2 = st.columns(2)
            with c1:
                fig_q = px.pie(qtr, values="Revenue", names="Quarter",
                               title="Revenue by Quarter",
                               color_discrete_sequence=GC, hole=0.4)
                fig_q.update_layout(**PL, height=280)
                st.plotly_chart(fig_q, use_container_width=True)
            with c2:
                # Best quarter
                best_q = qtr.loc[qtr["Revenue"].idxmax()]
                worst_q= qtr.loc[qtr["Revenue"].idxmin()]
                st.markdown('<div class="section-header">🏆 Quarter Insights</div>', unsafe_allow_html=True)
                st.metric("🏆 Best Quarter",  f"Q{best_q['quarter']}",  fmt_inr(best_q['Revenue']))
                st.metric("📉 Worst Quarter", f"Q{worst_q['quarter']}", fmt_inr(worst_q['Revenue']))
                st.metric("📊 Avg per Quarter", fmt_inr(qtr['Revenue'].mean()))

            # Peak month insight
            peak = season.loc[season["Total_Revenue"].idxmax()]
            low  = season.loc[season["Total_Revenue"].idxmin()]
            st.markdown(f'<div class="alert-green">🏆 <b>Peak Month:</b> {peak["month_name"]} — Rs {peak["Total_Revenue"]/100000:.1f}L avg revenue</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="alert-amber">📉 <b>Low Month:</b> {low["month_name"]} — Rs {low["Total_Revenue"]/100000:.1f}L avg revenue</div>', unsafe_allow_html=True)

            # Product seasonality
            if "product" in reg_s.columns:
                st.markdown('<div class="section-header">📦 Product Seasonality</div>', unsafe_allow_html=True)
                top_prods = reg_s.groupby("product")["gross_total"].sum().nlargest(5).index.tolist()
                prod_season = reg_s[reg_s["product"].isin(top_prods)].groupby(
                    ["month_name","product"])["gross_total"].sum().reset_index()
                fig_ps = px.line(prod_season, x="month_name", y="gross_total",
                                  color="product", title="Top 5 Products — Monthly Trend",
                                  markers=True, color_discrete_sequence=GC)
                fig_ps.update_layout(**PL, xaxis_tickangle=-35, height=320)
                st.plotly_chart(fig_ps, use_container_width=True)

            # Seasonal table
            season_show = season[["month_name","Total_Revenue","Avg_Revenue","Transactions"]].copy()
            season_show.columns = ["Month","Total Revenue","Avg Revenue","Transactions"]
            season_show["Total Revenue"] = season_show["Total Revenue"].apply(lambda x: fmt_inr(x, exact=True))
            season_show["Avg Revenue"]   = season_show["Avg Revenue"].apply(lambda x: fmt_inr(x, exact=True))
            st.dataframe(season_show, use_container_width=True, hide_index=True)
        else:
            st.info("No sales data available for seasonal analysis.")


# ════════════════════════════════════════════════════════════
# AI COMMAND CENTER — Multi-Agent System
# ════════════════════════════════════════════════════════════
def show_ai_command_center():
    ph("🧠 AI Command Center", "Multi-Agent Intelligence System — Fully Automated!")

    try:
        from orchestrator import get_orchestrator
        orchestrator_ok = True
    except Exception as e:
        orchestrator_ok = False
        st.warning(f"⚠️ Orchestrator not fully loaded: {e}")
        st.info("Some features may be limited. Copy orchestrator.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\")

    # ── Tabs ──────────────────────────────────────────────────
    tab1,tab2,tab3,tab4 = st.tabs([
        "🚨 Live Alerts",
        "💬 Ask Anything",
        "📊 Daily Briefing",
        "💱 Dollar Intelligence"
    ])

    # ── TAB 1: Live Alerts ────────────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">🚨 Live Intelligence Alerts</div>', unsafe_allow_html=True)
        results = {}  # Initialize

        if not orchestrator_ok:
            st.warning("Orchestrator not available. Showing basic alerts.")
            # Basic alerts from direct data
            try:
                from smart_accounts import load_outstanding
                df_out = _dedup_df(load_outstanding())
                if not df_out.empty and "pending_amount" in df_out.columns:
                    total = df_out["pending_amount"].sum()
                    st.markdown(f'<div class="alert-amber">💳 Total Outstanding: {fmt_inr(total)}</div>', unsafe_allow_html=True)
            except: pass
            try:
                from utils.stock_loader import get_stock_summary
                ss = get_stock_summary()
                if ss.get("out_of_stock",0) > 0:
                    st.markdown(f'<div class="alert-red">📦 {ss["out_of_stock"]} products out of stock!</div>', unsafe_allow_html=True)
                if ss.get("low_stock",0) > 0:
                    st.markdown(f'<div class="alert-amber">⚠️ {ss["low_stock"]} products low in stock!</div>', unsafe_allow_html=True)
            except: pass
        else:
            col1,col2 = st.columns([3,1])
            col1.markdown("**All agents will analyze real-time data:**")
            run_btn = col2.button("🔄 Run All Agents", type="primary",
                                   use_container_width=True, key="run_agents")

            if run_btn or "agent_results" not in st.session_state:
                with st.spinner("🤖 All agents running... please wait..."):
                    try:
                        orc = get_orchestrator()
                        results = orc.run_all()
                        st.session_state["agent_results"] = results
                        st.success("✅ All agents completed!")
                    except Exception as e:
                        st.error(f"Error: {e}")
                        results = {}
            else:
                results = st.session_state.get("agent_results", {})

        if results:
            # Summary KPIs
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("🚨 Critical",  results.get("critical_count",0), delta_color="inverse")
            c2.metric("⚠️ High",      results.get("high_count",0),     delta_color="inverse")
            c3.metric("🤖 Agents",    5)
            ts = results.get("timestamp","")
            if ts:
                try:
                    ts = datetime.fromisoformat(ts).strftime("%I:%M %p")
                except: pass
            c4.metric("⏰ Last Run",  ts)
            st.markdown("<br>", unsafe_allow_html=True)

            # Top Actions
            top_actions = results.get("top_actions", [])
            if top_actions:
                st.markdown('<div class="section-header">🎯 Top Actions For Today</div>', unsafe_allow_html=True)
                for i, action in enumerate(top_actions, 1):
                    priority = action.get("priority","")
                    color    = "alert-red" if priority=="CRITICAL" else "alert-amber" if priority=="HIGH" else "alert-green"
                    st.markdown(
                        f'<div class="{color}"><b>{i}. [{priority}]</b> {action["action"]}<br>'
                        f'<small>Reason: {action["reason"]}</small></div>',
                        unsafe_allow_html=True
                    )
                st.markdown("<br>", unsafe_allow_html=True)

            # All Alerts by Agent
            all_alerts = results.get("all_alerts", [])
            if all_alerts:
                st.markdown('<div class="section-header">🚨 All Alerts</div>', unsafe_allow_html=True)

                # Filter
                f1,f2 = st.columns(2)
                filter_priority = f1.selectbox("Priority:", ["All","CRITICAL","HIGH","MEDIUM"], key="alert_filter")
                filter_type     = f2.selectbox("Type:", ["All"] + list(set(a.get("type","") for a in all_alerts)), key="type_filter")

                filtered = all_alerts
                if filter_priority != "All":
                    filtered = [a for a in filtered if a.get("priority") == filter_priority]
                if filter_type != "All":
                    filtered = [a for a in filtered if a.get("type") == filter_type]

                for alert in filtered:
                    priority = alert.get("priority","")
                    color    = "alert-red" if priority=="CRITICAL" else "alert-amber" if priority=="HIGH" else "alert-green"
                    st.markdown(
                        f'<div class="{color}">'
                        f'🔔 <b>[{priority}]</b> {alert["message"]}<br>'
                        f'<small>✅ Action: {alert.get("action","")}</small>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

            # Agent Insights
            all_insights = results.get("all_insights", [])
            if all_insights:
                st.markdown('<div class="section-header">💡 Key Insights</div>', unsafe_allow_html=True)
                for insight in all_insights:
                    st.markdown(f"• {insight}")

    # ── TAB 2: Ask Agents ─────────────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">💬 Business Intelligence — Ask Anything</div>', unsafe_allow_html=True)

        # Quick questions
        st.markdown("**⚡ Quick Questions:**")
        quick_all = [
            "What is total outstanding amount?",
            "Which products are low in stock?",
            "Top 5 clients by revenue?",
            "Pending tenders this month?",
            "What is current profit margin?",
            "Which invoices are overdue?",
            "Best selling product this year?",
            "Dollar rate impact on margins?",
        ]
        qc = st.columns(4)
        for i,q in enumerate(quick_all):
            if qc[i%4].button(q, key=f"bi_q_{i}", use_container_width=True):
                st.session_state["bi_input"] = q
                st.rerun()

        # Chat history
        if "bi_history" not in st.session_state:
            st.session_state["bi_history"] = []

        # Display chat
        for msg in st.session_state["bi_history"]:
            if msg["role"] == "user":
                st.markdown(f"""<div style="background:rgba(46,125,50,0.15);border-left:3px solid #2E7D32;
                padding:0.8rem;border-radius:8px;margin:0.4rem 0;">
                👤 <b>You:</b> {msg['content']}</div>""", unsafe_allow_html=True)
            else:
                st.markdown(f"""<div style="background:rgba(255,255,255,0.03);border-left:3px solid #69F0AE;
                padding:0.8rem;border-radius:8px;margin:0.4rem 0;line-height:1.8;">
                🤖 <b>AI:</b><br>{msg['content'].replace(chr(10),'<br>')}</div>""", unsafe_allow_html=True)

        # Input
        c1,c2,c3 = st.columns([5,1,1])
        user_q = c1.text_input("💬 Ask anything about your business:",
                                value=st.session_state.get("bi_input",""),
                                placeholder="e.g. What is OMEGA 77 stock? Which tender is pending?",
                                key="bi_input_box",
                                label_visibility="collapsed")
        send  = c2.button("🚀 Ask", type="primary", use_container_width=True, key="bi_send")
        clear = c3.button("🗑️ Clear", use_container_width=True, key="bi_clear")

        # Voice
        st.markdown("**🎤 Voice Command:**")
        vc1,vc2 = st.columns([1,4])
        v_dur = vc1.selectbox("Sec:", [5,8,10], index=0, key="bi_vdur")
        if vc2.button("🎤 Speak Now", use_container_width=True, key="bi_voice"):
            v_status = st.empty()
            v_status.info("🎤 Calibrating mic...")
            try:
                from voice_assistant import speech_to_text, handle_voice_query, speak_async
                v_status.warning("🔴 Recording — SPEAK NOW...")
                question = speech_to_text(v_dur)
                if question:
                    v_status.success(f"✅ Heard: **{question}**")
                    # Get AI answer immediately and speak it
                    with st.spinner("🤖 AI thinking..."):
                        answer = handle_voice_query(question)
                    st.markdown(f"""
                    <div style="background:linear-gradient(135deg,#E8F5E9,#F1F8E9);
                    border-left:4px solid #1B5E20;padding:12px 16px;border-radius:8px;margin:8px 0">
                    <b>🙋 You:</b> {question}<br><br>
                    <b>🤖 AI:</b> {answer}
                    </div>""", unsafe_allow_html=True)
                    speak_async(answer)
                    st.session_state["bi_input"] = question
                else:
                    v_status.error("❌ No speech detected. Speak clearly near the mic.")
            except Exception as e:
                st.error(f"Voice error: {e}")

        if clear:
            st.session_state["bi_history"] = []
            st.rerun()

        query = st.session_state.get("bi_input","") or user_q

        if (send or st.session_state.get("bi_input","")) and query:
            st.session_state["bi_input"] = ""
            with st.spinner("🤖 Analyzing all your business data..."):
                try:
                    import anthropic as ac
                    import os

                    # ── Collect ALL business data ──────────────
                    context_parts = []

                    # Sales data
                    try:
                        from utils.sales_loader import load_register_by_year, get_available_years
                        yrs = get_available_years()
                        if yrs:
                            df_s = load_register_by_year(yrs[-1])
                            if not df_s.empty:
                                rev = df_s["gross_total"].sum() if "gross_total" in df_s.columns else 0
                                cl  = df_s["client_name"].nunique() if "client_name" in df_s.columns else 0
                                top5 = df_s.groupby("client_name")["gross_total"].sum().nlargest(5).to_dict() if "client_name" in df_s.columns else {}
                                prod5 = df_s.groupby("product")["gross_total"].sum().nlargest(5).to_dict() if "product" in df_s.columns else {}
                                context_parts.append(f"""
SALES DATA ({yrs[-1]}):
- Total Revenue: Rs {rev:,.0f}
- Total Clients: {cl}
- Transactions: {len(df_s)}
- Top 5 Clients: {', '.join([f"{k}: Rs {v:,.0f}" for k,v in list(top5.items())[:5]])}
- Top Products: {', '.join([f"{k}: Rs {v:,.0f}" for k,v in list(prod5.items())[:5]])}""")
                    except: pass

                    # Outstanding data
                    try:
                        from smart_accounts import load_outstanding
                        df_out = _dedup_df(load_outstanding())
                        if not df_out.empty and "pending_amount" in df_out.columns:
                            total_out = df_out["pending_amount"].sum()
                            overdue   = df_out[df_out.get("overdue_days", pd.Series([0]*len(df_out))) > 45]["pending_amount"].sum() if "overdue_days" in df_out.columns else 0
                            top_out   = df_out.loc[:, ~df_out.columns.duplicated()].reset_index(drop=True).groupby("client_name")["pending_amount"].sum().nlargest(3).to_dict() if "client_name" in df_out.columns else {}
                            context_parts.append(f"""
OUTSTANDING:
- Total Outstanding: Rs {total_out:,.0f}
- Overdue >45 days: Rs {overdue:,.0f}
- Top Outstanding: {', '.join([f"{k}: Rs {v:,.0f}" for k,v in list(top_out.items())[:3]])}""")
                    except: pass

                    # Stock data
                    try:
                        from utils.stock_loader import load_stock_data, get_stock_summary
                        df_stk = load_stock_data()
                        if not df_stk.empty:
                            summary = get_stock_summary()
                            low_items = df_stk[df_stk["current_stock"] <= df_stk.get("min_stock", pd.Series([0]*len(df_stk)))]["product_name"].tolist()[:5] if "current_stock" in df_stk.columns and "product_name" in df_stk.columns else []
                            context_parts.append(f"""
STOCK:
- Total Products: {summary.get('total_products',0)}
- Total Stock Value: Rs {summary.get('total_value',0):,.0f}
- Low Stock Items: {summary.get('low_stock',0)}
- Out of Stock: {summary.get('out_of_stock',0)}
- Low Stock Products: {', '.join(low_items) if low_items else 'None'}""")
                    except: pass

                    # Tender data
                    try:
                        from utils.tender_loader import get_tender_summary, get_combined_tender_df
                        ts = get_tender_summary()
                        context_parts.append(f"""
TENDERS:
- Total Tenders: {ts.get('total_tenders',0)}
- Total Value: Rs {ts.get('total_value',0):,.0f}
- PO Received: {ts.get('po_received',0)}
- Win Rate: {ts.get('win_rate',0):.1f}%
- Top Client: {ts.get('top_client','N/A')}""")
                    except: pass

                    # P&L
                    try:
                        from smart_accounts import calculate_pl
                        pl = calculate_pl()
                        context_parts.append(f"""
P&L:
- Revenue: Rs {pl.get('total_revenue',0):,.0f}
- Gross Profit: Rs {pl.get('gross_profit',0):,.0f} ({pl.get('gp_margin',0):.1f}%)
- Net Profit: Rs {pl.get('net_profit',0):,.0f} ({pl.get('np_margin',0):.1f}%)""")
                    except: pass

                    full_context = "\n".join(context_parts)

                    # ── Ask Claude ─────────────────────────────
                    client = ac.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

                    # Build conversation history
                    messages = []
                    for msg in st.session_state["bi_history"][-6:]:
                        messages.append({"role": msg["role"], "content": msg["content"]})
                    messages.append({"role": "user", "content": f"""Business Data:
{full_context}

Question: {query}"""})

                    response = client.messages.create(
                        model="claude-sonnet-4-6",
                        max_tokens=1500,
                        system="""You are the AI Business Intelligence system for Permaweld Pvt Ltd.
You have access to real-time data about Sales, Stock, Tenders, Outstanding, and Finance.

Answer questions accurately using the provided data.
- Give specific numbers
- Flag risks or issues
- Suggest actionable steps
- Be concise and clear
- Answer in English""",
                        messages=messages
                    )

                    answer = response.content[0].text
                    st.session_state["bi_history"].append({"role":"user","content":query})
                    st.session_state["bi_history"].append({"role":"assistant","content":answer})
                    st.rerun()

                except Exception as e:
                    st.error(f"Error: {e}")

    # ── TAB 3: Daily Briefing ─────────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">📊 Daily Business Briefing</div>', unsafe_allow_html=True)

        if st.button("🧠 Generate Today's Briefing", type="primary",
                     use_container_width=True, key="gen_briefing"):
            with st.spinner("🤖 Generating AI briefing..."):
                try:
                    orc     = get_orchestrator()
                    results = orc.run_all()
                    st.session_state["daily_briefing"] = results.get("ai_summary","")
                    st.session_state["agent_results"]  = results
                except Exception as e:
                    st.error(f"Error: {e}")

        briefing = st.session_state.get("daily_briefing","")
        if briefing:
            st.markdown(f"""
            <div style="background:rgba(46,125,50,0.1);border:1px solid rgba(46,125,50,0.3);
            border-radius:12px;padding:1.5rem;margin:1rem 0;line-height:1.8;">
            {briefing.replace(chr(10),'<br>')}
            </div>""", unsafe_allow_html=True)

            # Download briefing
            st.download_button(
                "📥 Download Briefing",
                data=briefing,
                file_name=f"briefing_{datetime.now().strftime('%Y%m%d')}.txt",
                mime="text/plain",
                key="dl_briefing"
            )
        else:
            # Show last saved report
            try:
                orc  = get_orchestrator()
                last = orc.load_last_report()
                if last and last.get("ai_summary"):
                    ts = last.get("timestamp","")
                    st.caption(f"Last report: {ts}")
                    st.markdown(f"""
                    <div style="background:rgba(46,125,50,0.1);border:1px solid rgba(46,125,50,0.3);
                    border-radius:12px;padding:1.5rem;margin:1rem 0;">
                    {last['ai_summary'].replace(chr(10),'<br>')}
                    </div>""", unsafe_allow_html=True)
                else:
                    st.info("Click 'Generate Today's Briefing' to get AI analysis!")
            except: pass

    # ── TAB 4: Dollar Intelligence ────────────────────────────
    with tab4:
        st.markdown('<div class="section-header">💱 Dollar Intelligence</div>', unsafe_allow_html=True)

        try:
            from dollar_history import (
                initialize_fx_history, get_fx_trend_analysis,
                calculate_import_impact, get_ai_dollar_analysis
            )
            from orchestrator import get_dollar_trend

            c1,c2 = st.columns(2)
            if c1.button("📥 Load 1 Year History", key="load_fx", use_container_width=True):
                with st.spinner("Fetching USD/INR history..."):
                    initialize_fx_history()
                st.success("✅ Dollar history loaded!")
                st.rerun()

            with st.spinner("Fetching live rate..."):
                trend = get_dollar_trend()
            rate = trend["current_rate"]

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("💱 USD/INR Today",  f"₹{rate:.2f}")
            c2.metric("📅 1 Month Change",  trend["change_1_month"])
            c3.metric("📅 1 Year Change",   trend["change_1_year"])
            c4.metric("📊 Trend",           trend["trend"])
            st.markdown("<br>", unsafe_allow_html=True)

            if trend["alert"]:
                st.markdown(f'<div class="alert-red">🚨 Dollar HIGH at ₹{rate:.2f} — Import costs rising!</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="alert-amber">💡 {trend["recommendation"]}</div>', unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

            # Historical chart
            fx_data = get_fx_trend_analysis()
            if "data" in fx_data and not fx_data["data"].empty:
                st.markdown('<div class="section-header">📈 USD/INR 1 Year History</div>', unsafe_allow_html=True)
                hist_df = fx_data["data"].copy()
                fig_d = px.line(hist_df, x="date", y="rate_inr",
                                title="USD/INR Rate — Last 12 Months",
                                markers=True, color_discrete_sequence=["#C62828"])
                fig_d.add_hline(y=fx_data["average"], line_dash="dash",
                                line_color="green",
                                annotation_text=f"Average: ₹{fx_data['average']:.2f}")
                fig_d.update_layout(**PL, height=320, xaxis_tickangle=-35)
                st.plotly_chart(fig_d, use_container_width=True)
                c1,c2,c3 = st.columns(3)
                c1.metric("📉 Lowest",  f"₹{fx_data['lowest']:.2f}")
                c2.metric("📈 Highest", f"₹{fx_data['highest']:.2f}")
                c3.metric("📊 Average", f"₹{fx_data['average']:.2f}")

            # Calculator
            st.markdown('<div class="section-header">🧮 Import Cost Calculator</div>', unsafe_allow_html=True)
            c1,c2,c3 = st.columns(3)
            usd_amount  = c1.number_input("Amount (USD $):",   min_value=0.0, value=10000.0, step=500.0, key="usd_amt")
            custom_rate = c2.number_input("At Rate (₹):",      min_value=0.0, value=float(rate), step=0.1, key="custom_rate")
            old_rate    = c3.number_input("Compare Rate (₹):", min_value=0.0, value=84.78, step=0.1, key="old_rate")
            if usd_amount > 0:
                curr_cost = usd_amount * custom_rate
                old_cost  = usd_amount * old_rate
                diff      = curr_cost - old_cost
                c1,c2,c3  = st.columns(3)
                c1.metric("💰 Current Cost", f"₹{curr_cost:,.0f}")
                c2.metric("📅 Old Cost",     f"₹{old_cost:,.0f}")
                c3.metric("📈 Extra Cost",   f"₹{diff:,.0f}",
                          delta=f"{((custom_rate-old_rate)/old_rate*100):+.1f}%",
                          delta_color="inverse")
                st.info(f"For ${usd_amount:,.0f} order: ₹{diff:,.0f} extra vs last year rate")

            if st.button("🤖 AI Dollar Analysis", key="ai_dollar2"):
                with st.spinner("Analyzing..."):
                    impact = calculate_import_impact(usd_amount)
                    ai_ans = get_ai_dollar_analysis(fx_data, impact)
                st.markdown(f'''<div style="background:rgba(46,125,50,0.1);border-radius:12px;padding:1.5rem;line-height:1.8;">{ai_ans.replace(chr(10),"<br>")}</div>''', unsafe_allow_html=True)

        except Exception as e:
            st.error(f"Dollar agent error: {e}")


# ════════════════════════════════════════════════════════════
# AI FORECASTING PAGE (Phase 10)
# ════════════════════════════════════════════════════════════
def show_forecasting():
    ph("🔮 AI Forecasting", "Revenue prediction, demand forecast, risk analysis!")

    try:
        from forecasting import (
            forecast_next_month_revenue, predict_stock_demand,
            analyze_business_risks, get_ai_forecast, get_usd_rate
        )
    except Exception as e:
        st.error(f"Forecasting error: {e}")
        st.info("Copy forecasting.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\ first!")
        return

    tab1,tab2,tab3,tab4 = st.tabs([
        "📈 Revenue Forecast",
        "📦 Demand Prediction",
        "⚠️ Risk Analysis",
        "🤖 AI Strategic Report"
    ])

    # ── TAB 1: Revenue Forecast ───────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">📈 Revenue Forecast</div>',
                    unsafe_allow_html=True)

        with st.spinner("Calculating forecast..."):
            forecast = forecast_next_month_revenue()

        if forecast.get("forecast",0) > 0:
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📅 This Month",    fmt_inr(forecast['current_month'], exact=True))
            c2.metric("🔮 Next Month",    fmt_inr(forecast['forecast'], exact=True),
                      delta=f"{forecast['growth_rate']:+.1f}%")
            c3.metric("📊 3M Average",    fmt_inr(forecast['avg_3months'], exact=True))
            c4.metric("📈 Trend",         forecast['trend'])
            st.markdown("<br>", unsafe_allow_html=True)

            # Confidence
            conf_color = "alert-green" if forecast["confidence"]=="High" else \
                         "alert-amber" if forecast["confidence"]=="Medium" else "alert-red"
            st.markdown(f'<div class="{conf_color}">🎯 Forecast Confidence: <b>{forecast["confidence"]}</b></div>',
                        unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

            # Monthly chart
            if not forecast["monthly_data"].empty:
                monthly = forecast["monthly_data"].copy()

                # Add forecast point
                next_month = (datetime.now().replace(day=1) + timedelta(days=32)).strftime("%Y-%m")
                forecast_row = pd.DataFrame({
                    "month":   [next_month],
                    "revenue": [forecast["forecast"]],
                    "orders":  [0],
                    "type":    ["Forecast"]
                })
                monthly["type"] = "Actual"
                combined = pd.concat([monthly, forecast_row], ignore_index=True)

                fig = px.line(combined, x="month", y="revenue",
                              color="type",
                              title="Revenue Trend + Next Month Forecast",
                              markers=True,
                              color_discrete_map={"Actual":"#2E7D32","Forecast":"#F57F17"})
                fig.update_layout(**PL, height=350, xaxis_tickangle=-35)
                st.plotly_chart(fig, use_container_width=True)

                st.dataframe(monthly[["month","revenue","orders"]],
                             use_container_width=True, hide_index=True)
        else:
            st.info("Not enough data for forecast. Need at least 3 months of sales data.")

    # ── TAB 2: Demand Prediction ──────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">📦 Stock Demand Prediction</div>',
                    unsafe_allow_html=True)

        with st.spinner("Predicting demand..."):
            demand = predict_stock_demand()

        if not demand.empty:
            # Urgency summary
            urgent = demand[demand["urgency"]=="🚨 URGENT"]
            soon   = demand[demand["urgency"]=="⚠️ SOON"]
            ok     = demand[demand["urgency"]=="✅ OK"]

            c1,c2,c3 = st.columns(3)
            c1.metric("🚨 Urgent Restock",  len(urgent), delta_color="inverse")
            c2.metric("⚠️ Restock Soon",    len(soon))
            c3.metric("✅ Stock OK",         len(ok))
            st.markdown("<br>", unsafe_allow_html=True)

            # Urgent items
            if not urgent.empty:
                st.markdown('<div class="alert-red">🚨 URGENT — Restock within 7 days!</div>',
                            unsafe_allow_html=True)
                for _, row in urgent.iterrows():
                    st.markdown(
                        f'<div class="alert-red">📦 <b>{row["product_name"]}</b> — '
                        f'{row["closing_bal"]:.0f} left | Restock by: {row["restock_by"]}</div>',
                        unsafe_allow_html=True)
                st.markdown("<br>", unsafe_allow_html=True)

            # Full table
            st.dataframe(demand, use_container_width=True, hide_index=True)

    # ── TAB 3: Risk Analysis ──────────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">⚠️ Business Risk Analysis</div>',
                    unsafe_allow_html=True)

        with st.spinner("Analyzing risks..."):
            risks = analyze_business_risks()

        if risks:
            for risk in risks:
                level = risk.get("level","")
                color = "alert-red" if level=="HIGH" else "alert-amber"
                st.markdown(f"""
                <div class="{color}" style="margin-bottom:1rem;">
                <b>{risk['category']} [{level}]</b><br>
                🔴 Risk: {risk['risk']}<br>
                💥 Impact: {risk['impact']}<br>
                ✅ Mitigation: {risk['mitigation']}
                </div>""", unsafe_allow_html=True)

            # Risk summary
            high_count = len([r for r in risks if r["level"]=="HIGH"])
            med_count  = len([r for r in risks if r["level"]=="MEDIUM"])
            st.markdown(f'<div class="alert-amber">📊 Total Risks: {len(risks)} '
                        f'({high_count} High, {med_count} Medium)</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-green">✅ No major risks detected!</div>',
                        unsafe_allow_html=True)

    # ── TAB 4: AI Strategic Report ────────────────────────────
    with tab4:
        st.markdown('<div class="section-header">🤖 AI Strategic Report</div>',
                    unsafe_allow_html=True)

        if st.button("🤖 Generate AI Strategic Report", type="primary",
                     use_container_width=True, key="gen_strategic"):
            with st.spinner("🤖 AI analyzing everything..."):
                forecast = forecast_next_month_revenue()
                risks    = analyze_business_risks()
                demand   = predict_stock_demand()
                report   = get_ai_forecast(forecast, risks, demand)
                st.session_state["strategic_report"] = report

        report = st.session_state.get("strategic_report","")
        if report:
            st.markdown(f"""
            <div style="background:rgba(46,125,50,0.1);border:1px solid rgba(46,125,50,0.3);
            border-radius:12px;padding:1.5rem;line-height:1.9;font-size:0.95rem;">
            {report.replace(chr(10),'<br>')}
            </div>""", unsafe_allow_html=True)

            st.download_button(
                "📥 Download Report",
                data=report,
                file_name=f"strategic_report_{datetime.now().strftime('%Y%m%d')}.txt",
                mime="text/plain",
                key="dl_strategic"
            )
        else:
            st.info("Click 'Generate AI Strategic Report' to get comprehensive analysis!")


# ════════════════════════════════════════════════════════════
# LIVE SYNC PAGE
# ════════════════════════════════════════════════════════════
def show_live_sync():
    ph("🔴 Live Sync Dashboard", "Real-time Tally sync — Today's sales, alerts, status")

    try:
        from live_sync import (
            run_sync, get_live_status, get_today_summary,
            load_sync_status, generate_live_alerts
        )
    except Exception as e:
        st.error(f"Live sync error: {e}")
        st.info("Copy live_sync.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\ and install: pip install schedule")
        return

    # ── Sync Controls ──────────────────────────────────────────
    c1,c2,c3 = st.columns(3)
    sync_now = c1.button("🔄 Sync Now", type="primary", use_container_width=True, key="sync_now")
    auto_on  = c2.button("▶️ Auto Sync ON", use_container_width=True, key="auto_on")
    auto_off = c3.button("⏹️ Auto Sync OFF", use_container_width=True, key="auto_off")

    if sync_now:
        with st.spinner("🔄 Syncing from Tally files..."):
            results = run_sync()
        if results.get("status") == "success":
            st.success(f"✅ Sync complete! Records: {results.get('records',{})}")
        else:
            st.error(f"❌ Sync failed: {results.get('error','')}")
        st.rerun()

    if auto_on:
        try:
            from live_sync import start_scheduler
            start_scheduler(1)
            st.success("✅ Auto sync started — every 1 hour!")
        except Exception as e:
            st.error(f"Error: {e}")

    if auto_off:
        try:
            from live_sync import stop_scheduler
            stop_scheduler()
            st.info("⏹️ Auto sync stopped!")
        except: pass

    st.markdown("---")

    # ── Live Status ────────────────────────────────────────────
    status = get_live_status()
    sync   = load_sync_status()

    c1,c2,c3,c4 = st.columns(4)
    c1.metric("🔴 Critical Alerts", status["critical_count"], delta_color="inverse")
    c2.metric("⚠️ High Alerts",     status["high_count"],     delta_color="inverse")

    last_sync = sync.get("timestamp","Never")
    if last_sync != "Never":
        try:
            ts = datetime.fromisoformat(last_sync).strftime("%d-%b %I:%M %p")
        except: ts = last_sync
    else:
        ts = "Never"
    c3.metric("⏰ Last Sync", ts)
    c4.metric("📊 Status",    sync.get("status","Unknown").upper())
    st.markdown("<br>", unsafe_allow_html=True)

    # ── Files Status ───────────────────────────────────────────
    files = sync.get("files",{})
    if files:
        st.markdown('<div class="section-header">📁 Tally Files Status</div>',
                    unsafe_allow_html=True)
        for fname, info in files.items():
            if info.get("exists"):
                age  = info.get("age_hrs", 0)
                fresh= info.get("fresh", False)
                color= "alert-green" if fresh else "alert-amber"
                st.markdown(
                    f'<div class="{color}">📄 {fname} — '
                    f'{"Fresh ✅" if fresh else f"⚠️ {age:.1f} hours old — update needed!"}</div>',
                    unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="alert-red">❌ {fname} — NOT FOUND!</div>',
                            unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Live Alerts ────────────────────────────────────────────
    alerts = status["alerts"]
    if alerts:
        st.markdown('<div class="section-header">🚨 Live Alerts</div>',
                    unsafe_allow_html=True)
        for alert in alerts:
            priority = alert.get("priority","")
            color    = "alert-red" if priority=="CRITICAL" else "alert-amber"
            st.markdown(
                f'<div class="{color}">🔔 <b>[{priority}]</b> {alert["message"]}<br>'
                f'<small>✅ Action: {alert.get("action","")}</small></div>',
                unsafe_allow_html=True)
    else:
        st.markdown('<div class="alert-green">✅ No critical alerts!</div>',
                    unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Today's Summary ────────────────────────────────────────
    st.markdown('<div class="section-header">📊 Today\'s Summary</div>',
                unsafe_allow_html=True)

    summary = get_today_summary()
    if "error" not in summary:
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("💰 Today's Revenue",   fmt_inr(summary.get('today_revenue',0), exact=True))
        c2.metric("📋 Today's Orders",    summary.get("today_txns",0))
        c3.metric("💳 Total Outstanding", fmt_inr(summary.get('total_outstanding',0)))
        c4.metric("💱 USD/INR",           f"₹{summary.get('usd_inr',96.13):.2f}")

        # Recent sales
        recent = summary.get("recent_sales", pd.DataFrame())
        if not recent.empty:
            st.markdown("**📋 Recent Sales (Last 7 days):**")
            st.dataframe(recent, use_container_width=True, hide_index=True)

    # ── How to use ─────────────────────────────────────────────
    with st.expander("📖 How to use Live Sync"):
        st.markdown("""
**Manual Sync:**
1. Export files from Tally daily
2. Save to `C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\tally_exports\\`
3. Click **🔄 Sync Now**
4. Dashboard updates automatically!

**Auto Sync:**
1. Click **▶️ Auto Sync ON**
2. Dashboard checks for new files every hour
3. If files updated → auto sync!

**Files needed:**
- `tally_sales.xlsx` — Sales Register
- `tally_stock.xlsx` — Stock Summary
- `tally_outstanding.xlsx` — Bills Receivable
        """)


# ════════════════════════════════════════════════════════════
# IMPORT PLANNING PAGE (Phase 5, 6, 7)
# ════════════════════════════════════════════════════════════
def show_import_planning():
    ph("🚢 Import Planning & Capital Allocation",
       "AI-assisted import decisions — What to buy, How much, When!")

    try:
        from import_planning import (
            generate_import_plan, allocate_capital,
            get_fx_impact_analysis, get_stock_aging_analysis,
            get_ai_import_advice, get_ai_capital_advice, get_usd_rate
        )
    except Exception as e:
        st.error(f"Import planning load error: {e}")
        st.info("Copy import_planning.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\ first!")
        return

    # Live USD rate
    usd_rate = get_usd_rate()
    st.markdown(f'<div class="alert-amber">💱 Live USD/INR: ₹{usd_rate:.2f} — '
                f'Import costs are {"HIGH ⚠️" if usd_rate > 95 else "Normal ✅"}</div>',
                unsafe_allow_html=True)
    st.markdown("<br>", unsafe_allow_html=True)

    tab1,tab2,tab3,tab4 = st.tabs([
        "📦 Stock Analysis",
        "🚢 Import Plan",
        "💰 Capital Allocation",
        "💱 FX Impact"
    ])

    # ── TAB 1: Stock Analysis ─────────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">📦 Stock Aging Analysis</div>',
                    unsafe_allow_html=True)

        with st.spinner("Analyzing stock..."):
            stock = get_stock_aging_analysis()

        if not stock.empty:
            # Summary KPIs
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📦 Total Products",  len(stock))
            c2.metric("🚨 Critical Low",    len(stock[stock["status"]=="Critical Low"]))
            c3.metric("💀 Dead/Zero Stock", len(stock[stock["status"]=="Dead/Zero Stock"]))
            c4.metric("💰 High Value",      len(stock[stock["status"]=="High Value"]))
            st.markdown("<br>", unsafe_allow_html=True)

            # Status filter
            status_filter = st.selectbox("Filter by status:",
                ["All","Critical Low","Dead/Zero Stock","High Value","Medium Value","Low Value"],
                key="stock_status_filter")

            df_show = stock if status_filter == "All" else stock[stock["status"]==status_filter]

            # Chart
            if not df_show.empty and "value" in df_show.columns:
                fig = px.bar(df_show.head(20), x="closing_bal", y="product_name",
                             orientation="h", color="priority",
                             title="Stock Levels by Product",
                             color_discrete_map={"HIGH":"#C62828","MEDIUM":"#FF9800","LOW":"#2E7D32"})
                fig.update_layout(**PL, height=400)
                st.plotly_chart(fig, use_container_width=True)

            st.dataframe(df_show[["product_name","category","closing_bal","value","status","priority","reorder"]],
                         use_container_width=True, hide_index=True)

    # ── TAB 2: Import Plan ────────────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">🚢 AI Import Plan</div>',
                    unsafe_allow_html=True)

        budget = st.number_input("💰 Available Budget (Rs):",
                                  min_value=100000, max_value=100000000,
                                  value=2000000, step=100000,
                                  key="import_budget")
        st.info(f"Budget: Rs {budget:,.0f} = ${budget/usd_rate:,.0f} at USD/INR {usd_rate:.2f}")

        if st.button("🚢 Generate Import Plan", type="primary",
                     use_container_width=True, key="gen_import"):
            with st.spinner("Generating import plan..."):
                plan = generate_import_plan(budget)

            if not plan.empty:
                # Summary
                include = plan[plan["budget_allocation"]=="✅ Include"]
                st.markdown(f'<div class="alert-green">✅ {len(include)} products fit in budget | '
                            f'Total: Rs {include["est_cost_inr"].sum():,.0f}</div>',
                            unsafe_allow_html=True)

                # Priority chart
                fig2 = px.bar(include.head(15),
                              x="est_cost_inr", y="product_name",
                              orientation="h",
                              color="priority",
                              title="Recommended Import Plan",
                              color_discrete_map={"HIGH":"#C62828","MEDIUM":"#FF9800","LOW":"#2E7D32"})
                fig2.update_layout(**PL, height=400)
                st.plotly_chart(fig2, use_container_width=True)

                st.dataframe(plan, use_container_width=True, hide_index=True)

                # AI Advice
                st.markdown("---")
                st.markdown("**🤖 AI Import Advisor:**")
                with st.spinner("AI analyzing..."):
                    advice = get_ai_import_advice(budget, plan)
                st.markdown(f"""
                <div style="background:rgba(46,125,50,0.1);border-radius:12px;
                padding:1.5rem;line-height:1.8;">
                {advice.replace(chr(10),'<br>')}
                </div>""", unsafe_allow_html=True)

    # ── TAB 3: Capital Allocation ─────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">💰 Capital Allocation Engine</div>',
                    unsafe_allow_html=True)

        capital = st.number_input("💰 Available Capital (Rs):",
                                   min_value=100000, max_value=100000000,
                                   value=2000000, step=100000,
                                   key="capital_amount")

        if st.button("💰 Allocate Capital", type="primary",
                     use_container_width=True, key="allocate_btn"):
            with st.spinner("Calculating allocation..."):
                allocation = allocate_capital(capital)

            if "product_allocation" in allocation:
                alloc_df = allocation["product_allocation"]
                cat_df   = allocation["category_summary"]

                # Category pie chart
                if not cat_df.empty:
                    c1,c2 = st.columns(2)
                    with c1:
                        fig3 = px.pie(cat_df, values="total_allocated",
                                      names="category",
                                      title="Capital by Category",
                                      color_discrete_sequence=GC, hole=0.4)
                        fig3.update_layout(**PL, height=300)
                        st.plotly_chart(fig3, use_container_width=True)
                    with c2:
                        cat_df["total_allocated"] = cat_df["total_allocated"].apply(lambda x: fmt_inr(x, exact=True))
                        st.dataframe(cat_df, use_container_width=True, hide_index=True)

                # Product allocation
                st.markdown("**📦 Product-wise Allocation:**")
                st.dataframe(alloc_df, use_container_width=True, hide_index=True)

                # AI Capital Advice
                st.markdown("---")
                st.markdown("**🤖 AI Capital Advisor:**")
                with st.spinner("AI analyzing..."):
                    advice2 = get_ai_capital_advice(capital, allocation)
                st.markdown(f"""
                <div style="background:rgba(46,125,50,0.1);border-radius:12px;
                padding:1.5rem;line-height:1.8;">
                {advice2.replace(chr(10),'<br>')}
                </div>""", unsafe_allow_html=True)

    # ── TAB 4: FX Impact ──────────────────────────────────────
    with tab4:
        st.markdown('<div class="section-header">💱 FX Impact Analysis</div>',
                    unsafe_allow_html=True)
        st.markdown("**What happens to costs if USD changes?**")

        scenarios = st.multiselect("USD/INR Scenarios:",
                                    [85, 90, 95, 96.13, 98, 100, 102, 105],
                                    default=[90, 95, 96.13, 100, 105],
                                    key="fx_scenarios")

        if st.button("💱 Analyze FX Impact", key="fx_btn"):
            with st.spinner("Calculating FX impact..."):
                fx_df = get_fx_impact_analysis(scenarios)

            if not fx_df.empty:
                st.dataframe(fx_df, use_container_width=True, hide_index=True)

                # Current vs worst case
                curr_col = f"USD@{usd_rate:.2f}" if f"USD@{usd_rate:.2f}" in fx_df.columns else fx_df.columns[2]
                worst_col= f"USD@{max(scenarios)}"

                if worst_col in fx_df.columns and curr_col in fx_df.columns:
                    curr_total  = pd.to_numeric(fx_df[curr_col],  errors="coerce").sum()
                    worst_total = pd.to_numeric(fx_df[worst_col], errors="coerce").sum()
                    impact      = worst_total - curr_total

                    st.markdown(f'<div class="alert-red">⚠️ If USD reaches {max(scenarios)}: '
                                f'Extra cost = Rs {impact:,.0f} on current stock portfolio!</div>',
                                unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════
# QUARTER VALIDATION PAGE
# ════════════════════════════════════════════════════════════
def show_quarter_page():
    try:
        from quarter_validation import show_quarter_validation
        show_quarter_validation()
    except Exception as e:
        ph("📊 Quarter Analysis", "Validate AI with latest quarter data")
        st.error(f"Error: {e}")
        st.info("Copy quarter_validation.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\ and run database_builder.py first!")


# ════════════════════════════════════════════════════════════
# FINANCIAL AI PAGE
# ════════════════════════════════════════════════════════════
def show_financial_ai():
    ph("💡 Financial AI Assistant", "Ask any business question — powered by real Tally data!")

    try:
        from financial_ai import ask_financial_ai, QUICK_QUERIES, get_connection, query_db
        import sqlite3
    except Exception as e:
        st.error(f"Financial AI load error: {e}")
        st.info("Copy financial_ai.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\ and run database_builder.py first!")
        return

    # ── DB Status ──────────────────────────────────────────
    try:
        from database_builder import get_db_summary
        summary = get_db_summary()
        c1,c2,c3,c4 = st.columns(4)
        c1.metric("💰 Revenue",      fmt_inr(summary.get('total_revenue',0)))
        c2.metric("📦 Products",     summary.get('stock_products',0))
        c3.metric("💳 Outstanding",  fmt_inr(summary.get('total_outstanding',0)))
        c4.metric("💱 USD/INR",      f"₹{summary.get('usd_inr_rate',96.13):.2f}")
        st.caption(f"Last sync: {summary.get('last_sync','Never')}")

        # Sync button
        if st.button("🔄 Sync from Tally Files", key="sync_db"):
            with st.spinner("Syncing..."):
                from database_builder import run_full_sync
                run_full_sync()
                st.success("✅ Database synced!")
                st.rerun()
    except:
        st.warning("Run database_builder.py first to sync data!")

    st.markdown("---")

    # ── Quick Questions ────────────────────────────────────
    st.markdown("**⚡ Quick Questions:**")
    cols = st.columns(2)
    for i, q in enumerate(QUICK_QUERIES[:8]):
        if cols[i%2].button(q, key=f"fai_q_{i}", use_container_width=True):
            st.session_state["fai_input"] = q

    st.markdown("---")

    # ── Chat History ───────────────────────────────────────
    if "fai_history" not in st.session_state:
        st.session_state["fai_history"] = []

    # Display chat
    for msg in st.session_state["fai_history"]:
        if msg["role"] == "user":
            st.markdown(f"""
            <div style="background:rgba(46,125,50,0.15);border-left:3px solid #2E7D32;
            padding:0.8rem;border-radius:8px;margin:0.3rem 0;">
            👤 <b>You:</b> {msg['content']}
            </div>""", unsafe_allow_html=True)
        else:
            st.markdown(f"""
            <div style="background:rgba(255,255,255,0.05);border-left:3px solid #69F0AE;
            padding:0.8rem;border-radius:8px;margin:0.3rem 0;line-height:1.8;">
            💡 <b>Financial AI:</b><br>{msg['content'].replace(chr(10),'<br>')}
            </div>""", unsafe_allow_html=True)

    # ── Input ──────────────────────────────────────────────
    c1,c2 = st.columns([5,1])
    user_q = c1.text_input(
        "Ask:",
        value=st.session_state.get("fai_input",""),
        placeholder="Which customers have highest outstanding?",
        key="fai_input_box",
        label_visibility="collapsed"
    )
    send = c2.button("🚀", type="primary", use_container_width=True, key="fai_send")

    c1,c2 = st.columns(2)
    if c1.button("🗑️ Clear Chat", key="fai_clear"):
        st.session_state["fai_history"] = []
        st.rerun()

    # Process
    query = st.session_state.get("fai_input","") or user_q
    if (send or st.session_state.get("fai_input","")) and query:
        st.session_state["fai_input"] = ""
        with st.spinner("💡 Analyzing data..."):
            try:
                answer = ask_financial_ai(query, st.session_state["fai_history"])
                st.session_state["fai_history"].append({"role":"user","content":query})
                st.session_state["fai_history"].append({"role":"assistant","content":answer})
                st.rerun()
            except Exception as e:
                st.error(f"Error: {e}")

# ════════════════════════════════════════════════════════════
# TALLY CONNECT SETUP PAGE
# ════════════════════════════════════════════════════════════
def show_tally_connect():
    ph("🔌 Tally Connect", "Connect your Tally directly — same PC or different PC on network")

    try:
        from utils.tally_connector import (
            is_tally_running, sync_all_from_tally,
            get_company_name, fetch_sales_live,
            fetch_stock_live, fetch_outstanding_live,
            save_config, get_current_config
        )
        _conn_ok = True
    except Exception as e:
        st.error(f"Connector error: {e}")
        _conn_ok = False
        return

    # ── Network Setup ─────────────────────────────────────────
    st.markdown('<div class="section-header">🌐 Tally Server Location</div>',
                unsafe_allow_html=True)

    cfg = get_current_config()
    conn_type = st.radio(
        "Where is Tally running?",
        ["Same PC (this computer)", "Different PC / Server (on the network)"],
        index=0 if cfg.get("host","localhost") in ("localhost","127.0.0.1") else 1,
        key="tally_conn_type",
        horizontal=True
    )

    if "Same PC" in conn_type:
        host = "localhost"
        port = 9000
        st.markdown(
            '<div class="alert-green" style="margin-top:0.5rem">'
            '✅ Same PC mode — Dashboard and Tally are on the same computer</div>',
            unsafe_allow_html=True)
    else:
        st.markdown(
            '<div class="alert-amber" style="margin-top:0.5rem">'
            '🌐 Network mode — Tally is on a different PC, IP address required</div>',
            unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)

        # How to find IP guide
        with st.expander("📋 How to find the IP address of the Tally PC?"):
            st.markdown("""
**On the Tally computer, do the following:**

1. Press **Windows key + R** → type `cmd` → press Enter
2. Type this command:
```
ipconfig
```
3. Look for **IPv4 Address** — it will look something like:
```
IPv4 Address . . . . . : 192.168.1.105
```
4. Copy that number (e.g. `192.168.1.105`)
5. Paste it in the IP Address field below

**Important:** Both PCs must be on the same WiFi/LAN network.
""")

        c1, c2 = st.columns([3, 1])
        host = c1.text_input(
            "Tally PC IP Address:",
            value=cfg.get("host", "192.168.1.100"),
            placeholder="192.168.1.105",
            key="tally_ip_input"
        )
        port = c2.number_input("Port:", value=int(cfg.get("port", 9000)),
                                min_value=1, max_value=99999, key="tally_port_input")

    # Save config button
    if st.button("💾 Save Settings", key="tally_save_cfg"):
        save_config(host, port)
        st.success(f"✅ Settings saved! Tally address: {host}:{port}")

    st.markdown("---")

    # ── Live Status Banner ────────────────────────────────────
    tally_on = is_tally_running(host, port)

    if tally_on:
        company = get_company_name()
        st.markdown(
            f'<div style="background:rgba(46,125,50,0.2);border:1px solid #2E7D32;'
            f'border-radius:12px;padding:1.2rem 1.5rem;margin-bottom:1.5rem;">'
            f'<span style="font-size:1.4rem;">🟢</span>&nbsp;&nbsp;'
            f'<b style="font-size:1.1rem;color:#69F0AE;">Tally Connected!</b><br>'
            f'<span style="color:#aaa;font-size:0.9rem;">Company: <b style="color:#fff">{company}</b>'
            f' &nbsp;|&nbsp; Address: <b style="color:#fff">{host}:{port}</b>'
            f' &nbsp;|&nbsp; Status: Live</span>'
            f'</div>',
            unsafe_allow_html=True)
    else:
        st.markdown(
            '<div style="background:rgba(198,40,40,0.15);border:1px solid #C62828;'
            'border-radius:12px;padding:1.2rem 1.5rem;margin-bottom:1.5rem;">'
            '<span style="font-size:1.4rem;">🔴</span>&nbsp;&nbsp;'
            '<b style="font-size:1.1rem;color:#EF9A9A;">Tally Not Connected</b><br>'
            '<span style="color:#aaa;font-size:0.9rem;">'
            'Follow the steps below to connect Tally</span>'
            '</div>',
            unsafe_allow_html=True)

    st.markdown("---")

    if not tally_on:
        # ── Setup Guide ───────────────────────────────────────
        st.markdown('<div class="section-header">📋 How to Connect Tally — Step by Step</div>',
                    unsafe_allow_html=True)

        steps = [
            ("Step 1", "Open TallyPrime on your computer",
             "Make sure your company is open inside Tally."),
            ("Step 2", "Press F12 key (Configure)",
             "This opens the configuration screen in Tally."),
            ("Step 3", "Click 'Advanced Configuration'",
             "Look for this option inside the F12 screen."),
            ("Step 4", "Enable TallyPrime Server → Yes",
             "Find 'Enable TallyPrime Server' and set it to Yes."),
            ("Step 5", "Port: 9000 (do not change)",
             "Leave the port number as 9000. Press Enter to save."),
            ("Step 6", "Come back here and click Test Connection",
             "Tally will now be connected to the dashboard."),
        ]

        for i, (title, heading, detail) in enumerate(steps):
            st.markdown(
                f'<div style="display:flex;gap:1rem;align-items:flex-start;'
                f'background:rgba(255,255,255,0.04);border-radius:10px;'
                f'padding:0.9rem 1.2rem;margin-bottom:0.6rem;">'
                f'<div style="background:#2E7D32;color:#fff;border-radius:50%;'
                f'width:32px;height:32px;display:flex;align-items:center;'
                f'justify-content:center;font-weight:700;flex-shrink:0;">{i+1}</div>'
                f'<div><b style="color:#E8F5E9">{heading}</b><br>'
                f'<span style="color:#aaa;font-size:0.85rem">{detail}</span></div>'
                f'</div>',
                unsafe_allow_html=True)

        st.markdown("<br>", unsafe_allow_html=True)

        # Tally ERP 9 note
        with st.expander("Using older Tally ERP 9 (not TallyPrime)?"):
            st.markdown("""
1. Gateway of Tally → **F12** (Configure)
2. **Client / Server Configuration**
3. **Act as Server** → **Yes**
4. Port: **9000**
5. Press **Enter** to save
            """)

    # ── Test Connection Button ────────────────────────────────
    st.markdown('<div class="section-header">🔌 Connection Test</div>', unsafe_allow_html=True)

    if st.button("🔍 Test Connection Now", type="primary", use_container_width=True,
                 key="tally_test_conn"):
        with st.spinner(f"Connecting to Tally at {host}:{port} ..."):
            import time; time.sleep(1)
            alive = is_tally_running(host, port)

        if alive:
            st.success(f"✅ Tally connected at {host}:{port} — Click Sync Data below.")
        else:
            st.error(f"❌ Cannot reach Tally at {host}:{port}")
            if host == "localhost":
                st.markdown("""
**Same PC checklist:**
- Is Tally **open**?
- F12 → Advanced Config → Enable Server → **Yes** (done)?
- Is Port **9000** set?
""")
            else:
                st.markdown(f"""
**Network checklist:**
- Is the Tally PC **on** and Tally **open**?
- Are both PCs on the **same WiFi/LAN**?
- Is the IP address correct? (`{host}`)
- On the Tally PC: F12 → Advanced Config → Enable Server → **Yes** (done)?
- Is port **{port}** blocked by Windows Firewall?

**Firewall fix (on the Tally PC):**
> Windows Search → "Windows Firewall" → Advanced Settings
> Inbound Rules → New Rule → Port → TCP → {port} → Allow
""")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Sync Data Button ─────────────────────────────────────
    if tally_on:
        st.markdown('<div class="section-header">🔄 Sync Data from Tally</div>',
                    unsafe_allow_html=True)

        from_date_dt = st.date_input(
            "Sync from date:",
            value=datetime(2024, 4, 1),
            key="tally_sync_from")

        if st.button("🔄 Sync All Data from Tally", type="primary",
                     use_container_width=True, key="tally_full_sync"):
            from_date_str = from_date_dt.strftime("%Y%m%d")
            prog = st.progress(0, text="Connecting to Tally...")

            with st.spinner("Fetching Sales..."):
                df_s = fetch_sales_live(from_date_str)
                prog.progress(25, text=f"Sales: {len(df_s)} records")

            with st.spinner("Fetching Stock..."):
                df_st = fetch_stock_live()
                prog.progress(50, text=f"Stock: {len(df_st)} products")

            with st.spinner("Fetching Outstanding..."):
                df_o = fetch_outstanding_live()
                prog.progress(75, text=f"Outstanding: {len(df_o)} bills")

            prog.progress(100, text="Done!")

            # Store in session state so Tally Intelligence page uses live data
            st.session_state["tally_live_sales"]       = df_s
            st.session_state["tally_live_stock"]       = df_st
            st.session_state["tally_live_outstanding"] = df_o
            st.session_state["tally_live_synced"]      = True
            st.session_state["tally_live_time"]        = datetime.now().strftime("%d-%b-%Y %H:%M")

            # Show results
            st.markdown("---")
            r1, r2, r3 = st.columns(3)
            r1.metric("💰 Sales Records", len(df_s),
                      f"Rs {df_s['amount'].sum():,.0f}" if not df_s.empty and 'amount' in df_s.columns else "")
            r2.metric("📦 Stock Products", len(df_st),
                      f"Rs {df_st['value'].sum():,.0f}" if not df_st.empty and 'value' in df_st.columns else "")
            r3.metric("💳 Outstanding Bills", len(df_o),
                      f"Rs {df_o['pending'].sum():,.0f}" if not df_o.empty and 'pending' in df_o.columns else "")

            st.success("✅ Tally data synced! Go to Tally Intelligence to see dashboards and ask AI questions.")

            if st.button("📊 Go to Tally Intelligence →", key="go_tally_intel"):
                st.session_state.active_page = "tally"
                st.rerun()

    # ── What you get section ─────────────────────────────────
    st.markdown("---")
    st.markdown('<div class="section-header">📦 What Gets Connected</div>', unsafe_allow_html=True)

    features = [
        ("💰", "Sales Register",       "Every invoice — client name, amount, date"),
        ("🛒", "Purchase Register",    "Every purchase bill — vendor, amount, date"),
        ("📦", "Stock Summary",        "All products — quantity, rate, closing value"),
        ("💳", "Bills Receivable",     "Outstanding payments — who owes how much"),
        ("🤖", "AI Chat",              "Ask any question in English about your business"),
        ("📈", "Analytics",            "Working capital, margins, slow movers, FX impact"),
    ]

    f1, f2 = st.columns(2)
    for i, (icon, title, desc) in enumerate(features):
        col = f1 if i % 2 == 0 else f2
        col.markdown(
            f'<div style="background:rgba(255,255,255,0.04);border-radius:10px;'
            f'padding:0.8rem 1rem;margin-bottom:0.6rem;">'
            f'<span style="font-size:1.2rem">{icon}</span>&nbsp;&nbsp;'
            f'<b style="color:#E8F5E9">{title}</b><br>'
            f'<span style="color:#aaa;font-size:0.82rem">{desc}</span>'
            f'</div>',
            unsafe_allow_html=True)

    st.markdown("---")
    st.markdown(
        '<div style="color:#aaa;font-size:0.82rem;text-align:center">'
        '🔒 Connection is read-only — nothing in Tally can be changed from here. '
        'Data stays on your computer and is not sent to the internet.'
        '</div>',
        unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════
# TALLY INTELLIGENCE PAGE
# ════════════════════════════════════════════════════════════
def show_tally_intelligence():
    ph("🏢 Tally Intelligence", "Complete business intelligence — Sales, Purchases, Stock, Outstanding, AI Chat")

    try:
        from utils.tally_loader import (
            load_tally_sales, load_tally_stock, load_tally_outstanding,
            get_tally_sales_summary, get_tally_stock_summary,
            get_tally_outstanding_summary, check_tally_files
        )
    except Exception as e:
        st.error(f"Tally loader error: {e}")
        st.info("Copy tally_loader.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\utils\\")
        return

    try:
        from tally_master import (
            load_all_tally_data, get_sales_analytics, get_purchase_analytics,
            get_outstanding_analytics, get_working_capital, get_business_health,
            get_slow_movers, get_fx_simulation, ask_tally_ai, QUICK_QUESTIONS
        )
        _master_ok = True
    except Exception as _me:
        _master_ok = False

    try:
        from utils.tally_purchase_loader import load_tally_purchases, get_purchase_summary
        _pur_ok = True
    except Exception:
        _pur_ok = False

    files = check_tally_files()
    missing = [k for k, v in files.items() if not v]
    if missing:
        st.markdown(f'<div class="alert-amber">⚠️ Missing Tally files: {missing} — Export from Tally and save to data/tally_exports/</div>',
                    unsafe_allow_html=True)

    # Master data load (cached)
    _tdata = {}
    if _master_ok:
        with st.spinner("Loading Tally data..."):
            _tdata = load_all_tally_data()

    tab1,tab2,tab3,tab4,tab5,tab6,tab7 = st.tabs([
        "📊 Overview","💰 Sales","📦 Stock","💳 Outstanding",
        "🛒 Purchases","📈 Analytics","🤖 AI Chat"
    ])

    # ── Tab 1: Overview ──────────────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">📊 Tally Business Overview</div>', unsafe_allow_html=True)
        with st.spinner("Loading..."):
            sales_summ = get_tally_sales_summary()
            stock_summ = get_tally_stock_summary()
            out_summ   = get_tally_outstanding_summary()

        # Health Score
        if _master_ok and _tdata:
            bh = get_business_health(_tdata)
            score = bh.get("score", 0)
            status = bh.get("status", "")
            color_map = {"Healthy":"#2E7D32","Watch":"#F9A825","Caution":"#E65100","Critical":"#C62828"}
            hcol = color_map.get(status, "#555")
            st.markdown(
                f'<div style="background:rgba(0,0,0,0.2);border-left:4px solid {hcol};'
                f'padding:0.8rem 1.2rem;border-radius:8px;margin-bottom:1rem;">'
                f'<b style="color:{hcol}">Business Health: {status} — {score}/100</b>'
                + ("".join(f'<br><span style="color:#aaa;font-size:0.85rem">⚠️ {a}</span>' for a in bh.get("alerts",[])))
                + "</div>",
                unsafe_allow_html=True)

        c1,c2,c3,c4,c5 = st.columns(5)
        c1.metric("💰 Revenue",      fmt_inr(sales_summ['total_revenue']))
        c2.metric("🏢 Clients",      sales_summ['total_clients'])
        c3.metric("💳 Outstanding",  fmt_inr(out_summ['total_outstanding']))
        c4.metric("🚨 Overdue",      out_summ['overdue_count'], delta_color="inverse")
        c5.metric("📦 OOS",          stock_summ.get('oos_count', 0), delta_color="inverse")
        st.markdown("<br>", unsafe_allow_html=True)

        if _master_ok and _tdata:
            wc = get_working_capital(_tdata)
            if wc.get("revenue", 0) > 0:
                st.markdown('<div class="section-header">⚙️ Working Capital Snapshot</div>', unsafe_allow_html=True)
                w1,w2,w3,w4 = st.columns(4)
                w1.metric("Gross Margin", f"{wc['gross_margin_est']:.1f}%")
                w2.metric("DSO (days)",   f"{wc['dso_days']:.0f}")
                w3.metric("Inv Days",     f"{wc['days_inventory']:.0f}")
                w4.metric("Cash Cycle",   f"{wc['cash_conversion_cycle']:.0f}d")
                st.markdown("<br>", unsafe_allow_html=True)

        if out_summ.get("top_outstanding"):
            st.markdown('<div class="section-header">🚨 Top Outstanding</div>', unsafe_allow_html=True)
            for item in out_summ["top_outstanding"]:
                days  = item.get("overdue_days", 0)
                color = "alert-red" if days > 45 else "alert-amber" if days > 30 else "alert-green"
                st.markdown(
                    f'<div class="{color}">🏢 <b>{item.get("client_name","")}</b> — '
                    f'Rs {item.get("pending_amount",0):,.0f} | {days:.0f} days overdue</div>',
                    unsafe_allow_html=True)

        if stock_summ.get("oos_products"):
            st.markdown('<div class="section-header">🚨 Out of Stock</div>', unsafe_allow_html=True)
            for p in stock_summ["oos_products"][:5]:
                st.markdown(f'<div class="alert-red">❌ {p}</div>', unsafe_allow_html=True)

        if c2.button("🔄 Refresh Data", key="tally_refresh"):
            if _master_ok:
                load_all_tally_data(force_reload=True)
            st.cache_data.clear()
            st.rerun()

    # ── Tab 2: Sales ─────────────────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">💰 Tally Sales</div>', unsafe_allow_html=True)
        df_s = load_tally_sales()
        if df_s.empty:
            st.warning("Export tally_sales.xlsx from Tally → Gateway → Display → Account Books → Sales Register → Excel")
        else:
            amt_col = "gross_total" if "gross_total" in df_s.columns else (
                      "amount" if "amount" in df_s.columns else None)
            party_col = "client_name" if "client_name" in df_s.columns else (
                        "party" if "party" in df_s.columns else None)

            total_rev = df_s[amt_col].sum() if amt_col else 0
            clients   = df_s[party_col].nunique() if party_col else 0

            c1,c2,c3 = st.columns(3)
            c1.metric("💰 Revenue",      fmt_inr(total_rev, exact=True))
            c2.metric("🏢 Clients",      clients)
            c3.metric("📋 Transactions", len(df_s))
            st.markdown("<br>", unsafe_allow_html=True)

            if party_col and amt_col:
                c1,c2 = st.columns(2)
                with c1:
                    top = df_s.groupby(party_col)[amt_col].sum().nlargest(10).reset_index()
                    fig = px.bar(top, x=amt_col, y=party_col, orientation="h",
                                 title="Top 10 Clients by Revenue", color=amt_col,
                                 color_continuous_scale=["#A5D6A7","#1B5E20"])
                    fig.update_layout(**PL, height=380, coloraxis_showscale=False)
                    st.plotly_chart(fig, use_container_width=True)
                with c2:
                    if "date" in df_s.columns:
                        df_s2 = df_s.copy()
                        df_s2["month"] = df_s2["date"].dt.strftime("%b-%Y")
                        monthly = df_s2.groupby("month")[amt_col].sum().reset_index()
                        fig2 = px.line(monthly, x="month", y=amt_col,
                                       title="Monthly Revenue Trend", markers=True,
                                       color_discrete_sequence=["#2E7D32"])
                        fig2.update_layout(**PL, height=380, xaxis_tickangle=-35)
                        st.plotly_chart(fig2, use_container_width=True)

            srch_s = st.text_input("🔍 Search client:", key="tally_sales_srch")
            df_show_s = df_s.copy()
            if srch_s and party_col:
                df_show_s = df_show_s[df_show_s[party_col].str.contains(srch_s, case=False, na=False)]
            show_cols_s = [c for c in ["date", party_col, "voucher_no", amt_col] if c and c in df_show_s.columns]
            st.dataframe(df_show_s[show_cols_s] if show_cols_s else df_show_s,
                         use_container_width=True, hide_index=True)
            csv_s = df_s.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Sales CSV", data=csv_s,
                               file_name="tally_sales.csv", mime="text/csv", key="dl_tally_sales")

    # ── Tab 3: Stock ─────────────────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">📦 Tally Stock</div>', unsafe_allow_html=True)
        df_st = load_tally_stock()
        if df_st.empty:
            st.warning("Export tally_stock.xlsx from Tally → Gateway → Display → Inventory Books → Stock Summary → Excel")
        else:
            bal_col = "closing_balance" if "closing_balance" in df_st.columns else "quantity"
            total_val = df_st["value"].sum() if "value" in df_st.columns else 0
            oos_count = len(df_st[df_st[bal_col]<=0]) if bal_col in df_st.columns else 0
            low_count = len(df_st[(df_st[bal_col]>0)&(df_st[bal_col]<=5)]) if bal_col in df_st.columns else 0

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📦 Products",   len(df_st))
            c2.metric("💰 Stock Value", fmt_inr(total_val))
            c3.metric("🚨 OOS",        oos_count, delta_color="inverse")
            c4.metric("⚠️ Low Stock",  low_count, delta_color="inverse")
            st.markdown("<br>", unsafe_allow_html=True)

            if "category" in df_st.columns and "value" in df_st.columns:
                cat_df = df_st.groupby("category")["value"].sum().reset_index().sort_values("value", ascending=False)
                cat_df = cat_df[cat_df["category"].str.strip() != ""]
                if not cat_df.empty:
                    fig_cat = px.bar(cat_df, x="category", y="value",
                                     title="Stock Value by Category",
                                     color="value", color_continuous_scale=["#A5D6A7","#1B5E20"])
                    fig_cat.update_layout(**PL, height=300, coloraxis_showscale=False)
                    st.plotly_chart(fig_cat, use_container_width=True)

            search = st.text_input("🔍 Search product:", key="tally_stk_srch")
            df_show = df_st.copy()
            if search and "product" in df_show.columns:
                df_show = df_show[df_show["product"].str.contains(search, case=False, na=False)]

            if bal_col in df_show.columns:
                oos = df_show[df_show[bal_col]<=0]
                low = df_show[(df_show[bal_col]>0)&(df_show[bal_col]<=5)]
                if not oos.empty:
                    st.markdown("**🚨 Out of Stock:**")
                    for _,r in oos.iterrows():
                        st.markdown(f'<div class="alert-red">❌ {r.get("product","")}</div>', unsafe_allow_html=True)
                if not low.empty:
                    st.markdown("**⚠️ Low Stock:**")
                    for _,r in low.iterrows():
                        st.markdown(f'<div class="alert-amber">⚠️ {r.get("product","")} — {r[bal_col]:.0f} left</div>', unsafe_allow_html=True)

            st.dataframe(df_show, use_container_width=True, hide_index=True)

    # ── Tab 4: Outstanding ────────────────────────────────────
    with tab4:
        st.markdown('<div class="section-header">💳 Outstanding / Bills Receivable</div>', unsafe_allow_html=True)
        df_o = load_tally_outstanding()
        if df_o.empty:
            st.warning("Export tally_outstanding.xlsx from Tally → Gateway → Display → Statements → Outstanding → Bills Receivable → Excel")
        else:
            p_col  = "pending_amount" if "pending_amount" in df_o.columns else ("pending" if "pending" in df_o.columns else None)
            pa_col = "client_name" if "client_name" in df_o.columns else ("party" if "party" in df_o.columns else None)
            od_col = "overdue_days" if "overdue_days" in df_o.columns else None

            total_out = df_o[p_col].sum() if p_col else 0
            overdue   = df_o[df_o[od_col]>0] if od_col else pd.DataFrame()
            critical  = df_o[df_o[od_col]>45] if od_col else pd.DataFrame()

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("💳 Outstanding",   fmt_inr(total_out, exact=True))
            c2.metric("📋 Bills",         len(df_o))
            c3.metric("⚠️ Overdue",       len(overdue),  delta_color="inverse")
            c4.metric("🚨 Critical >45d", len(critical), delta_color="inverse")
            st.markdown("<br>", unsafe_allow_html=True)

            if pa_col and p_col:
                c1,c2 = st.columns(2)
                with c1:
                    top_out = df_o.groupby(pa_col)[p_col].sum().nlargest(10).reset_index()
                    fig4 = px.bar(top_out, x=p_col, y=pa_col, orientation="h",
                                  title="Top Outstanding Parties", color=p_col,
                                  color_continuous_scale=["#FFF176","#C62828"])
                    fig4.update_layout(**PL, height=380, coloraxis_showscale=False)
                    st.plotly_chart(fig4, use_container_width=True)
                with c2:
                    if od_col:
                        bins = pd.cut(df_o[od_col], bins=[-1,0,30,60,90,999],
                                      labels=["Current","0-30d","31-60d","61-90d","90+d"])
                        age_df = bins.value_counts().reset_index()
                        age_df.columns = ["Ageing","Count"]
                        fig5 = px.pie(age_df, values="Count", names="Ageing",
                                      title="Ageing Analysis",
                                      color_discrete_sequence=["#2E7D32","#FFF176","#FF9800","#F44336","#B71C1C"],
                                      hole=0.4)
                        fig5.update_layout(**PL, height=380)
                        st.plotly_chart(fig5, use_container_width=True)

            if not critical.empty:
                st.markdown('<div class="section-header">🚨 Critical — Immediate Action Required</div>', unsafe_allow_html=True)
                for _,row in critical.iterrows():
                    st.markdown(
                        f'<div class="alert-red">🚨 <b>{row.get(pa_col,"")}</b> — '
                        f'Rs {row.get(p_col,0):,.0f} | {row.get(od_col,0):.0f} days overdue</div>',
                        unsafe_allow_html=True)

            show_cols_o = [c for c in ["bill_date",pa_col,"ref_no",p_col,"due_date",od_col] if c and c in df_o.columns]
            st.dataframe(
                df_o[show_cols_o].sort_values(od_col, ascending=False) if od_col else df_o,
                use_container_width=True, hide_index=True)
            csv_o = df_o.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download CSV", data=csv_o,
                               file_name="outstanding.csv", mime="text/csv", key="dl_tally_out")

    # ── Tab 5: Purchases ─────────────────────────────────────
    with tab5:
        st.markdown('<div class="section-header">🛒 Purchase Analysis</div>', unsafe_allow_html=True)
        st.caption("Source: data/tally_exports/tally_purchases.xlsx — Export from Tally → Purchase Register")

        df_pur = pd.DataFrame()
        if _pur_ok:
            df_pur = load_tally_purchases()

        if df_pur.empty:
            st.warning("tally_purchases.xlsx not found. Export from Tally → Gateway → Display → Account Books → Purchase Register → Excel")
            st.markdown("""
**How to export:**
1. Open Tally → Gateway of Tally
2. Display → Account Books → Purchase Register
3. Select period (full year)
4. Press `Alt+E` → Excel
5. Save as `tally_purchases.xlsx` in `C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\tally_exports\\`
""")
        else:
            v_col = "vendor" if "vendor" in df_pur.columns else None
            a_col = "amount" if "amount" in df_pur.columns else None
            total_pur = df_pur[a_col].sum() if a_col else 0
            vendors   = df_pur[v_col].nunique() if v_col else 0

            c1,c2,c3 = st.columns(3)
            c1.metric("🛒 Total Purchases", fmt_inr(total_pur, exact=True))
            c2.metric("🏭 Vendors",         vendors)
            c3.metric("📋 Bills",           len(df_pur))
            st.markdown("<br>", unsafe_allow_html=True)

            if v_col and a_col:
                c1,c2 = st.columns(2)
                with c1:
                    top_v = df_pur.groupby(v_col)[a_col].sum().nlargest(10).reset_index()
                    figp = px.bar(top_v, x=a_col, y=v_col, orientation="h",
                                  title="Top 10 Vendors by Purchase",
                                  color=a_col, color_continuous_scale=["#B3E5FC","#01579B"])
                    figp.update_layout(**PL, height=380, coloraxis_showscale=False)
                    st.plotly_chart(figp, use_container_width=True)
                with c2:
                    if "date" in df_pur.columns:
                        df_pur2 = df_pur.copy()
                        df_pur2["month"] = df_pur2["date"].dt.strftime("%b-%Y")
                        monthly_p = df_pur2.groupby("month")[a_col].sum().reset_index()
                        figp2 = px.line(monthly_p, x="month", y=a_col,
                                        title="Monthly Purchase Trend", markers=True,
                                        color_discrete_sequence=["#0288D1"])
                        figp2.update_layout(**PL, height=380, xaxis_tickangle=-35)
                        st.plotly_chart(figp2, use_container_width=True)

            srch_p = st.text_input("🔍 Search vendor:", key="tally_pur_srch")
            df_show_p = df_pur.copy()
            if srch_p and v_col:
                df_show_p = df_show_p[df_show_p[v_col].str.contains(srch_p, case=False, na=False)]
            show_cols_p = [c for c in ["date", v_col, "voucher_no", a_col] if c and c in df_show_p.columns]
            st.dataframe(df_show_p[show_cols_p] if show_cols_p else df_show_p,
                         use_container_width=True, hide_index=True)

    # ── Tab 6: Analytics ─────────────────────────────────────
    with tab6:
        st.markdown('<div class="section-header">📈 Business Analytics</div>', unsafe_allow_html=True)

        if not _master_ok or not _tdata:
            st.warning("tally_master.py not loaded. Check installation.")
        else:
            wc = get_working_capital(_tdata)

            # Working Capital Deep Dive
            st.markdown("**Working Capital Analysis**")
            cols_wc = st.columns(4)
            cols_wc[0].metric("Revenue",          fmt_inr(wc.get("revenue",0)))
            cols_wc[1].metric("Purchases",         fmt_inr(wc.get("purchases",0)))
            cols_wc[2].metric("Gross Margin",      f"{wc.get('gross_margin_est',0):.1f}%")
            cols_wc[3].metric("Net Working Cap",   fmt_inr(wc.get("net_working_capital",0)))

            cols_wc2 = st.columns(4)
            cols_wc2[0].metric("Stock Value",      fmt_inr(wc.get("stock_value",0)))
            cols_wc2[1].metric("Receivables",      fmt_inr(wc.get("receivables",0)))
            cols_wc2[2].metric("Payables (est)",   fmt_inr(wc.get("payables_est",0)))
            cols_wc2[3].metric("Inventory Turns",  f"{wc.get('inventory_turns',0):.1f}x")
            st.markdown("<br>", unsafe_allow_html=True)

            # Slow Mover Analysis
            df_stock_m  = _tdata.get("stock", pd.DataFrame())
            df_sales_m  = _tdata.get("sales", pd.DataFrame())
            if not df_stock_m.empty:
                st.markdown("**🐢 High-Value Stock (Review for slow movers)**")
                slow = get_slow_movers(df_stock_m, df_sales_m)
                if not slow.empty:
                    show_cols_sm = [c for c in ["product","category","quantity","rate","value"] if c in slow.columns]
                    st.dataframe(slow[show_cols_sm] if show_cols_sm else slow,
                                 use_container_width=True, hide_index=True)
                st.markdown("<br>", unsafe_allow_html=True)

            # FX Simulation
            st.markdown("**💱 FX Impact Simulator** (for imported products)")
            df_pur_m = _tdata.get("purchases", pd.DataFrame())
            c1,c2,c3 = st.columns(3)
            cur_rate = c1.number_input("Current USD/INR:", value=84.0, min_value=70.0, max_value=120.0, key="fx_cur")
            new_rate = c2.number_input("Simulate USD/INR:", value=89.0, min_value=70.0, max_value=120.0, key="fx_new")
            imp_pct  = c3.slider("% purchases that are imports:", 0, 100, 40, key="fx_imp_pct")

            if st.button("⚡ Run FX Simulation", key="fx_run"):
                if df_pur_m.empty:
                    # Use total purchase estimate from working capital
                    est_pur = wc.get("purchases", 0) or wc.get("revenue", 0) * 0.55
                    sim_df  = pd.DataFrame({"amount": [est_pur]})
                    sim_res = get_fx_simulation(sim_df, cur_rate, new_rate)
                else:
                    sim_res = get_fx_simulation(df_pur_m, cur_rate, new_rate)

                # Override import percentage with user input
                total_p   = sim_res.get("total_purchases", 0)
                imp_inr   = total_p * (imp_pct / 100)
                imp_usd   = imp_inr / cur_rate if cur_rate > 0 else 0
                new_cost  = imp_usd * new_rate
                increase  = new_cost - imp_inr
                squeeze   = increase / total_p * 100 if total_p > 0 else 0

                r1, r2, r3 = st.columns(3)
                r1.metric("Cost Increase", fmt_inr(increase),
                           delta=f"+{increase/total_p*100:.1f}% of purchases" if total_p else "")
                r2.metric("Margin Squeeze", f"{squeeze:.2f}%")
                r3.metric("Recommendation",
                           "⚠️ Review pricing" if squeeze > 3 else "✅ Manageable")

            # Sales vs Purchases Trend
            if not df_sales_m.empty and not df_pur_m.empty:
                if "date" in df_sales_m.columns and "amount" in df_sales_m.columns and \
                   "date" in df_pur_m.columns and "amount" in df_pur_m.columns:
                    s2 = df_sales_m.copy()
                    p2 = df_pur_m.copy()
                    s2["month"] = s2["date"].dt.to_period("M").astype(str)
                    p2["month"] = p2["date"].dt.to_period("M").astype(str)
                    ms = s2.groupby("month")["amount"].sum().rename("Sales")
                    mp = p2.groupby("month")["amount"].sum().rename("Purchases")
                    combined_mp = pd.concat([ms, mp], axis=1).fillna(0).reset_index()
                    if not combined_mp.empty:
                        fig_sp = px.line(combined_mp, x="month", y=["Sales","Purchases"],
                                         title="Sales vs Purchases Trend",
                                         color_discrete_sequence=["#2E7D32","#0288D1"])
                        fig_sp.update_layout(**PL, height=350, xaxis_tickangle=-35)
                        st.plotly_chart(fig_sp, use_container_width=True)

    # ── Tab 7: AI Chat ────────────────────────────────────────
    with tab7:
        st.markdown('<div class="section-header">🤖 Tally AI Agent</div>', unsafe_allow_html=True)
        st.caption("Ask any business question — Agent queries Tally live and answers in English")

        # ── Load agent ────────────────────────────────────────
        try:
            from tally_agent import ask_tally_agent, ask_tally_agent_simple, AGENT_QUICK_QUESTIONS
            from tally_mcp import is_connected
            _agent_ok   = True
            _tally_live = is_connected()
        except Exception as _ae:
            _agent_ok   = False
            _tally_live = False

        # ── Connection Banner ─────────────────────────────────
        if _agent_ok and _tally_live:
            st.markdown(
                '<div class="alert-green">🟢 <b>Tally Agent Active</b> — '
                'Agent queries Tally directly. No Excel needed.</div>',
                unsafe_allow_html=True)
            _use_agent = True
        elif _agent_ok and not _tally_live:
            st.markdown(
                '<div class="alert-amber">🟡 <b>Tally not connected</b> — '
                'Using pre-loaded data. Connect Tally for live answers.</div>',
                unsafe_allow_html=True)
            _use_agent = False
        else:
            st.markdown(
                '<div class="alert-amber">⚠️ Agent not loaded — using basic AI</div>',
                unsafe_allow_html=True)
            _use_agent = False

        st.markdown("---")

        # ── How agent works (collapsible) ─────────────────────
        if _tally_live:
            with st.expander("How does the Agent work?"):
                st.markdown("""
**When you ask a question, the Agent:**

1. **Understands** what data is needed from Tally
2. **Calls the right Tally query** (Sales / Stock / Outstanding / Purchases / P&L)
3. **Gets live data** directly from Tally port 9000
4. **Synthesizes** a clean English answer with real numbers

Example:
> You ask: *"Which clients have overdue bills over 90 days?"*
> Agent calls: `get_outstanding_bills(min_overdue_days=90)`
> Tally returns: live data
> Agent answers: *"3 clients with total Rs 8.4 lakh overdue over 90 days..."*
                """)

        # ── Quick question buttons ─────────────────────────────
        st.markdown("**Quick Questions:**")
        qcols = st.columns(2)
        _qq = AGENT_QUICK_QUESTIONS if _agent_ok else QUICK_QUESTIONS
        for i, q in enumerate(_qq[:8]):
            if qcols[i % 2].button(q, key=f"tq_{i}", use_container_width=True):
                st.session_state["tally_chat_input"] = q

        st.markdown("---")

        # ── Chat history ──────────────────────────────────────
        if "tally_chat_history" not in st.session_state:
            st.session_state["tally_chat_history"] = []

        for msg in st.session_state["tally_chat_history"]:
            if msg["role"] == "user":
                st.markdown(f"""
                <div style="background:rgba(46,125,50,0.15);border-left:3px solid #2E7D32;
                padding:0.8rem;border-radius:8px;margin:0.3rem 0;">
                👤 <b>You:</b> {msg['content']}
                </div>""", unsafe_allow_html=True)
            elif msg["role"] == "assistant":
                tools_html = ""
                if msg.get("tools_used"):
                    t_names = ", ".join(t["tool"].replace("get_","").replace("_"," ").title()
                                        for t in msg["tools_used"])
                    tools_html = (f'<div style="color:#555;font-size:0.78rem;margin-top:0.4rem">'
                                  f'Queried: {t_names}</div>')
                st.markdown(f"""
                <div style="background:rgba(255,255,255,0.05);border-left:3px solid #69F0AE;
                padding:0.8rem;border-radius:8px;margin:0.3rem 0;line-height:1.8;">
                🤖 <b>Tally Agent:</b><br>{msg['content'].replace(chr(10),'<br>')}
                {tools_html}
                </div>""", unsafe_allow_html=True)

        # ── Input ─────────────────────────────────────────────
        inp_col, btn_col = st.columns([5,1])
        user_q = inp_col.text_input(
            "Ask:",
            value=st.session_state.get("tally_chat_input",""),
            placeholder="Which clients have outstanding over 90 days?",
            key="tally_chat_box",
            label_visibility="collapsed"
        )
        send_btn = btn_col.button("🚀", type="primary", use_container_width=True, key="tally_chat_send")

        cl1, cl2 = st.columns(2)
        if cl1.button("🗑️ Clear Chat", key="tally_chat_clear"):
            st.session_state["tally_chat_history"] = []
            if "tally_chat_input" in st.session_state:
                del st.session_state["tally_chat_input"]
            st.rerun()

        pending_q = st.session_state.get("tally_chat_input","") or user_q
        if (send_btn or st.session_state.get("tally_chat_input","")) and pending_q:
            st.session_state["tally_chat_input"] = ""
            spinner_msg = ("🤖 Agent querying Tally..." if _use_agent
                           else "🤖 Analyzing data...")
            with st.spinner(spinner_msg):
                try:
                    if _use_agent:
                        answer, tools_used = ask_tally_agent_simple(pending_q)
                    else:
                        answer     = ask_tally_ai(pending_q, st.session_state["tally_chat_history"])
                        tools_used = []
                    st.session_state["tally_chat_history"].append(
                        {"role": "user", "content": pending_q})
                    st.session_state["tally_chat_history"].append(
                        {"role": "assistant", "content": answer,
                         "tools_used": tools_used})
                    st.rerun()
                except Exception as e:
                    st.error(f"AI error: {e}")

        # ── Status footer ─────────────────────────────────────
        st.markdown("---")
        if _tally_live:
            st.markdown(
                '<span style="color:#69F0AE;font-size:0.82rem">'
                '🟢 Live Tally connection active — answers use real-time data</span>',
                unsafe_allow_html=True)
        else:
            st.markdown(
                '<span style="color:#aaa;font-size:0.82rem">'
                '🔴 Tally not connected — go to 🔌 Tally Connect to enable live mode</span>',
                unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════
# PRESENTATION MAKER PAGE
# ════════════════════════════════════════════════════════════
def show_presentation_maker():
    ph("🎨 Presentation Maker", "Create premium PPT or improve existing ones with AI!")

    try:
        from presentation_maker import (
            generate_ppt_content, improve_ppt_content,
            build_presentation, extract_ppt_content
        )
    except Exception as e:
        st.error(f"Error: {e}")
        st.info("Copy presentation_maker.py to C:\Users\rajpu\Desktop\permaweld_ai\ and run: pip install python-pptx")
        return

    tab1, tab2 = st.tabs(["✨ Create New PPT", "🔄 Improve Existing PPT"])

    with tab1:
        st.markdown('<div class="section-header">✨ Create New Presentation</div>', unsafe_allow_html=True)
        topic      = st.text_input("📌 Topic:", placeholder="e.g. Annual Business Review 2024-25", key="ppt_topic_inp")
        num_slides = st.slider("Slides:", 4, 15, 8, key="ppt_slides")

        examples = ["Annual Business Review","Product Portfolio","Client Presentation","Sales Performance Q4","Company Profile","Import Planning"]
        st.markdown("**Quick Topics:**")
        cols = st.columns(3)
        for i, ex in enumerate(examples):
            if cols[i%3].button(ex, key=f"ex_{i}", use_container_width=True):
                st.session_state["_ppt_t"] = ex
                st.rerun()
        if st.session_state.get("_ppt_t"):
            topic = st.session_state["_ppt_t"]
            st.info(f"Topic: {topic}")

        if st.button("🎨 Generate Premium PPT", type="primary", use_container_width=True, key="gen_ppt"):
            if not topic:
                st.warning("Enter a topic!")
            else:
                with st.spinner(f"AI creating: {topic}..."):
                    try:
                        content    = generate_ppt_content(topic, num_slides)
                        pptx_bytes = build_presentation(content)
                        st.success(f"✅ Ready: {content.get('title','')}")
                        st.download_button("⬇️ Download PPT", data=pptx_bytes,
                            file_name=f"Permaweld_{topic[:20].replace(' ','_')}.pptx",
                            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                            key="dl_new_ppt")
                        if "_ppt_t" in st.session_state: del st.session_state["_ppt_t"]
                    except Exception as e:
                        st.error(f"Error: {e}")

    with tab2:
        st.markdown('<div class="section-header">🔄 Improve Existing PPT</div>', unsafe_allow_html=True)
        uploaded = st.file_uploader("Upload PPT:", type=["pptx","ppt"], key="ppt_upload")
        if uploaded:
            st.success(f"✅ {uploaded.name}")
            pptx_bytes_old = uploaded.read()
            if st.button("🔄 Improve with AI", type="primary", use_container_width=True, key="improve_ppt"):
                with st.spinner("AI improving..."):
                    try:
                        content_text = extract_ppt_content(pptx_bytes_old)
                        new_content  = improve_ppt_content(content_text)
                        new_pptx     = build_presentation(new_content)
                        st.success(f"✅ Improved: {new_content.get('title','')}")
                        st.download_button("⬇️ Download Improved PPT", data=new_pptx,
                            file_name=f"Improved_{uploaded.name}",
                            mime="application/vnd.openxmlformats-officedocument.presentationml.presentation",
                            key="dl_imp_ppt")
                    except Exception as e:
                        st.error(f"Error: {e}")
        else:
            st.info("Upload a .pptx file to improve it!")


# DOCUMENT READER
# ════════════════════════════════════════════════════════════
def show_doc_reader():
    ph("📄 Document Reader", "Upload Invoice/PO → Auto extract data → Save to system")

    st.markdown("""
    **How it works:**
    1. Upload PDF or Image of Invoice/PO
    2. AI extracts all data automatically
    3. Review extracted data
    4. Save to Billing or Tender with one click
    """)

    tab1, tab2 = st.tabs(["📤 Upload & Extract", "📋 Extracted History"])

    with tab1:
        st.markdown('<div class="section-header">📤 Upload Document</div>', unsafe_allow_html=True)

        uploaded = st.file_uploader(
            "Upload Invoice / PO / Quotation",
            type=["pdf","png","jpg","jpeg","webp"],
            key="doc_upload",
            help="Supported: PDF, PNG, JPG, JPEG, WEBP"
        )

        if uploaded:
            st.success(f"✅ File uploaded: {uploaded.name} ({uploaded.size/1024:.1f} KB)")

            if st.button("🤖 Extract Data with AI", use_container_width=True,
                         type="primary", key="extract_btn"):
                with st.spinner("🤖 AI is reading the document..."):
                    try:
                        from document_reader import extract_from_image, extract_from_pdf

                        file_bytes = uploaded.read()
                        fname      = uploaded.name.lower()

                        if fname.endswith(".pdf"):
                            data = extract_from_pdf(file_bytes)
                        else:
                            # Detect image type
                            if fname.endswith(".png"):   img_type = "image/png"
                            elif fname.endswith(".webp"): img_type = "image/webp"
                            else:                         img_type = "image/jpeg"
                            data = extract_from_image(file_bytes, img_type)

                        st.session_state["extracted_doc"] = data
                        st.success("✅ Data extracted successfully!")

                    except Exception as e:
                        st.error(f"Extraction error: {e}")
                        st.info("Make sure ANTHROPIC_API_KEY is set in .env file")

        # Show extracted data
        if "extracted_doc" in st.session_state:
            data = st.session_state["extracted_doc"]
            st.markdown("---")
            st.markdown('<div class="section-header">📋 Extracted Data</div>', unsafe_allow_html=True)

            # Doc type badge
            doc_type = data.get("doc_type","unknown").upper()
            color = "alert-green" if "invoice" in doc_type.lower() else "alert-amber"
            st.markdown(f'<div class="{color}">📄 Document Type: <b>{doc_type}</b></div>',
                        unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

            # Basic info
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("🔢 Doc Number",  data.get("doc_number","N/A"))
            c2.metric("📅 Date",        data.get("doc_date","N/A"))
            c3.metric("🏢 Client",      str(data.get("client_name","N/A"))[:20])
            c4.metric("💰 Total",       fmt_inr(data.get('total_amount',0), exact=True))
            st.markdown("<br>", unsafe_allow_html=True)

            # Editable fields
            st.markdown("**✏️ Review & Edit:**")
            c1,c2 = st.columns(2)
            with c1:
                doc_number  = st.text_input("Doc Number:",   value=data.get("doc_number",""),  key="ed_docno")
                doc_date    = st.text_input("Date:",          value=data.get("doc_date",""),    key="ed_date")
                client_name = client_selectbox("Client Name:", "ed_client", default=data.get("client_name",""))
                gstin       = st.text_input("GSTIN:",         value=data.get("gstin",""),       key="ed_gstin")
            with c2:
                subtotal    = st.number_input("Subtotal:",    value=float(data.get("subtotal",0)),    key="ed_sub")
                gst_amount  = st.number_input("GST Amount:", value=float(data.get("gst_amount",0)),  key="ed_gst")
                total       = st.number_input("Total:",       value=float(data.get("total_amount",0)),key="ed_total")
                pay_terms   = st.text_input("Payment Terms:", value=data.get("payment_terms",""),    key="ed_terms")

            # Products table
            if data.get("products"):
                st.markdown("**📦 Products:**")
                import pandas as pd
                prod_df = pd.DataFrame(data["products"])
                st.dataframe(prod_df, use_container_width=True, hide_index=True)

            # Save buttons
            st.markdown("---")
            st.markdown("**💾 Save to:**")
            c1,c2,c3 = st.columns(3)

            # Update data with edits
            updated_data = {**data,
                "doc_number":   doc_number,
                "doc_date":     doc_date,
                "client_name":  client_name,
                "gstin":        gstin,
                "subtotal":     subtotal,
                "gst_amount":   gst_amount,
                "total_amount": total,
                "payment_terms":pay_terms,
            }

            if c1.button("💳 Save to Billing", use_container_width=True,
                         type="primary", key="save_billing"):
                try:
                    from document_reader import save_to_billing
                    if save_to_billing(updated_data):
                        st.success("✅ Saved to Billing!")
                        st.cache_data.clear()
                    else:
                        st.error("❌ Save failed!")
                except Exception as e:
                    st.error(f"Error: {e}")

            if c2.button("📝 Save to Tender", use_container_width=True,
                         type="primary", key="save_tender"):
                try:
                    from document_reader import save_to_tender
                    if save_to_tender(updated_data):
                        st.success("✅ Saved to Tender!")
                        st.cache_data.clear()
                    else:
                        st.error("❌ Save failed!")
                except Exception as e:
                    st.error(f"Error: {e}")

            if c3.button("🗑️ Clear", use_container_width=True, key="clear_doc"):
                del st.session_state["extracted_doc"]
                st.rerun()

    with tab2:
        st.markdown('<div class="section-header">📋 Extracted Documents History</div>', unsafe_allow_html=True)

        # Check billing file for extracted invoices
        try:
            import pandas as pd
            BILLING_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\billing_data.xlsx"
            TENDER_FILE  = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_data.xlsx"

            found = False
            if os.path.exists(BILLING_FILE):
                xl = pd.ExcelFile(BILLING_FILE)
                if "Extracted Invoices" in xl.sheet_names:
                    df_inv = xl.parse("Extracted Invoices")
                    if not df_inv.empty:
                        st.markdown("**💳 Extracted Invoices:**")
                        st.dataframe(df_inv, use_container_width=True, hide_index=True)
                        found = True

            if os.path.exists(TENDER_FILE):
                xl2 = pd.ExcelFile(TENDER_FILE)
                if "Extracted POs" in xl2.sheet_names:
                    df_po = xl2.parse("Extracted POs")
                    if not df_po.empty:
                        st.markdown("**📝 Extracted POs:**")
                        st.dataframe(df_po, use_container_width=True, hide_index=True)
                        found = True

            if not found:
                st.info("No extracted documents yet. Upload a document to get started!")

        except Exception as e:
            st.error(f"Error: {e}")


# ════════════════════════════════════════════════════════════
# CLIENT VISIT TRACKER
# ════════════════════════════════════════════════════════════
def show_visit_tracker():
    ph("🗓️ Client Visit Tracker", "Log visits, track follow-ups, never miss a client!")

    try:
        from visit_tracker import save_visit, load_visits, get_followups_due, get_overdue_followups
    except Exception as e:
        st.error(f"Visit tracker load error: {e}")
        st.info("Copy visit_tracker.py to C:\\Users\\rajpu\\Desktop\\permaweld_ai\\")
        return

    tab1,tab2,tab3 = st.tabs(["➕ Log Visit","📋 All Visits","⏰ Follow-ups Due"])

    # ── TAB 1: Log Visit ──────────────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">➕ Log New Client Visit</div>', unsafe_allow_html=True)

        with st.form("visit_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                visit_date    = st.date_input("📅 Visit Date", key="vt_date")
                client_name   = client_selectbox_form("🏢 Client Name *", "vt_client")
                location      = st.text_input("📍 Location/City", placeholder="Mumbai / Bangalore...", key="vt_loc")
                salesperson   = st.selectbox("👤 Salesperson", ["CM","PMB","Venu","Vijay","Sathya","Surender","Sarma","Krishna","CTRL","Other"], key="vt_sp")
            with c2:
                purpose       = st.selectbox("🎯 Purpose", ["Demo","Follow-up","Payment Collection","Order Discussion","Complaint","Introduction","Other"], key="vt_purpose")
                contact_person= st.text_input("👤 Contact Person", placeholder="Mr. Kumar / Purchase Manager...", key="vt_contact")
                discussion    = st.text_area("💬 Discussion Summary", placeholder="What was discussed...", height=80, key="vt_discussion")
                outcome       = st.selectbox("✅ Outcome", ["Positive — Order Expected","Neutral — Need Follow-up","Order Received","Payment Collected","No Interest","Demo Given","Complaint Resolved"], key="vt_outcome")
                followup_date = st.date_input("📅 Next Follow-up Date", value=visit_date + timedelta(days=7) if visit_date else None, key="vt_followup")
                next_action   = st.text_input("📋 Next Action", placeholder="Send quotation / Call on Monday...", key="vt_action")

            if st.form_submit_button("✅ Save Visit", use_container_width=True, type="primary"):
                final_client = client_name
                if not final_client:
                    st.error("⚠️ Please enter client name!")
                else:
                    data = {
                        "Visit Date":         str(visit_date),
                        "Client Name":        final_client,
                        "Location":           location,
                        "Purpose":            purpose,
                        "Contact Person":     contact_person,
                        "Discussion":         discussion,
                        "Outcome":            outcome,
                        "Next Follow-up Date":str(followup_date),
                        "Next Action":        next_action,
                        "Salesperson":        salesperson,
                        "Entry Date":         datetime.now().strftime("%Y-%m-%d %H:%M"),
                    }
                    if save_visit(data):
                        st.success(f"✅ Visit saved! Client: {final_client} | Follow-up: {followup_date}")
                        st.cache_data.clear()
                    else:
                        st.error("❌ Save failed!")

    # ── TAB 2: All Visits ─────────────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">📋 All Client Visits</div>', unsafe_allow_html=True)
        df = load_visits()
        if df.empty:
            st.info("No visits logged yet. Log your first visit!")
        else:
            # Filters
            fc1,fc2,fc3 = st.columns(3)
            search_v = fc1.text_input("🔍 Search client:", key="vt_search")
            sp_list  = ["All"] + sorted(df["Salesperson"].dropna().unique().tolist()) if "Salesperson" in df.columns else ["All"]
            sel_sp   = fc2.selectbox("Salesperson:", sp_list, key="vt_sp_filter")
            purpose_list = ["All"] + sorted(df["Purpose"].dropna().unique().tolist()) if "Purpose" in df.columns else ["All"]
            sel_purpose  = fc3.selectbox("Purpose:", purpose_list, key="vt_purpose_filter")

            filtered = df.copy()
            if search_v and "Client Name" in filtered.columns:
                filtered = filtered[filtered["Client Name"].str.contains(search_v, case=False, na=False)]
            if sel_sp != "All" and "Salesperson" in filtered.columns:
                filtered = filtered[filtered["Salesperson"] == sel_sp]
            if sel_purpose != "All" and "Purpose" in filtered.columns:
                filtered = filtered[filtered["Purpose"] == sel_purpose]

            # Stats
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📋 Total Visits",    len(df))
            c2.metric("🏢 Unique Clients",  df["Client Name"].nunique() if "Client Name" in df.columns else 0)
            c3.metric("📅 This Month",      len(df[df["Visit Date"].dt.month == datetime.now().month]) if "Visit Date" in df.columns else 0)
            c4.metric("✅ Positive Outcome",len(df[df["Outcome"].str.contains("Positive|Order|Payment", na=False)]) if "Outcome" in df.columns else 0)

            st.markdown("<br>", unsafe_allow_html=True)
            st.dataframe(filtered.sort_values("Visit Date", ascending=False) if "Visit Date" in filtered.columns else filtered,
                         use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(filtered)} of {len(df)} visits")

            csv = filtered.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download CSV", data=csv,
                               file_name="client_visits.csv", mime="text/csv", key="dl_visits")

    # ── TAB 3: Follow-ups Due ─────────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">⏰ Follow-ups Due</div>', unsafe_allow_html=True)

        # Overdue
        overdue = get_overdue_followups()
        if not overdue.empty:
            st.markdown(f'<div class="alert-red">🚨 {len(overdue)} OVERDUE follow-up(s)!</div>', unsafe_allow_html=True)
            st.dataframe(overdue[["Visit Date","Client Name","Purpose","Outcome","Next Follow-up Date","Next Action","Salesperson"]].sort_values("Next Follow-up Date"),
                         use_container_width=True, hide_index=True)

        # Due in 7 days
        st.markdown("---")
        st.markdown("**⏰ Due in next 7 days:**")
        due_soon = get_followups_due(7)
        if due_soon.empty:
            st.markdown('<div class="alert-green">✅ No follow-ups due in next 7 days!</div>', unsafe_allow_html=True)
        else:
            for _, row in due_soon.iterrows():
                days_left = (row["Next Follow-up Date"] - pd.Timestamp.today().normalize()).days
                color = "alert-red" if days_left <= 1 else "alert-amber"
                st.markdown(
                    f'<div class="{color}">📅 <b>{row.get("Client Name","")}</b> — '
                    f'{row.get("Next Action","")} — '
                    f'Due: {row["Next Follow-up Date"].strftime("%d-%b-%Y")} '
                    f'({days_left} day{"s" if days_left!=1 else ""} left) — '
                    f'{row.get("Salesperson","")}</div>',
                    unsafe_allow_html=True
                )


# ════════════════════════════════════════════════════════════
# QUOTATION GENERATOR
# ════════════════════════════════════════════════════════════
def _generate_quotation_pdf(data: dict) -> bytes:
    """Exact Permaweld quotation format — Page1: content, Page2: T&C."""
    import io, os, re
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                    Paragraph, Spacer, PageBreak, Image)
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT

    buf    = io.BytesIO()
    M      = 15 * mm
    PW, PH = A4
    CW     = PW - 2 * M

    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=M, rightMargin=M,
                            topMargin=M, bottomMargin=M)

    CGRY  = colors.HexColor('#F5F5F5')
    CBDR  = colors.HexColor('#CCCCCC')
    CTOT  = colors.HexColor('#E8E8E8')
    BLACK = colors.black
    SCOL  = colors.HexColor('#607D8B')

    def S(name, sz=9, bold=False, italic=False,
          color=BLACK, align=TA_LEFT, lead=None):
        fn = 'Helvetica'
        if bold and italic: fn = 'Helvetica-BoldOblique'
        elif bold:          fn = 'Helvetica-Bold'
        elif italic:        fn = 'Helvetica-Oblique'
        return ParagraphStyle(name, fontName=fn, fontSize=sz,
                              textColor=color, alignment=align,
                              leading=lead or sz + 3)

    S_TITLE = S('TTL', 22, bold=True, italic=True)
    S_ADDR  = S('ADR',  8, lead=12)
    S_CADR  = S('CA',   8, lead=12)
    S_LBL   = S('LBL',  8, bold=True)
    S_VAL   = S('VAL',  8)
    S_TH    = S('TH',   8, bold=True, align=TA_CENTER)
    S_TD    = S('TD',   8, lead=11)
    S_TDB   = S('TDB',  8, bold=True)
    S_TOT   = S('TOT',  9, bold=True)
    S_TC_H  = S('TCH',  9, bold=True)
    S_TC    = S('TC',   8, lead=13)
    S_SC_H  = S('SCH',  9, bold=True, color=SCOL)
    S_SC    = S('SC',   8, lead=13)
    S_FTR   = S('FTR',  9, bold=True, align=TA_CENTER)

    def P(txt, sty=None): return Paragraph(str(txt), sty or S_VAL)

    def inr(v):
        try:    return f'Rs. {float(v):,.2f}'
        except: return 'Rs. 0.00'

    def esc(s):
        s = str(s)
        s = re.sub(r'&(?!amp;|lt;|gt;|nbsp;|#)', '&amp;', s)
        return s.replace('<', '&lt;').replace('>', '&gt;')

    def nopad():
        return [('LEFTPADDING',(0,0),(-1,-1),0),
                ('RIGHTPADDING',(0,0),(-1,-1),0),
                ('TOPPADDING',(0,0),(-1,-1),0),
                ('BOTTOMPADDING',(0,0),(-1,-1),0)]

    client   = data.get('client', {})
    items    = data.get('items', [])
    terms    = data.get('terms', [
        'Price: FOR To Your Works',
        'Tax: GST Extra @18% & HSN Code: 34031900',
        'Delivery: Within 20 days.',
        'Payment Terms:100% payment within 30 Days',
        'Discount: Not Applicable',
        'Packing & Forwarding Charge: Extra @ 2%',
        'Insurance to our account.',
        'Prices are valid for 30 days.',
        'Our Tin No. 29900405656 & GST No. 29AADCP6488R1Z9',
    ])
    scope    = data.get('scope', '')
    cstate   = client.get('state', 'Karnataka').strip()
    is_krnk  = cstate.lower() == 'karnataka'
    qno_ref  = data.get('quote_no', '')
    qdate    = data.get('quote_date', '')
    elements = []

    # ── HEADER: Quotation (left 42%) | Logo (right 58%) ───────────
    LW_h = CW * 0.42
    RW_h = CW * 0.58
    fmt_logo = r'C:\Users\rajpu\Desktop\permaweld_ai\permaweld_format_logo.png'
    _lw = RW_h - 4*mm
    _lh = _lw / 3.68
    logo_elem = (Image(fmt_logo, width=_lw, height=_lh)
                 if os.path.exists(fmt_logo)
                 else P('<b>PERMAWELD PVT. LTD.</b>',
                        S('LF', 14, bold=True, align=TA_CENTER)))
    hdr = Table([[P('Quotation', S_TITLE), logo_elem]], colWidths=[LW_h, RW_h])
    hdr.setStyle(TableStyle(nopad() + [
        ('VALIGN', (0,0),(-1,-1), 'MIDDLE'),
        ('ALIGN',  (1,0),(1,0),   'RIGHT'),
    ]))
    elements.append(hdr)
    elements.append(Spacer(1, 3*mm))

    # ── COMPANY ADDRESS ────────────────────────────────────────────
    comp = (
        'PERMAWELD PRIVATE LIMITED<br/>'
        'S. No.46, 473D/5A, 3rd Floor, 13th Cross Road,<br/>'
        'Yeshwanthpur Suburb 2nd Stage, Peenya Industrial<br/>'
        'Area, Phase IV, Peenya, Bangalore, Karnataka<br/>'
        'IN 560058<br/>'
        '<b>GSTIN :</b> 29AADCP6488R1Z9<br/>'
        '<b>State Name:</b> Karnataka &nbsp;&nbsp;<b>Code :</b> 29'
    )
    elements.append(P(comp, S_ADDR))
    elements.append(Spacer(1, 4*mm))

    # ── CUSTOMER ADDRESS | QUOTATION NO/DATE ──────────────────────
    cparts = ['<b>CUSTOMER ADDRESS</b>']
    if client.get('name'):
        cparts.append(f'<b>{esc(client["name"])}</b>')
    for ln in str(client.get('address', '')).split('\n'):
        if ln.strip(): cparts.append(esc(ln.strip()))
    cs = ', '.join(filter(None, [client.get('city',''), client.get('state','')]))
    if cs: cparts.append(esc(cs))
    cp = f'India {client.get("pincode","")}'.strip()
    if cp != 'India': cparts.append(esc(cp))
    if client.get('gstin'):
        cparts.append(f'<b>GSTIN :</b> {esc(client["gstin"])}')
    if client.get('state_code'):
        cparts.append(
            f'<b>State Name:</b> {esc(client.get("state",""))}'
            f' &nbsp;&nbsp;<b>Code :</b> {esc(client.get("state_code",""))}'
        )
    cust_w = CW * 0.60
    qno_w  = CW - cust_w
    cust_box = Table([[P('<br/>'.join(cparts), S_CADR)]], colWidths=[cust_w])
    cust_box.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('LEFTPADDING',   (0,0),(-1,-1), 5),
        ('RIGHTPADDING',  (0,0),(-1,-1), 5),
        ('TOPPADDING',    (0,0),(-1,-1), 4),
        ('BOTTOMPADDING', (0,0),(-1,-1), 4),
    ]))
    qno_t = Table([
        [P('<b>QUOTATION NO</b>',   S_LBL), P(esc(qno_ref), S_VAL)],
        [P('<b>QUOTATION DATE</b>', S_LBL), P(esc(qdate),   S_VAL)],
    ], colWidths=[qno_w * 0.52, qno_w * 0.48])
    qno_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,-1),  CGRY),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))
    cust_row = Table([[cust_box, qno_t]], colWidths=[cust_w, qno_w])
    cust_row.setStyle(TableStyle(nopad() + [
        ('VALIGN',       (0,0),(-1,-1), 'TOP'),
        ('RIGHTPADDING', (0,0),(0,0),   3),
    ]))
    elements.append(cust_row)
    elements.append(Spacer(1, 3*mm))

    # ── PLACE OF SUPPLY ────────────────────────────────────────────
    pos_t = Table(
        [[P('<b>PLACE OF SUPPLY</b>', S_LBL), P(esc(cstate), S_VAL)]],
        colWidths=[CW * 0.22, CW * 0.78]
    )
    pos_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('BACKGROUND',    (0,0),(0,0),   CGRY),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 3),
        ('BOTTOMPADDING', (0,0),(-1,-1), 3),
    ]))
    elements.append(pos_t)
    elements.append(Spacer(1, 3*mm))

    # ── ITEMS TABLE ────────────────────────────────────────────────
    C = [13*mm, 28*mm, 52*mm, 11*mm, 11*mm, 24*mm]
    ICOLS = C + [CW - sum(C)]
    irows = [[
        P('<b>S/N<br/>Number</b>',        S_TH),
        P('<b>Product</b>',               S_TH),
        P('<b>Description</b>',           S_TH),
        P('<b>Qty</b>',                   S_TH),
        P('<b>UOM</b>',                   S_TH),
        P('<b>Unit Price</b>',            S_TH),
        P('<b>Amount<br/>Before Tax</b>', S_TH),
    ]]
    subtotal = 0.0
    hsn_map  = {}
    for item in items:
        qty  = float(item.get('qty',  0) or 0)
        rate = float(item.get('rate', 0) or 0)
        amt  = qty * rate
        subtotal += amt
        hsn = str(item.get('hsn', ''))
        if hsn: hsn_map[hsn] = hsn_map.get(hsn, 0.0) + amt
        prod    = esc(item.get('product', ''))
        hsn_lbl = (f'<font size="6" color="grey">HSNAC: {esc(hsn)}</font>'
                   if hsn else '')
        p_cell  = P(f'{prod}<br/>{hsn_lbl}' if hsn_lbl else prod, S_TD)
        q_str   = str(int(qty)) if qty == int(qty) else f'{qty:.2f}'
        irows.append([
            P(esc(item.get('sn_no', '')), S_TD),
            p_cell,
            P(esc(item.get('description', '')), S_TD),
            P(q_str, S_TD),
            P(esc(item.get('uom', '')), S_TD),
            P(inr(rate), S_TD),
            P(inr(amt),  S_TD),
        ])
    items_t = Table(irows, colWidths=ICOLS, repeatRows=1)
    items_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),  CGRY),
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('VALIGN',        (0,0),(-1,-1), 'TOP'),
        ('ALIGN',         (0,0),(-1,0),  'CENTER'),
        ('ALIGN',         (3,1),(4,-1),  'CENTER'),
        ('ALIGN',         (5,1),(6,-1),  'RIGHT'),
        ('LEFTPADDING',   (0,0),(-1,-1), 3),
        ('RIGHTPADDING',  (0,0),(-1,-1), 3),
        ('TOPPADDING',    (0,0),(-1,-1), 2),
        ('BOTTOMPADDING', (0,0),(-1,-1), 2),
    ]))
    elements.append(items_t)
    elements.append(Spacer(1, 2*mm))

    # ── TOTALS ─────────────────────────────────────────────────────
    if is_krnk:
        cgst = subtotal * 0.09; sgst = subtotal * 0.09; tax_amt = cgst + sgst
    else:
        tax_amt = subtotal * 0.18; cgst = sgst = 0.0
    exact   = subtotal + tax_amt
    rounded = round(exact)
    rnd_off = rounded - exact
    tot_rows = [[P('Subtotal', S_VAL), P(inr(subtotal), S_VAL)]]
    if is_krnk:
        tot_rows += [[P('CGST', S_VAL), P(inr(cgst), S_VAL)],
                     [P('SGST', S_VAL), P(inr(sgst), S_VAL)]]
    else:
        tot_rows.append([P('IGST', S_VAL), P(inr(tax_amt), S_VAL)])
    tot_rows.append([P('Rounding Off', S_VAL), P(inr(rnd_off), S_VAL)])
    tot_rows.append([P('<b>Total</b>', S_TOT), P(f'<b>{inr(rounded)}</b>', S_TOT)])
    TW    = [38*mm, 30*mm]
    tot_t = Table(tot_rows, colWidths=TW)
    tot_t.setStyle(TableStyle([
        ('BOX',           (0,0),(-1,-1), 0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1), 0.3, CBDR),
        ('ALIGN',         (1,0),(1,-1),  'RIGHT'),
        ('BACKGROUND',    (0,-1),(-1,-1), CTOT),
        ('LEFTPADDING',   (0,0),(-1,-1), 4),
        ('RIGHTPADDING',  (0,0),(-1,-1), 4),
        ('TOPPADDING',    (0,0),(-1,-1), 2),
        ('BOTTOMPADDING', (0,0),(-1,-1), 2),
    ]))
    wrap = Table([[None, tot_t]], colWidths=[CW - sum(TW), sum(TW)])
    wrap.setStyle(TableStyle(nopad()))
    elements.append(wrap)
    elements.append(Spacer(1, 3*mm))

    # ── HSN / SAC TABLE ────────────────────────────────────────────
    if not hsn_map:
        hsn_map = {'34031900': subtotal}
    hsn_rows = [[
        P('<b>HSN/SAC</b>',                  S_TH),
        P('<b>Taxable Value</b>',            S_TH),
        P('<b>Integrated Tax<br/>Rate%</b>', S_TH),
        P('<b>Amount</b>',                   S_TH),
        P('<b>Total Tax Amount</b>',         S_TH),
    ]]
    tot_tv = tot_ta = 0.0
    for code, tv in hsn_map.items():
        ta = tv * 0.18
        tot_tv += tv; tot_ta += ta
        hsn_rows.append([P(esc(code),S_TD), P(inr(tv),S_TD),
                         P('18%',S_TD), P(inr(ta),S_TD), P(inr(ta),S_TD)])
    hsn_rows.append([
        P('<b>Total</b>', S_TDB), P(f'<b>{inr(tot_tv)}</b>', S_TDB),
        P('', S_TD),
        P(f'<b>{inr(tot_ta)}</b>', S_TDB), P(f'<b>{inr(tot_ta)}</b>', S_TDB),
    ])
    _p = [0.12, 0.22, 0.20, 0.22]
    HCOLS = [CW*p for p in _p] + [CW*(1-sum(_p))]
    hsn_t = Table(hsn_rows, colWidths=HCOLS, repeatRows=1)
    hsn_t.setStyle(TableStyle([
        ('BACKGROUND',    (0,0),(-1,0),   CGRY),
        ('BACKGROUND',    (0,-1),(-1,-1), CGRY),
        ('BOX',           (0,0),(-1,-1),  0.5, BLACK),
        ('INNERGRID',     (0,0),(-1,-1),  0.3, CBDR),
        ('ALIGN',         (0,0),(-1,0),   'CENTER'),
        ('ALIGN',         (1,1),(-1,-1),  'RIGHT'),
        ('LEFTPADDING',   (0,0),(-1,-1),  3),
        ('RIGHTPADDING',  (0,0),(-1,-1),  3),
        ('TOPPADDING',    (0,0),(-1,-1),  2),
        ('BOTTOMPADDING', (0,0),(-1,-1),  2),
    ]))
    elements.append(hsn_t)

    # ── PAGE 2: TERMS & CONDITIONS ─────────────────────────────────
    elements.append(PageBreak())
    elements.append(P('<b>TERMS &amp; CONDITIONS</b>', S_TC_H))
    elements.append(Spacer(1, 3*mm))
    for i, t in enumerate(terms, 1):
        elements.append(P(f'{i}.&nbsp;&nbsp;&nbsp;{esc(str(t))}', S_TC))
    elements.append(Spacer(1, 5*mm))

    if scope:
        elements.append(P('<b>SCOPE OF WORK</b>', S_SC_H))
        elements.append(Spacer(1, 3*mm))
        for ln in scope.split('\n'):
            if ln.strip():
                elements.append(P(esc(ln.strip()), S_SC))
        elements.append(Spacer(1, 8*mm))

    elements.append(P('<b>This is a Computer Generated Quotation</b>', S_FTR))

    doc.build(elements)
    return buf.getvalue()


def show_quotation():
    ph("📋 Quotation Generator", "Permaweld format — Professional PDF!")
    _q_role = st.session_state.get("role", "")
    # desk1 always Product, desk2 always Service, md can choose
    _q_forced = "Product" if _q_role == "desk1" else "Service" if _q_role == "desk2" else None

    # Load logo
    logo_b64 = ""
    for path in ["C:/Users/rajpu/Desktop/permaweld_ai/permaweld_logo.png", "C:/Users/rajpu/Desktop/permaweld_ai/assets/permaweld_logo.png"]:
        if os.path.exists(path):
            with open(path, "rb") as f:
                logo_b64 = base64.b64encode(f.read()).decode()
            break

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

    INDIAN_STATES_LIST = [
        "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh",
        "Goa","Gujarat","Haryana","Himachal Pradesh","Jharkhand","Karnataka",
        "Kerala","Madhya Pradesh","Maharashtra","Manipur","Meghalaya","Mizoram",
        "Nagaland","Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu","Telangana",
        "Tripura","Uttar Pradesh","Uttarakhand","West Bengal","Delhi",
        "Jammu and Kashmir","Puducherry","Chandigarh",
    ]

    HSN_CODES_MAP = {
        "OMEGA 51":"34031900","OMEGA 77":"34031900","OMEGA 85":"3403",
        "OMEGA 65":"3403","OMEGA 73":"3403","OMEGA 71":"3403",
        "MAGNA":"3403","TLV":"84818090","CTRL":"3403","VELPLEX":"34031900",
    }

    def _peek_quote_no():
        """Return next quote number WITHOUT saving — safe to call on every rerun."""
        import json as _j
        COUNTER = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quote_counter.json"
        try:
            if os.path.exists(COUNTER):
                with open(COUNTER, encoding='utf-8') as f: d = _j.load(f)
                num = d.get("last_num", 168) + 1
            else:
                num = 169
            return f"Q-{num}/{datetime.now().strftime('%m/%Y')}"
        except:
            return f"Q-169/{datetime.now().strftime('%m/%Y')}"

    def _commit_quote_no():
        """Increment and save counter — call ONLY when saving a quotation."""
        import json as _j
        COUNTER = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quote_counter.json"
        try:
            if os.path.exists(COUNTER):
                with open(COUNTER, encoding='utf-8') as f: d = _j.load(f)
                num = d.get("last_num", 168) + 1
            else:
                num = 169
            with open(COUNTER, "w", encoding='utf-8') as f: _j.dump({"last_num": num}, f)
            return f"Q-{num}/{datetime.now().strftime('%m/%Y')}"
        except:
            return f"Q-169/{datetime.now().strftime('%m/%Y')}"

    # Generate number once per session, not on every rerun
    if "q_pending_no" not in st.session_state:
        st.session_state["q_pending_no"] = _peek_quote_no()

    # Auto-switch to New Quotation tab when Edit is clicked
    if st.session_state.pop("_q_goto_new", False):
        st.markdown(
            '<script>setTimeout(function(){'
            'var t=window.parent.document.querySelectorAll("[data-testid=\"stTab\"]");'
            'if(t&&t.length>0)t[0].click();},400);</script>',
            unsafe_allow_html=True
        )

    # Show editing banner above tabs
    if st.session_state.get("_q_editing"):
        st.info(f"✏️ Editing: **{st.session_state['_q_editing']}** — fields pre-filled below. Change what you need and click Generate PDF.")

    tab1, tab2 = st.tabs(["📋 New Quotation", "📁 Past Quotations"])

    with tab1:
        st.markdown('<div class="section-header">📋 New Quotation — Permaweld Format</div>', unsafe_allow_html=True)

        # Load edit data if coming from Past Quotations
        _qed = st.session_state.pop("q_edit_data", None)
        if _qed:
            _qno_edit = _qed.get("quote_no","")
            st.session_state["_q_editing"] = _qno_edit

            # ── Client fields ──────────────────────────────
            st.session_state["q_cname"]  = _qed.get("client_name", _qed.get("client",""))
            st.session_state["q_caddr"]  = _qed.get("client_addr","")
            st.session_state["q_ccity"]  = _qed.get("client_city","")
            st.session_state["q_cpin"]   = _qed.get("client_pin","")
            st.session_state["q_cgstin"] = _qed.get("client_gstin","")
            st.session_state["q_cscode"] = _qed.get("client_state_code","")
            _qed_state = _qed.get("client_state", _qed.get("state","Karnataka"))
            if _qed_state in INDIAN_STATES_LIST:
                st.session_state["q_cstate"] = _qed_state

            # ── Date ────────────────────────────────────────
            _qed_d = _qed.get("date","")
            if _qed_d:
                try:
                    import datetime as _dt
                    _parsed = (_dt.datetime.strptime(str(_qed_d)[:10], "%Y-%m-%d").date()
                               if "-" in str(_qed_d)[:10]
                               else _dt.datetime.strptime(str(_qed_d)[:10], "%d/%m/%Y").date())
                    st.session_state["q_date"] = _parsed
                except Exception: pass

            # ── Category ────────────────────────────────────
            _items_ed = _qed.get("items", [])
            if _items_ed:
                _first_hsn = str(_items_ed[0].get("hsn",""))
                _cat_ed = "Service" if _first_hsn.startswith("9987") else "Product"
            else:
                _cat_ed = "Product"
            st.session_state["q_category"] = _cat_ed

            # ── Items / Service fields ───────────────────────
            if _items_ed:
                if _cat_ed == "Service":
                    _si = _items_ed[0]
                    st.session_state["q_svc"]     = _si.get("product","")
                    st.session_state["q_svcqty"]  = float(_si.get("qty", 1.0))
                    st.session_state["q_svcrate"] = float(_si.get("rate", 0.0))
                else:
                    st.session_state["perm_q_items"] = _items_ed

            # ── Terms & Scope ────────────────────────────────
            _terms_ed = _qed.get("terms", [])
            if _terms_ed:
                st.session_state["q_terms"] = "\n".join(_terms_ed)
            _scope_ed = _qed.get("scope","")
            if _scope_ed:
                st.session_state["q_scope"] = _scope_ed

        # Quote No | Category | Date | Valid till
        c1,c2,c3,c4 = st.columns(4)
        quote_no   = c1.text_input("🔢 Quotation No:", value=st.session_state.get("q_pending_no",""), key="q_no")
        if _q_forced:
            # Force category for desk1 (Product) and desk2 (Service)
            q_category = _q_forced
            st.session_state["q_category"] = _q_forced
            c2.info(f"Category: **{_q_forced}**")
        else:
            q_category = c2.selectbox("Category:", ["Product","Service"], key="q_category")
        quote_date = c3.date_input("📅 Date:", key="q_date")
        c4.info(f"Valid till: {(quote_date + timedelta(days=30)).strftime('%d/%m/%Y')}")

        st.markdown("---")
        st.markdown("**🏢 Customer Details:**")
        c1,c2 = st.columns(2)
        with c1:
            client_name     = client_selectbox("Company Name *", "q_cname")
            client_addr     = st.text_area("Address", placeholder="S/331 Batlagundu Road\nSample Town - 560001\nDindigul DT", height=80, key="q_caddr")
            client_city     = st.text_input("City", placeholder="Dindigul", key="q_ccity")
        with c2:
            client_state    = st.selectbox("State *", INDIAN_STATES_LIST, index=22, key="q_cstate")
            client_pin      = st.text_input("Pincode", placeholder="560001", key="q_cpin")
            client_gstin    = st.text_input("Customer GSTIN", placeholder="29AAAAA0000A1Z5", key="q_cgstin")
            client_state_code = st.text_input("State Code", placeholder="33", key="q_cscode")

        is_igst = client_state.strip() != "Karnataka"
        if is_igst:
            st.markdown('<div class="alert-amber">🌐 Outside Karnataka → <b>IGST @18%</b></div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-green">📍 Karnataka → <b>CGST 9% + SGST 9%</b></div>', unsafe_allow_html=True)

        # Show Service section if Service category selected
        q_svc_type = ""; q_svc_qty = 0.0; q_svc_rate = 0.0
        if q_category == "Service":
            st.markdown("**🔧 Service Details:**")
            c1,c2,c3 = st.columns(3)
            q_svc_type = c1.text_input("Service Type:", placeholder="Energy Audit / AMC", key="q_svc")
            q_svc_qty  = c2.number_input("Quantity:", min_value=0.0, value=1.0, step=1.0, key="q_svcqty")
            q_svc_rate = c3.number_input("Rate (Rs):", min_value=0.0, value=0.0, step=500.0, key="q_svcrate")
            q_svc_amt  = q_svc_qty * q_svc_rate
            st.caption(f"Service Amount: {fmt_inr(q_svc_amt, exact=True)}")

        st.markdown("---")
        if q_category == "Product":
            st.markdown("**📦 Items:**")
        else:
            # Service: skip items table, use empty list for totals
            items = []

        if q_category == "Product" and "perm_q_items" not in st.session_state:
            st.session_state["perm_q_items"] = [
                {"sn_no":"P-0014","product":"Omega 85",
                 "description":"Super Shear Stable High Performance Grease",
                 "qty":1.0,"uom":"KG","hsn":"3403","rate":0.0}
            ]

        if q_category == "Product":
            items = st.session_state["perm_q_items"]
            to_remove = []

            # Load products from stock
            prods = []
            try:
                from utils.stock_loader import get_product_list as _gpl
                prods = _gpl()
            except: pass

            for i, item in enumerate(items):
                st.markdown(f"**Item {i+1}:**")
                c1,c2,c3 = st.columns([2,3,1])
                sn_no   = c1.text_input("Part No:", value=item.get("sn_no",""), key=f"qi_sn_{i}", placeholder="P-0014")
                prod_opts = ["-- Type manually --"] + prods
                prod_sel  = c2.selectbox("Product:", prod_opts, key=f"qi_prod_{i}")
                if c3.button("🗑️", key=f"qi_rem_{i}") and len(items) > 1:
                    to_remove.append(i); continue

                c4,c5,c6,c7,c8 = st.columns([3,3,1,1,2])
                if prod_sel != "-- Type manually --":
                    product = prod_sel
                else:
                    product = c4.text_input("Name:", value=item.get("product",""), key=f"qi_pname_{i}", placeholder="Omega 85")

                description = c5.text_input("Description:", value=item.get("description",""), key=f"qi_desc_{i}")
                qty   = c6.number_input("Qty:", value=float(item.get("qty",1)), min_value=0.0, step=0.5, key=f"qi_qty_{i}")
                uom   = c7.selectbox("UOM:", ["KG","LITRE","NOS","SET","PACK","MTR"], key=f"qi_uom_{i}")
                rate  = c8.number_input("Rate (Rs):", value=float(item.get("rate",0)), min_value=0.0, step=100.0, key=f"qi_rate_{i}")

                c9,c10 = st.columns([2,5])
                auto_hsn = HSN_CODES_MAP.get((product or "").upper(), "34031900")
                hsn  = c9.text_input("HSN/SAC:", value=item.get("hsn", auto_hsn), key=f"qi_hsn_{i}")
                c10.caption(f"Amount: Rs. {qty * rate:,.2f}")

                items[i] = {
                    "sn_no":product if prod_sel=="-- Type manually --" else sn_no,
                    "product":product if prod_sel=="-- Type manually --" else prod_sel,
                    "description":description,
                    "qty":qty,"uom":uom,"hsn":hsn,"rate":rate,
                }
                items[i]["sn_no"] = sn_no
                st.markdown("---")

            for idx in reversed(to_remove):
                items.pop(idx)
            st.session_state["perm_q_items"] = items

            c1,c2 = st.columns(2)
            if c1.button("➕ Add Item", key="q_add"):
                st.session_state["perm_q_items"].append(
                    {"sn_no":"","product":"","description":"","qty":1.0,"uom":"KG","hsn":"34031900","rate":0.0}
                )
                st.rerun()
            add_pf = c2.checkbox("Add P&F Charges (2%)", key="q_pf")
        else:
            add_pf = False

        # Totals preview
        if q_category == "Service":
            subtotal = q_svc_qty * q_svc_rate
        else:
            subtotal = sum(float(i.get("qty",0)) * float(i.get("rate",0)) for i in items)
        pf_amt    = subtotal * 0.02 if add_pf else 0
        sub_final = subtotal + pf_amt

        # GST based on state
        if is_igst:
            igst_amt  = sub_final * 0.18
            gst_amt   = igst_amt
            cgst_amt  = 0.0; sgst_amt = 0.0
            grand     = round(sub_final + gst_amt)
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("Subtotal",    f"Rs. {sub_final:,.2f}")
            if add_pf: c2.metric("P&F (2%)", f"Rs. {pf_amt:,.2f}")
            c3.metric("IGST (18%)",  f"Rs. {igst_amt:,.2f}")
            c4.metric("Grand Total", f"Rs. {grand:,}")
        else:
            cgst_amt  = sub_final * 0.09
            sgst_amt  = sub_final * 0.09
            gst_amt   = cgst_amt + sgst_amt
            grand     = round(sub_final + gst_amt)
            c1,c2,c3,c4,c5 = st.columns(5)
            c1.metric("Subtotal",    f"Rs. {sub_final:,.2f}")
            if add_pf: c2.metric("P&F (2%)", f"Rs. {pf_amt:,.2f}")
            c3.metric("CGST (9%)",   f"Rs. {cgst_amt:,.2f}")
            c4.metric("SGST (9%)",   f"Rs. {sgst_amt:,.2f}")
            c5.metric("Grand Total", f"Rs. {grand:,}")

        st.markdown("---")
        terms_text = st.text_area("Terms & Conditions (one per line):",
                                   value="\n".join(QUOTE_TERMS_DEFAULT), height=150, key="q_terms")
        scope_text = st.text_area("Scope of Work / Notes:", height=70, key="q_scope",
                                   placeholder="Email Enquiry Dt: 06.03.2023\nNote: Price quoted as per last PO.")

        if st.button("📄 Generate PDF Quotation", type="primary", use_container_width=True, key="q_generate"):
            if not client_name:
                st.error("⚠️ Customer name required!")
            elif subtotal == 0:
                st.error("⚠️ Add at least one item with price!")
            else:
                try:
                    import reportlab
                except ImportError:
                    st.error("❌ ReportLab not installed! Run: pip install reportlab")
                    st.stop()

                with st.spinner("Generating PDF..."):
                    try:
                        if q_category == "Service":
                            final_items = [{
                                "sn_no":      "S-001",
                                "product":    q_svc_type or "Service",
                                "description":q_svc_type or "Service / Consultancy",
                                "qty":        float(q_svc_qty),
                                "uom":        "NOS",
                                "hsn":        "998719",
                                "rate":       float(q_svc_rate),
                            }]
                            if add_pf:
                                final_items.append({
                                    "sn_no":"P-0000056","product":"P&F/Freight Charges",
                                    "description":"Freight Charges","qty":1.0,"uom":"PACK",
                                    "hsn":"998549","rate":round(pf_amt,2),
                                })
                        else:
                            final_items = list(items)
                            if add_pf:
                                final_items.append({
                                    "sn_no":"P-0000056","product":"P&F/Freight Charges",
                                    "description":"Freight Charges","qty":1.0,"uom":"PACK",
                                    "hsn":"998549","rate":round(pf_amt,2),
                                })

                        pdf_data = _generate_quotation_pdf({
                            "quote_no":   quote_no,
                            "quote_date": quote_date.strftime("%d/%m/%Y"),
                            "items":      final_items,
                            "client": {
                                "name":       client_name,
                                "address":    client_addr,
                                "city":       client_city,
                                "state":      client_state,
                                "pincode":    client_pin,
                                "gstin":      client_gstin,
                                "state_code": client_state_code,
                            },
                            "terms": [t.strip() for t in terms_text.split("\n") if t.strip()],
                            "scope": scope_text,
                        })

                        # Save to folder
                        QUOTE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations"
                        os.makedirs(QUOTE_DIR, exist_ok=True)
                        safe = client_name[:20].replace(" ","_")
                        fname = f"Quotation_{quote_no.replace('/','_')}_{safe}.pdf"
                        fpath = os.path.join(QUOTE_DIR, fname)
                        with open(fpath,"wb") as f: f.write(pdf_data)

                        # Save log
                        import json as _j
                        QUOTE_LOG = os.path.join(QUOTE_DIR, "quote_log.json")
                        log = []
                        try:
                            if os.path.exists(QUOTE_LOG):
                                with open(QUOTE_LOG, encoding='utf-8') as f: log = _j.load(f)
                        except: pass
                        log.append({
                            "quote_no":         quote_no,
                            "date":             str(quote_date),
                            "category":         q_category,
                            "client":           client_name,
                            "client_name":      client_name,
                            "client_addr":      client_addr,
                            "client_city":      client_city,
                            "client_state":     client_state,
                            "client_pin":       client_pin,
                            "client_gstin":     client_gstin,
                            "client_state_code":client_state_code,
                            "state":            client_state,
                            "items":            final_items,
                            "is_igst":          is_igst,
                            "add_pf":           add_pf,
                            "subtotal":         float(sub_final),
                            "gst_amt":          float(gst_amt),
                            "grand_total":      int(grand),
                            "terms":            [t.strip() for t in terms_text.split("\n") if t.strip()],
                            "scope":            scope_text,
                            "file":             fname,
                            "created_at":       datetime.now().strftime("%Y-%m-%d %H:%M"),
                            "saved_by":         _q_role,
                        })
                        with open(QUOTE_LOG,"w", encoding='utf-8') as f: _j.dump(log, f, indent=2)

                        # Commit counter and reset for next quotation
                        _commit_quote_no()
                        st.session_state.pop("q_pending_no", None)
                        st.session_state.pop("_q_editing", None)

                        st.download_button(
                            f"📥 Download PDF — {quote_no}",
                            data=pdf_data,
                            file_name=fname,
                            mime="application/pdf",
                            use_container_width=True,
                            key="q_dl_pdf"
                        )
                        st.success(f"✅ PDF ready! Grand Total: Rs. {grand:,}")
                        st.session_state["perm_q_items"] = [
                            {"sn_no":"","product":"","description":"","qty":1.0,"uom":"KG","hsn":"34031900","rate":0.0}
                        ]
                    except Exception as e:
                        st.error(f"PDF Error: {e}")
                        import traceback; st.code(traceback.format_exc())

    with tab2:
        st.markdown('<div class="section-header">📁 Past Quotations</div>', unsafe_allow_html=True)
        import json as _j, glob as _g
        QUOTE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations"
        QUOTE_LOG = os.path.join(QUOTE_DIR, "quote_log.json")
        try:
            if os.path.exists(QUOTE_LOG):
                with open(QUOTE_LOG, encoding='utf-8') as f: log = _j.load(f)

                # Filter by role: desk1 sees Product, desk2 sees Service, md sees all
                def _q_detect_cat(q):
                    """Detect category for old entries that may not have 'category' field."""
                    if "category" in q:
                        return q["category"]
                    items = q.get("items", [])
                    if items and str(items[0].get("hsn","")).startswith("9987"):
                        return "Service"
                    return "Product"

                if _q_forced:
                    log = [q for q in log if
                           q.get("saved_by","") == _q_role or
                           (not q.get("saved_by") and _q_detect_cat(q) == _q_forced) or
                           (not q.get("saved_by") and _q_role == "desk2" and not q.get("category") and not q.get("items"))]

                if not log:
                    st.info("No quotations yet.")
                else:
                    c1,c2,c3 = st.columns(3)
                    c1.metric("Total", len(log))
                    c2.metric("Total Value", fmt_inr(sum(q.get("grand_total",0) for q in log)))
                    c3.metric("Clients", len(set(q.get("client","") for q in log)))
                    st.markdown("<br>", unsafe_allow_html=True)
                    search_q = st.text_input("🔍 Search:", key="q_hist_srch")
                    for qi, q in enumerate(reversed(log[-30:])):
                        if search_q and search_q.lower() not in q.get("client","").lower() \
                                    and search_q not in q.get("quote_no",""):
                            continue
                        _qno_safe = str(q.get('quote_no','')).replace('/','_').replace(' ','_')
                        with st.expander(f"📋 {q.get('quote_no','')} — {q.get('client','')} — Rs. {q.get('grand_total',0):,.0f}"):
                            # Info row
                            c1,c2,c3,c4 = st.columns(4)
                            c1.markdown(f"**Date:** {q.get('date','')}")
                            c2.markdown(f"**Client:** {q.get('client','')}")
                            c3.markdown(f"**State:** {q.get('state','')}")
                            c4.markdown(f"**Total:** Rs. {q.get('grand_total',0):,.0f}")

                            fpath = os.path.join(QUOTE_DIR, q.get("file",""))

                            # Action buttons
                            ba1, ba2, ba3 = st.columns(3)

                            # Download — regenerate PDF in new format from stored data
                            _dl_items = q.get("items", [])
                            # Fallback for old Service logs with empty items
                            if not _dl_items and q.get("subtotal", 0) > 0:
                                _dl_items = [{
                                    "sn_no":      "S-001",
                                    "product":    "Service / Consultancy",
                                    "description":"Service / Consultancy",
                                    "qty":        1.0,
                                    "uom":        "NOS",
                                    "hsn":        "998719",
                                    "rate":       float(q.get("subtotal", 0)),
                                }]
                            _dl_data = {
                                "quote_no":   q.get("quote_no", ""),
                                "quote_date": (lambda d: (
                                    __import__('datetime').datetime.strptime(d[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
                                    if d and len(d) >= 10 and "-" in d[:10] else d
                                ))(q.get("date", "")),
                                "items":      _dl_items,
                                "client": {
                                    "name":       q.get("client_name", q.get("client", "")),
                                    "address":    q.get("client_addr", ""),
                                    "city":       q.get("client_city", ""),
                                    "state":      q.get("client_state", q.get("state", "")),
                                    "pincode":    q.get("client_pin", ""),
                                    "gstin":      q.get("client_gstin", ""),
                                    "state_code": q.get("client_state_code", ""),
                                },
                                "terms": q.get("terms", []),
                                "scope": q.get("scope", ""),
                            }
                            try:
                                _dl_pdf = _generate_quotation_pdf(_dl_data)
                            except Exception as _e:
                                _dl_pdf = open(fpath,"rb").read() if os.path.exists(fpath) else b""
                            if _dl_pdf:
                                ba1.download_button("📥 Download PDF", data=_dl_pdf,
                                                    file_name=q.get("file","q.pdf"),
                                                    mime="application/pdf",
                                                    key=f"dl_q_{qi}_{_qno_safe}")

                            # Edit — load into New Quotation form
                            if ba2.button("✏️ Edit", key=f"edit_q_{qi}_{_qno_safe}", use_container_width=True):
                                # Store edit data and switch to New Quotation tab
                                st.session_state["q_edit_data"]  = q
                                st.session_state["q_pending_no"] = q.get("quote_no","")
                                st.session_state["_q_goto_new"]  = True
                                st.rerun()

                            # Delete with confirmation
                            if ba3.button("🗑️ Delete", key=f"del_q_{qi}_{_qno_safe}", use_container_width=True):
                                st.session_state[f"_qdel_confirm_{qi}"] = True

                            if st.session_state.get(f"_qdel_confirm_{qi}"):
                                st.warning(f"Delete **{q.get('quote_no','')}**? This cannot be undone.")
                                cc1, cc2 = st.columns(2)
                                if cc1.button("✅ Yes, Delete", key=f"qdel_yes_{qi}_{_qno_safe}", use_container_width=True):
                                    # Remove from log
                                    updated_log = [
                                        l for l in log
                                        if not (l.get("quote_no") == q.get("quote_no") and
                                                l.get("created_at") == q.get("created_at"))
                                    ]
                                    with open(QUOTE_LOG,"w", encoding='utf-8') as _f: _j.dump(updated_log, _f, indent=2)
                                    # Delete PDF file
                                    if os.path.exists(fpath):
                                        try: os.remove(fpath)
                                        except: pass
                                    st.session_state.pop(f"_qdel_confirm_{qi}", None)
                                    st.success("Deleted!")
                                    st.rerun()
                                if cc2.button("❌ Cancel", key=f"qdel_no_{qi}_{_qno_safe}", use_container_width=True):
                                    st.session_state.pop(f"_qdel_confirm_{qi}", None)
                                    st.rerun()
            else:
                st.info("No quotations yet.")
        except Exception as e:
            st.error(f"Error: {e}")


# ════════════════════════════════════════════════════════════
# BACKUP SYSTEM
# ════════════════════════════════════════════════════════════
def show_backup():
    ph("💾 Backup System", "Auto + Manual backup of all Excel files")

    try:
        from backup_system import run_backup, list_backups, get_backup_stats, restore_backup
    except Exception as e:
        st.error(f"Backup system load error: {e}")
        return

    # ── Stats ─────────────────────────────────────────────────
    stats = get_backup_stats()
    c1,c2,c3,c4,c5 = st.columns(5)
    c1.metric("💾 Total Backups",  stats["total_backups"])
    c2.metric("🕐 Latest Backup",  stats["latest_backup"])
    c3.metric("📦 Total Size",     f"{stats['total_size_mb']} MB")
    c4.metric("🤖 Auto Backups",   stats["auto_count"])
    c5.metric("👤 Manual Backups", stats["manual_count"])
    st.markdown("<br>", unsafe_allow_html=True)

    tab1, tab2, tab3 = st.tabs(["💾 Backup Now","📋 Backup History","🔄 Restore"])

    # ── TAB 1: Backup Now ─────────────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">💾 Create Backup Now</div>', unsafe_allow_html=True)

        # Files list
        st.markdown("**Files that will be backed up:**")
        files = [
            "📊 sales_data.xlsx — Sales Register",
            "💳 billing_data.xlsx — Billing Records",
            "⚠️ outstanding_data.xlsx — Outstanding",
            "📝 tender_data.xlsx — Tender Register",
            "📦 stock_data.xlsx — Stock Register",
            "📋 stock_entries.xlsx — Stock Entries Log",
            "💰 finance_data.xlsx — Finance Data",
            "👥 users.json — User Accounts",
            "📋 login_history.json — Login History",
        ]
        c1,c2 = st.columns(2)
        for i, f in enumerate(files):
            if i % 2 == 0: c1.caption(f"✅ {f}")
            else:          c2.caption(f"✅ {f}")

        st.markdown("<br>", unsafe_allow_html=True)

        if st.button("💾 Create Manual Backup Now", use_container_width=True,
                     type="primary", key="backup_now"):
            with st.spinner("Creating backup..."):
                try:
                    result = run_backup(backup_type="manual")
                    if result["status"] in ["success","partial"]:
                        st.success(f"✅ Backup created! {result['files_backed_up']} files backed up")
                        if result["files_failed"] > 0:
                            st.warning(f"⚠️ {result['files_failed']} files not found (may not exist yet)")
                        st.caption(f"Saved to: {result['zip_path']}")

                        # Download option
                        if os.path.exists(result["zip_path"]):
                            with open(result["zip_path"], "rb") as f:
                                st.download_button(
                                    "📥 Download Backup ZIP",
                                    data=f,
                                    file_name=os.path.basename(result["zip_path"]),
                                    mime="application/zip",
                                    use_container_width=True,
                                    key="dl_backup"
                                )
                    else:
                        st.error("❌ Backup failed!")
                except Exception as e:
                    st.error(f"Error: {e}")

        st.markdown("---")
        st.markdown("**⏰ Auto Backup Setup:**")
        st.info("Daily automatic backup at 11:00 PM via Windows Task Scheduler")
        st.code("Run as Administrator: setup_backup_scheduler.bat", language="bash")
        st.caption(f"Backup location: C:\\Users\\rajpu\\Desktop\\permaweld_ai\\backups\\")
        st.caption("Keeps last 30 days backups automatically")

    # ── TAB 2: Backup History ─────────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">📋 Backup History</div>', unsafe_allow_html=True)

        backups = list_backups()
        if not backups:
            st.info("No backups found. Create your first backup!")
        else:
            # Filter
            c1,c2 = st.columns(2)
            btype_filter = c1.selectbox("Type:", ["All","auto","manual"], key="bk_type_filter")
            show_n       = c2.selectbox("Show:", [10,20,30,"All"], key="bk_show_n")

            filtered = backups
            if btype_filter != "All":
                filtered = [b for b in filtered if b["type"] == btype_filter]
            if show_n != "All":
                filtered = filtered[:int(show_n)]

            for b in filtered:
                icon = "🤖" if b["type"] == "auto" else "👤"
                with st.expander(f"{icon} {b['date']} {b['time']} — {b['size_kb']} KB", expanded=False):
                    c1,c2,c3 = st.columns(3)
                    c1.markdown(f"**Type:** {b['type'].title()}")
                    c2.markdown(f"**Size:** {b['size_kb']} KB")
                    c3.markdown(f"**Date:** {b['date']} {b['time']}")

                    col1, col2 = st.columns(2)
                    # Download
                    if col1.button("📥 Download", key=f"dl_{b['name']}", use_container_width=True):
                        try:
                            with open(b["path"], "rb") as f:
                                st.download_button(
                                    "📥 Click to Download",
                                    data=f,
                                    file_name=b["name"],
                                    mime="application/zip",
                                    key=f"dl2_{b['name']}"
                                )
                        except Exception as e:
                            st.error(f"Error: {e}")

                    # Restore
                    if col2.button("🔄 Restore", key=f"rst_{b['name']}", use_container_width=True):
                        st.session_state[f"confirm_restore_{b['name']}"] = True

                    if st.session_state.get(f"confirm_restore_{b['name']}"):
                        st.markdown(f'<div class="alert-red">⚠️ This will overwrite current data with backup from {b["date"]}!</div>', unsafe_allow_html=True)
                        ca,cb = st.columns(2)
                        if ca.button("✅ Yes, Restore!", key=f"yes_rst_{b['name']}", use_container_width=True, type="primary"):
                            with st.spinner("Restoring..."):
                                result = restore_backup(b["path"])
                                if result["status"] in ["success","partial"]:
                                    st.success(f"✅ Restored {len(result['restored'])} files!")
                                    st.cache_data.clear()
                                    del st.session_state[f"confirm_restore_{b['name']}"]
                                    st.rerun()
                                else:
                                    st.error(f"❌ Restore failed: {result.get('error','')}")
                        if cb.button("❌ Cancel", key=f"no_rst_{b['name']}", use_container_width=True):
                            del st.session_state[f"confirm_restore_{b['name']}"]
                            st.rerun()

            st.caption(f"Showing {len(filtered)} of {len(backups)} backups")

    # ── TAB 3: Restore ────────────────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">🔄 Restore from Backup</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="alert-amber">⚠️ <b>Warning:</b> Restoring will overwrite current data with backup data. Always create a fresh backup before restoring!</div>', unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)

        backups = list_backups()
        if not backups:
            st.info("No backups available to restore.")
        else:
            options = {f"{b['date']} {b['time']} ({b['type']}) — {b['size_kb']} KB": b["path"]
                      for b in backups}
            sel = st.selectbox("Select backup to restore:", list(options.keys()), key="restore_sel")

            if st.button("🔄 Restore Selected Backup", use_container_width=True,
                         type="primary", key="restore_btn"):
                st.session_state["confirm_main_restore"] = True

            if st.session_state.get("confirm_main_restore"):
                st.markdown(f'<div class="alert-red">🚨 Are you sure? Current data will be replaced!</div>', unsafe_allow_html=True)
                ca,cb = st.columns(2)
                if ca.button("✅ Yes, Restore Now!", key="yes_main_rst",
                             use_container_width=True, type="primary"):
                    with st.spinner("Restoring backup..."):
                        result = restore_backup(options[sel])
                        if result["status"] in ["success","partial"]:
                            st.success(f"✅ Restore complete! {len(result['restored'])} files restored.")
                            st.cache_data.clear()
                            del st.session_state["confirm_main_restore"]
                            st.rerun()
                        else:
                            st.error(f"❌ Restore failed: {result.get('error','')}")
                if cb.button("❌ Cancel", key="no_main_rst", use_container_width=True):
                    del st.session_state["confirm_main_restore"]
                    st.rerun()


def show_users():
    ph("👥 User Management","Add, edit, delete users — MD only")

    global USERS

    INDIAN_STATES = [
        "Andhra Pradesh","Arunachal Pradesh","Assam","Bihar","Chhattisgarh",
        "Goa","Gujarat","Haryana","Himachal Pradesh","Jharkhand","Karnataka",
        "Kerala","Madhya Pradesh","Maharashtra","Manipur","Meghalaya","Mizoram",
        "Nagaland","Odisha","Punjab","Rajasthan","Sikkim","Tamil Nadu","Telangana",
        "Tripura","Uttar Pradesh","Uttarakhand","West Bengal","Delhi",
        "Jammu and Kashmir","Puducherry","Chandigarh",
    ]
    ROLE_OPTIONS = {
        "md":    "👑 Demo Person 02 — All access",
        "desk1": "📦 Desk1 — Sales",
        "desk2": "📝 Desk2 — Tender",
        "desk3": "💳 Desk3 — Accounts",
        "desk4": "🏭 Desk4 — Stock",
    }

    tab1, tab2, tab3, tab4, tab5 = st.tabs(["👥 All Users","➕ Add User","✏️ Edit User","🔐 Change Password","📋 Login History"])

    # ── TAB 1: All Users ──────────────────────────────────────
    with tab1:
        st.markdown('<div class="section-header">👥 Current Users</div>', unsafe_allow_html=True)

        for username, info in USERS.items():
            c1,c2,c3,c4,c5 = st.columns([2,2,2,2,1])
            c1.markdown(f"**{username}**")
            c2.markdown(f"{info.get('name','')}")
            c3.markdown(f"{ROLE_OPTIONS.get(info.get('role',''),'')}")
            c4.markdown(f"{info.get('desk','')}")

            # Delete button — MD cannot be deleted
            if username != "md":
                if c5.button("🗑️", key=f"del_{username}", help=f"Delete {username}"):
                    st.session_state[f"confirm_del_{username}"] = True

            # Confirm delete
            if st.session_state.get(f"confirm_del_{username}"):
                st.markdown(f'<div class="alert-red">⚠️ <b>{username}</b> — confirm delete?</div>', unsafe_allow_html=True)
                ca,cb = st.columns(2)
                if ca.button("✅ Yes, Delete", key=f"yes_del_{username}", use_container_width=True, type="primary"):
                    USERS.pop(username, None)
                    _save_users(USERS)
                    del st.session_state[f"confirm_del_{username}"]
                    st.success(f"✅ {username} deleted!")
                    st.rerun()
                if cb.button("❌ Cancel", key=f"no_del_{username}", use_container_width=True):
                    del st.session_state[f"confirm_del_{username}"]
                    st.rerun()
            st.markdown("---")

        st.caption(f"Total users: {len(USERS)}")

    # ── TAB 2: Add User ───────────────────────────────────────
    with tab2:
        st.markdown('<div class="section-header">➕ Add New User</div>', unsafe_allow_html=True)
        with st.form("add_user_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                new_username = st.text_input("👤 Username *", placeholder="e.g. john / ravi / sales1")
                new_name     = st.text_input("📛 Full Name *", placeholder="e.g. Ravi Kumar")
                new_role     = st.selectbox("🎭 Role *", list(ROLE_OPTIONS.keys()),
                                            format_func=lambda x: ROLE_OPTIONS[x])
            with c2:
                new_desk     = st.text_input("🏢 Desk/Department", placeholder="e.g. Sales / Accounts")
                new_pwd      = st.text_input("🔐 Password *", type="password", placeholder="Minimum 6 characters")
                conf_pwd     = st.text_input("🔐 Confirm Password *", type="password")

            if st.form_submit_button("✅ Add User", use_container_width=True, type="primary"):
                if not new_username or not new_name or not new_pwd:
                    st.error("⚠️ Username, Name and Password are required!")
                elif new_username in USERS:
                    st.error(f"❌ Username already exists!")
                elif len(new_pwd) < 6:
                    st.error("⚠️ Password must be at least 6 characters!")
                elif new_pwd != conf_pwd:
                    st.error("❌ Passwords do not match!")
                elif " " in new_username:
                    st.error("⚠️ Username cannot contain spaces!")
                else:
                    USERS[new_username] = {
                        "password": _hash(new_pwd),
                        "role":     new_role,
                        "name":     new_name,
                        "desk":     new_desk or ROLE_OPTIONS[new_role],
                    }
                    if _save_users(USERS):
                        st.success(f"✅ User '{new_username}' added successfully! Role: {ROLE_OPTIONS[new_role]}")
                    else:
                        st.error("❌ File save error! Check permissions.")

    # ── TAB 3: Edit User ──────────────────────────────────────
    with tab3:
        st.markdown('<div class="section-header">✏️ Edit User Details</div>', unsafe_allow_html=True)

        sel_edit = st.selectbox("👤 Select User:", list(USERS.keys()), key="edit_user_sel")

        if sel_edit:
            user_info = USERS[sel_edit]
            with st.form("edit_user_form", clear_on_submit=False):
                c1,c2 = st.columns(2)
                with c1:
                    new_username = st.text_input("👤 New Username",
                                                  value=sel_edit,
                                                  placeholder="New username...")
                    new_name     = st.text_input("📛 Full Name",
                                                  value=user_info.get("name",""),
                                                  placeholder="Full name")
                with c2:
                    new_role = st.selectbox("🎭 Role",
                                             list(ROLE_OPTIONS.keys()),
                                             index=list(ROLE_OPTIONS.keys()).index(user_info.get("role","desk1")),
                                             format_func=lambda x: ROLE_OPTIONS[x])
                    new_desk = st.text_input("🏢 Desk/Department",
                                              value=user_info.get("desk",""),
                                              placeholder="Department name")

                if st.form_submit_button("✅ Save Changes", use_container_width=True, type="primary"):
                    if not new_username or not new_name:
                        st.error("⚠️ Username and Name are required!")
                    elif " " in new_username:
                        st.error("⚠️ Username cannot contain spaces!")
                    elif new_username != sel_edit and new_username in USERS:
                        st.error(f"❌ Username already exists!")
                    else:
                        # MD username change — only MD can do it
                        if sel_edit == "md" and st.session_state.role != "md":
                            st.error("❌ Only MD can change MD's username!")
                        else:
                            # Save old password + role info
                            old_password = USERS[sel_edit]["password"]
                            old_role     = USERS[sel_edit]["role"]

                            # Delete old username entry
                            del USERS[sel_edit]

                            # Add with new username
                            USERS[new_username] = {
                                "password": old_password,
                                "role":     new_role if new_role else old_role,
                                "name":     new_name,
                                "desk":     new_desk or ROLE_OPTIONS.get(new_role, ""),
                            }
                            if _save_users(USERS):
                                st.success(f"✅ Updated! '{sel_edit}' → '{new_username}'")
                                if sel_edit == "md":
                                    st.warning("⚠️ MD username changed — please logout and login with new username!")
                                st.rerun()
                            else:
                                st.error("❌ Save failed!")

    # ── TAB 4: Change Password ────────────────────────────────
    with tab4:
        st.markdown('<div class="section-header">🔐 Change User Password</div>', unsafe_allow_html=True)

        sel_user = st.selectbox("👤 Select User:", list(USERS.keys()), key="pwd_change_user")

        with st.form("change_pwd_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            new_p  = c1.text_input("🔐 New Password *", type="password", placeholder="Minimum 6 characters")
            conf_p = c2.text_input("🔐 Confirm Password *", type="password")

            if st.form_submit_button("✅ Update Password", use_container_width=True, type="primary"):
                if not new_p or not conf_p:
                    st.error("⚠️ Please fill both fields!")
                elif len(new_p) < 6:
                    st.error("⚠️ Password must be at least 6 characters!")
                elif new_p != conf_p:
                    st.error("❌ Passwords do not match!")
                else:
                    USERS[sel_user]["password"] = _hash(new_p)
                    if _save_users(USERS):
                        st.success(f"✅ {sel_user}'s password updated successfully!")
                    else:
                        st.error("❌ Save failed!")

        st.markdown("---")
        st.caption("• User must logout and login again after password change")
        st.caption(f"• Users file: `{USERS_FILE}`")

    # ── TAB 5: Login History ──────────────────────────────────
    with tab5:
        st.markdown('<div class="section-header">📋 Login History</div>', unsafe_allow_html=True)

        history = _load_login_history()

        if not history:
            st.info("No records yet — No login history yet.")
        else:
            # Reverse — latest first
            history_rev = list(reversed(history))

            # Filters
            fc1,fc2,fc3 = st.columns(3)
            users_list  = ["All"] + sorted(list(set(h["username"] for h in history)))
            status_list = ["All","success","failed"]
            sel_user_h  = fc1.selectbox("User:", users_list, key="hist_user")
            sel_status_h= fc2.selectbox("Status:", status_list, key="hist_status")
            show_n      = fc3.selectbox("Show:", [25,50,100,200,"All"], key="hist_n")

            # Apply filters
            filtered = history_rev
            if sel_user_h != "All":
                filtered = [h for h in filtered if h["username"] == sel_user_h]
            if sel_status_h != "All":
                filtered = [h for h in filtered if h["status"] == sel_status_h]
            if show_n != "All":
                filtered = filtered[:int(show_n)]

            # Stats
            total_logins  = len([h for h in history if h["status"]=="success"])
            failed_logins = len([h for h in history if h["status"]=="failed"])
            unique_users  = len(set(h["username"] for h in history))

            c1,c2,c3,c4 = st.columns(4)
            c1.metric("📊 Total Logins",   total_logins)
            c2.metric("❌ Failed Attempts", failed_logins,
                      delta_color="inverse" if failed_logins>0 else "normal")
            c3.metric("👥 Unique Users",   unique_users)
            c4.metric("📋 Total Records",  len(history))

            st.markdown("<br>", unsafe_allow_html=True)

            # Show as table
            if filtered:
                df_hist = pd.DataFrame(filtered)

                # Style — success green, failed red
                def color_status(val):
                    if val == "success": return "✅ Success"
                    elif val == "failed": return "❌ Failed"
                    return val

                df_hist["status"] = df_hist["status"].apply(color_status)

                show_cols = [c for c in ["timestamp","date","time","username","name","role","status"] if c in df_hist.columns]
                df_show   = df_hist[show_cols].copy()
                df_show.columns = [c.replace("_"," ").title() for c in show_cols]

                st.dataframe(df_show, use_container_width=True, hide_index=True, height=400)
                st.caption(f"Showing {len(filtered)} records")

                # Export
                csv = df_show.to_csv(index=False).encode("utf-8")
                st.download_button(
                    "⬇️ Download Login History CSV",
                    data=csv, file_name="login_history.csv",
                    mime="text/csv", key="dl_hist"
                )

            # Alert — too many failed attempts
            failed_recent = [h for h in history_rev[:20] if h["status"]=="failed"]
            if len(failed_recent) >= 3:
                st.markdown(f'<div class="alert-red">🚨 Warning: {len(failed_recent)} failed login attempts in last 20 records!</div>', unsafe_allow_html=True)

            # Clear history option
            st.markdown("---")
            if st.button("🗑️ Clear All History", key="clear_hist", type="secondary"):
                st.session_state["confirm_clear_hist"] = True
            if st.session_state.get("confirm_clear_hist"):
                st.markdown('<div class="alert-amber">⚠️ All login history will be deleted!</div>', unsafe_allow_html=True)
                ca,cb = st.columns(2)
                if ca.button("✅ Yes, Clear All", key="yes_clear_hist", use_container_width=True, type="primary"):
                    try:
                        with open(LOGIN_HISTORY_FILE, "w", encoding='utf-8') as f:
                            json.dump([], f)
                        st.success("✅ History cleared!")
                        del st.session_state["confirm_clear_hist"]
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")
                if cb.button("❌ Cancel", key="no_clear_hist", use_container_width=True):
                    del st.session_state["confirm_clear_hist"]
                    st.rerun()


def _send_whatsapp(phone: str, message: str) -> tuple:
    """Send WhatsApp message via pywhatkit. Returns (success, error_msg)."""
    try:
        import pywhatkit
        # sendwhatmsg_instantly sends immediately (WhatsApp Web must be logged in)
        pywhatkit.sendwhatmsg_instantly(phone, message, wait_time=12, tab_close=True)
        return True, ""
    except Exception as e:
        return False, str(e)


def _report_send_ui(tab_key: str, report_name: str, gen_fn, report_icon: str = "📄"):
    """Reusable UI block: Generate PDF → Download → Email → WhatsApp"""
    from agents.gmail_agent import GmailAccount, is_authenticated, ACCOUNT_LABELS

    st.markdown(f'<div class="section-header">{report_icon} {report_name}</div>', unsafe_allow_html=True)

    # ── Step 1: Generate ──────────────────────────────────────
    if st.button(f"⬇️ Generate {report_name}", use_container_width=True,
                  type="primary", key=f"gen_{tab_key}"):
        with st.spinner(f"📄 Generating {report_name}..."):
            try:
                from utils.pdf_generator import PermaweldPDFGenerator
                path = gen_fn(PermaweldPDFGenerator())
                st.session_state[f"pdf_path_{tab_key}"] = path
                st.success(f"✅ {report_name} ready!")
            except Exception as e:
                st.error(f"Generation error: {e}")

    pdf_path = st.session_state.get(f"pdf_path_{tab_key}", "")

    if pdf_path and os.path.exists(pdf_path):
        fname = os.path.basename(pdf_path)
        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()

        # ── Step 2: Download ──────────────────────────────────
        st.download_button(f"📥 Download {report_name}", data=pdf_bytes,
                            file_name=fname, mime="application/pdf",
                            use_container_width=True, key=f"dl_{tab_key}")

        st.markdown("---")
        ec1, wc1 = st.columns(2)

        # ── Step 3: Email with PDF ────────────────────────────
        with ec1:
            st.markdown("**📧 Send via Email**")
            role = st.session_state.role

            # Account selector
            connected = [r for r in (["md","desk1","desk2","desk3"] if role=="md" else [role])
                         if is_authenticated(r)]
            if not connected:
                st.warning("⚠️ No Gmail account connected. Go to Gmail section to connect.")
            else:
                acc_opts = {ACCOUNT_LABELS.get(r,r): r for r in connected}
                sel_acc  = st.selectbox("Send from:", list(acc_opts.keys()),
                                         key=f"email_acc_{tab_key}")
                to_email = st.text_input("To (email):", placeholder="manager@company.com",
                                          key=f"to_email_{tab_key}")
                email_note = st.text_area("Additional note (optional):",
                                           placeholder="Please find attached the report...",
                                           height=60, key=f"enote_{tab_key}")

                if st.button("📤 Send Email with PDF", use_container_width=True,
                              type="primary", key=f"send_email_{tab_key}"):
                    if not to_email or "@" not in to_email:
                        st.error("⚠️ Enter a valid email address!")
                    else:
                        with st.spinner("📤 Sending email with PDF attachment..."):
                            try:
                                acc = GmailAccount(acc_opts[sel_acc])
                                date_str = __import__("datetime").datetime.now().strftime("%d %B %Y")
                                subject  = f"Permaweld — {report_name} | {date_str}"
                                body_html = f"""
<html><body style="font-family:Arial,sans-serif;max-width:600px">
  <div style="background:#1B5E20;padding:15px;border-radius:8px 8px 0 0">
    <h3 style="color:white;margin:0">Permaweld Pvt Ltd</h3>
    <p style="color:#A5D6A7;font-size:12px;margin:3px 0">Industrial Energy Solutions | 36+ Years</p>
  </div>
  <div style="padding:20px;border:1px solid #e0e0e0;border-top:none">
    <p>Dear Sir/Ma'am,</p>
    <p>Please find attached the <b>{report_name}</b> as on <b>{date_str}</b>.</p>
    {f'<p>{email_note}</p>' if email_note else ''}
    <p>This is an auto-generated report from Permaweld AI Dashboard.</p>
    <br>
    <p>Regards,<br><b>Permaweld Team</b></p>
  </div>
</body></html>"""
                                sent = acc.send_report_email(to_email, subject, body_html, [pdf_path])
                                if sent:
                                    st.success(f"✅ Email sent to **{to_email}** with PDF!")
                                else:
                                    st.error("❌ Email send failed. Check Gmail connection.")
                            except Exception as e:
                                st.error(f"Email error: {e}")

        # ── Step 4: WhatsApp ──────────────────────────────────
        with wc1:
            st.markdown("**📱 Send via WhatsApp**")
            st.markdown('<div class="alert-amber">📌 WhatsApp Web must be open & logged in on this PC</div>', unsafe_allow_html=True)
            wa_phone = st.text_input("WhatsApp No. (with country code):",
                                      placeholder="+919876543210",
                                      key=f"wa_phone_{tab_key}")
            wa_note  = st.text_area("Message:",
                                     value=f"Hi, Please find the {report_name} from Permaweld AI Dashboard. Date: {__import__('datetime').datetime.now().strftime('%d %B %Y')}",
                                     height=80, key=f"wa_msg_{tab_key}")

            st.markdown('<div style="padding:8px;background:#E8F5E9;border-radius:4px;font-size:12px">📝 <b>Note:</b> WhatsApp text message will be sent. For the PDF file, download it and share manually on WhatsApp.</div>', unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

            if st.button("📱 Send WhatsApp Message", use_container_width=True,
                          key=f"send_wa_{tab_key}"):
                if not wa_phone or not wa_phone.startswith("+"):
                    st.error("⚠️ Enter phone with country code: e.g. +919876543210")
                else:
                    with st.spinner("📱 Opening WhatsApp Web..."):
                        ok, err = _send_whatsapp(wa_phone, wa_note)
                        if ok:
                            st.success(f"✅ WhatsApp message sent to {wa_phone}!")
                            st.info("💡 Now share the downloaded PDF file on WhatsApp manually.")
                        else:
                            st.error(f"❌ WhatsApp error: {err}")
                            st.info("💡 Make sure WhatsApp Web is open and logged in on this computer.")
    else:
        st.info(f"👆 Click 'Generate {report_name}' to create the PDF first.")


def show_pdf(df1=None):
    ph("📄 PDF Reports & Send", "Generate, Download, Email & WhatsApp — Stock, Dispatch, Billing")

    tab_stock, tab_disp, tab_bill, tab_full, tab_client, tab_monthly = st.tabs([
        "📦 Stock Report", "🚚 Dispatch Report", "💳 Billing Report",
        "📊 Full Report", "👤 Client Report", "📅 Monthly Report"
    ])

    # ── TAB: STOCK ────────────────────────────────────────────
    with tab_stock:
        st.markdown("**Stock status — All categories (OMEGA, CTRL, TLV) + OOS + Low Stock + Dispatch Log**")
        _report_send_ui("stock", "Stock Report", lambda g: g.generate_stock_report(), "📦")

    # ── TAB: DISPATCH ─────────────────────────────────────────
    with tab_disp:
        st.markdown("**Complete dispatch log — Product, Quantity, Customer, Courier, Date**")
        _report_send_ui("dispatch", "Dispatch Report", lambda g: g.generate_dispatch_report(), "🚚")

    # ── TAB: BILLING ──────────────────────────────────────────
    with tab_bill:
        st.markdown("**Billing & Outstanding — Month-wise, client-wise, top outstanding clients**")
        _report_send_ui("billing", "Billing Report", lambda g: g.generate_billing_report(), "💳")

    # ── TAB: FULL ─────────────────────────────────────────────
    with tab_full:
        st.markdown('<div class="section-header">📊 Complete Business Report</div>', unsafe_allow_html=True)
        st.markdown("Sales + Billing + Tender + Stock — all in one PDF")
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("⬇️ Generate Full Report", use_container_width=True, type="primary", key="pdf_full"):
            with st.spinner("📄 Generating PDF..."):
                try:
                    from utils.pdf_generator import PermaweldPDFGenerator
                    path = PermaweldPDFGenerator().generate_full_report()
                    with open(path, "rb") as f:
                        st.download_button("📥 Download Full Report", data=f,
                            file_name=os.path.basename(path), mime="application/pdf",
                            use_container_width=True, key="dl_full")
                    st.success("✅ PDF ready!")
                except Exception as e: st.error(f"Error: {e}")

    # ── TAB: CLIENT ───────────────────────────────────────────
    with tab_client:
        st.markdown('<div class="section-header">👤 Client Report</div>', unsafe_allow_html=True)
        reg     = _load_register(sheet_name=_get_available_years()[-1])
        billing = load_billing()
        clients = []
        if "client_name" in reg.columns: clients += reg["client_name"].dropna().unique().tolist()
        if "client_name" in billing.columns: clients += billing["client_name"].dropna().unique().tolist()
        clients = sorted(list(set(clients)))
        sel_client = st.selectbox("Client:", ["Select..."] + clients, key="pdf_client")
        if sel_client != "Select..." and st.button("⬇️ Generate Client PDF", use_container_width=True, type="primary", key="pdf_client_btn"):
            with st.spinner(f"📄 {sel_client} report..."):
                try:
                    from utils.pdf_generator import PermaweldPDFGenerator
                    path = PermaweldPDFGenerator().generate_client_report(client_name=sel_client)
                    with open(path, "rb") as f:
                        st.download_button(f"📥 Download — {sel_client[:30]}", data=f,
                            file_name=os.path.basename(path), mime="application/pdf",
                            use_container_width=True, key="dl_client")
                    st.success("✅ PDF ready!")
                except Exception as e: st.error(f"Error: {e}")

    # ── TAB: MONTHLY ──────────────────────────────────────────
    with tab_monthly:
        st.markdown('<div class="section-header">📅 Monthly Report</div>', unsafe_allow_html=True)
        c1,c2 = st.columns(2)
        month_list = ["April","May","June","July","August","September","October","November","December","January","February","March"]
        sel_month = c1.selectbox("Month:", month_list, key="pdf_month")
        sel_year  = c2.selectbox("Year:", [2023,2024,2025,2026], index=2, key="pdf_year")
        if st.button("⬇️ Generate Monthly PDF", use_container_width=True, type="primary", key="pdf_monthly_btn"):
            with st.spinner(f"📄 {sel_month} {sel_year} report..."):
                try:
                    from utils.pdf_generator import PermaweldPDFGenerator
                    path = PermaweldPDFGenerator().generate_monthly_report(month=sel_month, year=sel_year)
                    with open(path, "rb") as f:
                        st.download_button(f"📥 Download — {sel_month} {sel_year}", data=f,
                            file_name=os.path.basename(path), mime="application/pdf",
                            use_container_width=True, key="dl_monthly")
                    st.success("✅ PDF ready!")
                except Exception as e: st.error(f"Error: {e}")

# ════════════════════════════════════════════════════════════
# DATA ENTRY — 5 Tabs
# ════════════════════════════════════════════════════════════
def show_data_entry():
    role = st.session_state.role
    ph("➕ Data Entry","Daily Updates — Sales, Billing, Tender, Stock, Outstanding")

    # Each role gets its own @st.fragment so only that section reruns on input
    if role == "desk1":
        @st.fragment
        def _entry_desk1():
            tabs = st.tabs(["📦 Sales Entry","📋 View Entries"])
            _sales_entry_tab(tabs[0])
            _view_entries_tab(tabs[1], show=["sales"])
        _entry_desk1()

    elif role == "desk2":
        @st.fragment
        def _entry_desk2():
            tabs = st.tabs(["📝 Tender Entry","📬 Submission Log","📋 View Entries"])
            _tender_entry_tab(tabs[0])
            _tender_submission_tab(tabs[1])
            _view_entries_tab(tabs[2], show=["tender"])
        _entry_desk2()

    elif role == "desk3":
        @st.fragment
        def _entry_desk3():
            tabs = st.tabs(["💳 Billing Entry","💸 Outstanding Update","📋 View Entries"])
            _billing_entry_tab(tabs[0])
            _outstanding_update_tab(tabs[1])
            _view_entries_tab(tabs[2], show=["billing"])
        _entry_desk3()

    elif role == "desk4":
        @st.fragment
        def _entry_desk4():
            tabs = st.tabs(["📥 Stock In","📤 Stock Dispatch","📋 View Entries"])
            _stock_in_tab(tabs[0])
            _stock_dispatch_tab(tabs[1])
            _view_entries_tab(tabs[2], show=["stock"])
        _entry_desk4()

    else:  # MD — show all tabs
        @st.fragment
        def _entry_md():
            tabs = st.tabs(["📦 Sales","💳 Billing","📝 Tender","📬 Submission",
                            "📥 Stock In","📤 Stock Out","💸 Outstanding","📋 View All"])
            _sales_entry_tab(tabs[0])
            _billing_entry_tab(tabs[1])
            _tender_entry_tab(tabs[2])
            _tender_submission_tab(tabs[3])
            _stock_in_tab(tabs[4])
            _stock_dispatch_tab(tabs[5])
            _outstanding_update_tab(tabs[6])
            _view_entries_tab(tabs[7], show=["sales","billing","tender","stock"])
        _entry_md()


# ── TENDER SUBMISSION LOG ─────────────────────────────────────
TENDER_SUBMISSION_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk2_tender\tender_submissions.xlsx"

def _tender_submission_tab(tab):
    with tab:
        st.markdown('<div class="section-header">📬 Tender Submission Log</div>', unsafe_allow_html=True)

        # ── Upcoming deadlines ────────────────────────────────
        try:
            if os.path.exists(TENDER_SUBMISSION_FILE):
                sub_df = _load_tender_sub_cached()
                if not sub_df.empty and "deadline" in sub_df.columns:
                    sub_df["deadline"] = pd.to_datetime(sub_df["deadline"], errors="coerce")
                    today  = pd.Timestamp.today().normalize()
                    soon   = sub_df[
                        (sub_df["deadline"] >= today) &
                        (sub_df["deadline"] <= today + pd.Timedelta(days=7)) &
                        (sub_df["submission_status"].astype(str).str.lower() != "submitted")
                    ] if "submission_status" in sub_df.columns else pd.DataFrame()

                    if not soon.empty:
                        st.markdown("**⏰ Upcoming Deadlines (Next 7 Days):**")
                        for _, row in soon.iterrows():
                            days_left = (row["deadline"] - today).days
                            color = "alert-red" if days_left <= 2 else "alert-amber"
                            st.markdown(
                                f'<div class="{color}">⏰ <b>{row.get("client_name","")}</b> — '
                                f'{row.get("tender_ref","")} — '
                                f'Deadline: {row["deadline"].strftime("%d-%b-%Y")} '
                                f'({days_left} day{"s" if days_left!=1 else ""} left)</div>',
                                unsafe_allow_html=True
                            )
                        st.markdown("<br>", unsafe_allow_html=True)
        except: pass

        # ── Add New Submission ────────────────────────────────
        with st.form("tender_submission_form", clear_on_submit=True):
            st.markdown("**📝 Log New Tender Submission:**")
            c1,c2 = st.columns(2)
            with c1:
                ts_date       = st.date_input("📅 Submission Date", key="ts_date")
                ts_client     = client_selectbox_form("🏢 Client Name *", "ts_client")
                ts_ref        = st.text_input("🔢 Tender Ref No", placeholder="REF/2025/001")
                ts_title      = st.text_input("📋 Tender Title", placeholder="Steam Trap Survey...")
                ts_value      = st.number_input("💰 Tender Value (Rs)", min_value=0.0, value=0.0, step=10000.0)
            with c2:
                ts_deadline   = st.date_input("⏰ Submission Deadline", key="ts_deadline")
                ts_status     = st.selectbox("✅ Submission Status", [
                    "Submitted", "Pending", "In Progress", "Late", "Cancelled"
                ])
                ts_mode       = st.selectbox("📮 Submission Mode", [
                    "Online Portal", "Email", "Physical", "Courier", "Hand Delivery"
                ])
                ts_submitted_by = st.text_input("👤 Submitted By", placeholder="Employee name")
                ts_remarks    = st.text_area("📝 Remarks", placeholder="Any notes...", height=68)

            if st.form_submit_button("✅ Save Submission", use_container_width=True, type="primary"):
                if not ts_client:
                    st.error("⚠️ Client name is required!")
                else:
                    try:
                        _save_tender_submission({
                            "Submission Date":  str(ts_date),
                            "Client Name":      ts_client,
                            "Tender Ref":       ts_ref,
                            "Tender Title":     ts_title,
                            "Tender Value":     ts_value,
                            "Deadline":         str(ts_deadline),
                            "Submission Status":ts_status,
                            "Submission Mode":  ts_mode,
                            "Submitted By":     ts_submitted_by,
                            "Remarks":          ts_remarks,
                            "Days to Deadline": (ts_deadline - ts_date).days,
                            "On Time":          "Yes" if ts_date <= ts_deadline else "No",
                        })
                        color = "alert-green" if ts_status == "Submitted" else "alert-amber"
                        st.markdown(
                            f'<div class="{color}">✅ Saved! <b>{ts_client}</b> — {ts_status} — '
                            f'Deadline: {ts_deadline.strftime("%d-%b-%Y")}</div>',
                            unsafe_allow_html=True
                        )
                        st.cache_data.clear()
                    except Exception as e:
                        st.error(f"Error: {e}")

        # ── View Submissions ──────────────────────────────────
        st.markdown("---")
        st.markdown('<div class="section-header">📋 All Submissions</div>', unsafe_allow_html=True)
        try:
            if os.path.exists(TENDER_SUBMISSION_FILE):
                sub_df = _load_tender_sub_cached()
                if not sub_df.empty:
                    # Filters
                    fc1,fc2,fc3 = st.columns(3)
                    status_opts = ["All"] + sub_df["Submission Status"].dropna().unique().tolist() if "Submission Status" in sub_df.columns else ["All"]
                    sel_status  = fc1.selectbox("Status:", status_opts, key="sub_status_f")
                    search_sub  = fc2.text_input("🔍 Search client:", key="sub_search")

                    filtered = sub_df.copy()
                    if sel_status != "All" and "Submission Status" in filtered.columns:
                        filtered = filtered[filtered["Submission Status"] == sel_status]
                    if search_sub and "Client Name" in filtered.columns:
                        filtered = filtered[filtered["Client Name"].str.contains(search_sub, case=False, na=False)]

                    # Stats
                    c1,c2,c3,c4 = st.columns(4)
                    c1.metric("📋 Total",     len(sub_df))
                    submitted = len(sub_df[sub_df["Submission Status"]=="Submitted"]) if "Submission Status" in sub_df.columns else 0
                    c2.metric("✅ Submitted", submitted)
                    pending   = len(sub_df[sub_df["Submission Status"].isin(["Pending","In Progress"])]) if "Submission Status" in sub_df.columns else 0
                    c3.metric("⏳ Pending",   pending, delta_color="inverse" if pending>0 else "normal")
                    ontime    = len(sub_df[sub_df["On Time"]=="Yes"]) if "On Time" in sub_df.columns else 0
                    c4.metric("⏰ On Time",   ontime)
                    st.markdown("<br>", unsafe_allow_html=True)

                    st.dataframe(filtered, use_container_width=True, hide_index=True)
                    st.caption(f"Showing {len(filtered)} of {len(sub_df)} records")

                    # Export
                    csv = sub_df.to_csv(index=False).encode("utf-8")
                    st.download_button("⬇️ Download Submissions CSV", data=csv,
                                       file_name="tender_submissions.csv",
                                       mime="text/csv", key="dl_submissions")
            else:
                st.info("No submissions logged yet. Add your first submission above!")
        except Exception as e:
            st.error(f"Load error: {e}")


def _save_tender_submission(data: dict):
    """Save tender submission to Excel"""
    import openpyxl
    sheet_name = "Submissions"
    columns = list(data.keys())

    if os.path.exists(TENDER_SUBMISSION_FILE):
        wb = openpyxl.load_workbook(TENDER_SUBMISSION_FILE)
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            ws.append(columns)
        else:
            ws = wb[sheet_name]
    else:
        os.makedirs(os.path.dirname(TENDER_SUBMISSION_FILE), exist_ok=True)
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.append(columns)

    ws.append([data.get(col, "") for col in columns])
    wb.save(TENDER_SUBMISSION_FILE)
# ── Duplicate Check Helpers ───────────────────────────────────
def _check_sales_duplicate(voucher_no: str, client_name: str, date: str) -> dict:
    """Check if sales entry already exists"""
    try:
        reg = _load_register(sheet_name=_get_available_years()[-1])
        if reg.empty: return {"found": False}

        matches = []
        # Check by voucher number
        if voucher_no and "voucher_no" in reg.columns:
            vch_match = reg[reg["voucher_no"].astype(str).str.strip().str.lower() == voucher_no.strip().lower()]
            if not vch_match.empty:
                matches.append(f"Voucher No '{voucher_no}' already exists!")

        # Check same client + date
        if client_name and "client_name" in reg.columns and "date" in reg.columns:
            reg["date"] = pd.to_datetime(reg["date"], errors="coerce")
            same_day = reg[
                (reg["client_name"].astype(str).str.lower() == client_name.lower()) &
                (reg["date"].dt.strftime("%Y-%m-%d") == str(date))
            ]
            if not same_day.empty:
                matches.append(f"Client '{client_name}' already has {len(same_day)} entry(ies) on {date}!")

        return {"found": len(matches) > 0, "messages": matches}
    except:
        return {"found": False}


def _check_billing_duplicate(invoice_no: str, client_name: str) -> dict:
    """Check if billing entry already exists"""
    try:
        billing = load_billing()
        if billing.empty: return {"found": False}

        matches = []
        # Check by invoice number
        if invoice_no and "invoice_no" in billing.columns:
            inv_match = billing[billing["invoice_no"].astype(str).str.strip().str.lower() == invoice_no.strip().lower()]
            if not inv_match.empty:
                matches.append(f"Invoice No '{invoice_no}' already exists!")

        return {"found": len(matches) > 0, "messages": matches}
    except:
        return {"found": False}


def _check_tender_duplicate(client_name: str, ref_no: str) -> dict:
    """Check if tender entry already exists"""
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if not frames: return {"found": False}
        tender_df = pd.concat(frames, ignore_index=True)

        matches = []
        if ref_no and "ref_no" in tender_df.columns:
            ref_match = tender_df[tender_df["ref_no"].astype(str).str.strip().str.lower() == ref_no.strip().lower()]
            if not ref_match.empty:
                matches.append(f"Ref No '{ref_no}' already exists!")

        if client_name and "client_name" in tender_df.columns:
            cl_match = tender_df[tender_df["client_name"].astype(str).str.lower() == client_name.lower()]
            if not cl_match.empty:
                matches.append(f"Client '{client_name}' already has {len(cl_match)} tender(s)!")

        return {"found": len(matches) > 0, "messages": matches}
    except:
        return {"found": False}


def _sales_entry_tab(tab):
    with tab:
        st.markdown('<div class="section-header">📦 New Sales Entry</div>', unsafe_allow_html=True)

        # ── Live duplicate check ──────────────────────────────
        c1,c2 = st.columns(2)
        check_voucher = c1.text_input("🔢 Voucher No (check duplicate):",
                                       placeholder="VCH/2025/001", key="se_vch_check")
        check_client  = client_selectbox("🏢 Client Name (check duplicate):", "se_cl_check", col=c2)
        if check_voucher or check_client:
            dup = _check_sales_duplicate(check_voucher, check_client, str(datetime.now().date()))
            if dup["found"]:
                for msg in dup["messages"]:
                    st.markdown(f'<div class="alert-amber">⚠️ Possible Duplicate: {msg}</div>',
                                unsafe_allow_html=True)
            else:
                st.markdown('<div class="alert-green">✅ No duplicate found — safe to enter!</div>',
                            unsafe_allow_html=True)

        st.markdown("---")

        # ── Entry Fields (live — no form, so GST calculates instantly) ──
        c1,c2 = st.columns(2)
        with c1:
            date        = st.date_input("📅 Date", key="se_date")
            client_name = client_selectbox("🏢 Client Name *", "se_cname")
            product     = st.text_input("📦 Product/Consignee", placeholder="OMEGA 85 / TLV Steam Trap", key="se_product")
            voucher_no  = st.text_input("🔢 Voucher No", placeholder="VCH/2025/001", key="se_voucher")
        with c2:
            salesperson = st.selectbox("👤 Salesperson",
                                       ["CM","PMB","Venu","Vijay","Sathya","Surender","Sarma","Krishna","CTRL","Other"],
                                       key="se_sp")
            narration   = st.text_input("📍 Narration/Location", placeholder="Location / Narration", key="se_narr")
            quantity    = st.number_input("🔢 Quantity", min_value=0.0, value=1.0, step=0.5, key="se_qty")
            rate        = st.number_input("💵 Rate (Rs)", min_value=0.0, value=0.0, step=100.0, key="se_rate")

        # ── Live GST Calculation ──────────────────────────────
        st.markdown("**🏷️ GST Calculation:**")
        try:
            from modules_data import INDIAN_STATES as _STATES
        except:
            _STATES = ["Karnataka","Andhra Pradesh","Tamil Nadu","Telangana","Maharashtra",
                       "Delhi","Gujarat","Rajasthan","West Bengal","Uttar Pradesh","Other"]

        c1,c2 = st.columns([3,1])
        state   = c1.selectbox("📍 State:", _STATES,
                               index=_STATES.index("Karnataka") if "Karnataka" in _STATES else 0,
                               key="se_state")
        gst_pct = c2.number_input("GST %:", min_value=0.0, max_value=28.0, value=18.0,
                                   step=0.5, key="se_gst_pct")

        value    = quantity * rate
        is_kar   = state.strip().lower() == "karnataka"
        half_pct = round(gst_pct / 2, 1)

        if is_kar:
            st.markdown('<div class="alert-green">📍 Karnataka → CGST + SGST</div>', unsafe_allow_html=True)
            cgst_amt = value * half_pct / 100
            sgst_amt = value * half_pct / 100
            gst_amt  = cgst_amt + sgst_amt
            grand    = value + gst_amt
            c1,c2,c3,c4,c5 = st.columns(5)
            c1.metric("💵 Value (Base)",      fmt_inr(value,    exact=True))
            c2.metric(f"CGST ({half_pct}%)",  fmt_inr(cgst_amt, exact=True))
            c3.metric(f"SGST ({half_pct}%)",  fmt_inr(sgst_amt, exact=True))
            c4.metric("GST Total",            fmt_inr(gst_amt,  exact=True))
            c5.metric("💰 Grand Total",       fmt_inr(grand,    exact=True))
            gst_type = "CGST+SGST"; igst_amt = 0.0
        else:
            st.markdown('<div class="alert-amber">🌐 Outside Karnataka → IGST</div>', unsafe_allow_html=True)
            igst_amt = value * gst_pct / 100
            gst_amt  = igst_amt
            grand    = value + gst_amt
            c1,c2,c3,c4 = st.columns(4)
            c1.metric("💵 Value (Base)",    fmt_inr(value,    exact=True))
            c2.metric(f"IGST ({gst_pct}%)", fmt_inr(igst_amt, exact=True))
            c3.metric("GST Total",          fmt_inr(gst_amt,  exact=True))
            c4.metric("💰 Grand Total",     fmt_inr(grand,    exact=True))
            gst_type = "IGST"; cgst_amt = 0.0; sgst_amt = 0.0

        st.markdown("---")

        if st.button("✅ Save Sales Entry", type="primary", use_container_width=True, key="se_save"):
            if not client_name:
                st.error("⚠️ Client name is required!")
            elif value <= 0:
                st.error("⚠️ Please enter Rate and Quantity — Value cannot be 0!")
            else:
                dup = _check_sales_duplicate(voucher_no, client_name, str(date))
                if dup["found"]:
                    for msg in dup["messages"]:
                        st.warning(f"⚠️ Warning: {msg} — Entry saved anyway.")
                try:
                    from utils.data_entry import add_sales_entry
                    save_data = {
                        "Date":        str(date),
                        "client name": client_name,
                        "Consignee":   product,
                        "Voucher No.": voucher_no,
                        "Narration":   narration,
                        "Quantity":    quantity,
                        "Rate":        rate,
                        "Value":       round(value, 2),
                        "State":       state,
                        "GST Type":    gst_type,
                        "GST %":       gst_pct,
                        "CGST Amt":    round(cgst_amt, 2),
                        "SGST Amt":    round(sgst_amt, 2),
                        "IGST Amt":    round(igst_amt, 2),
                        "GST Amount":  round(gst_amt, 2),
                        "Gross Total": round(grand, 2),
                        "Salesperson": salesperson,
                    }
                    if add_sales_entry(save_data):
                        st.success(
                            f"✅ Saved! {client_name} | "
                            f"Value: {fmt_inr(value, exact=True)} | "
                            f"GST: {fmt_inr(gst_amt, exact=True)} | "
                            f"Grand Total: {fmt_inr(grand, exact=True)}"
                        )
                        # Notify Desk 4 to verify stock
                        if product:
                            add_cross_notif(
                                from_desk="desk1", to_desks=["desk4"],
                                ntype="sale_dispatch",
                                title=f"📦 Sale Entry — {product}",
                                message=f"Desk 1 made a sale: {client_name} — {product} | Qty: {quantity} | Please check and update stock.",
                                data={"client": client_name, "product": product, "qty": quantity, "date": str(date)}
                            )
                        st.cache_data.clear()
                        for k in ["se_cname_dd","se_cname_new","se_product","se_voucher","se_narr",
                                  "se_cl_check_dd","se_cl_check_new","se_vch_check"]:
                            st.session_state.pop(k, None)
                        st.session_state["se_qty"]  = 1.0
                        st.session_state["se_rate"] = 0.0
                        st.rerun()
                    else:
                        st.error("❌ Save failed!")
                except Exception as e:
                    st.error(f"Error: {e}")


# ── BILLING ENTRY ─────────────────────────────────────────────
def _billing_entry_tab(tab):
    with tab:
        st.markdown('<div class="section-header">💳 New Billing Entry</div>', unsafe_allow_html=True)

        # Live duplicate check
        c1,c2 = st.columns(2)
        chk_inv = c1.text_input("🔢 Invoice No (check duplicate):",
                                  placeholder="INV/2025/001", key="be_inv_check")
        chk_cl  = client_selectbox("🏢 Company (check duplicate):", "be_cl_check", col=c2)
        if chk_inv or chk_cl:
            dup = _check_billing_duplicate(chk_inv, chk_cl)
            if dup["found"]:
                for msg in dup["messages"]:
                    st.markdown(f'<div class="alert-red">🚨 Duplicate Found: {msg}</div>',
                                unsafe_allow_html=True)
            else:
                st.markdown('<div class="alert-green">✅ No duplicate found — safe to enter!</div>',
                            unsafe_allow_html=True)

        st.markdown("---")
        with st.form("new_billing_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                b_date    = st.date_input("📅 Date", key="be_date")
                b_client  = client_selectbox_form("🏢 Company Name *", "be_client")
                b_po_no   = st.text_input("📋 PO No", placeholder="PO/2025/001")
                b_centre  = st.text_input("📍 Centre", placeholder="City / Location")
                b_invoice = st.text_input("🔢 Invoice No", placeholder="INV/2025/001")
                b_from    = st.date_input("📅 Job From Date", key="be_from")
                b_to      = st.date_input("📅 Job To Date", key="be_to")
            with c2:
                b_amount  = st.number_input("💰 Amount (without tax) Rs", min_value=0.0, value=0.0, step=1000.0)
                b_service = st.text_input("🔧 Type of Service", placeholder="Steam Trap Survey / Air Audit")
                b_exec_by = st.text_input("👤 Job Executed By", placeholder="Engineer name")
                b_days    = st.number_input("📅 No. of Days", min_value=0, value=1, step=1)
                b_status  = st.selectbox("💳 Payment Status", ["Pending","Received","Partial"])
                b_recv_dt = st.date_input("📅 Payment Received Date (if applicable)", key="be_recv")

            if st.form_submit_button("✅ Save Billing Entry", use_container_width=True, type="primary"):
                if not b_client:
                    st.error("⚠️ Company name is required!")
                else:
                    try:
                        from utils.data_entry import add_billing_entry
                        data = {
                            "Sl. No.": "", "Company": b_client, "PO No.": b_po_no,
                            "Centre": b_centre, "Invoice No.": b_invoice,
                            "Date": str(b_date), "Amount [without tax]": b_amount,
                            "Type of Service": b_service, "Job Executed By": b_exec_by,
                            "No. of Days": b_days, "Payment Status": b_status,
                            "From": str(b_from), "To": str(b_to),
                            "Payment Received Date": str(b_recv_dt) if b_status == "Received" else ""
                        }
                        if add_billing_entry(data):
                            st.success(f"✅ Billing saved! {b_client} | Rs {b_amount:,.0f} | {b_status}")
                            st.cache_data.clear()
                        else:
                            st.error("❌ Save failed!")
                    except Exception as e:
                        st.error(f"Error: {e}")


# ── TENDER ENTRY ──────────────────────────────────────────────
def _tender_entry_tab(tab):
    with tab:
        st.markdown('<div class="section-header">📝 New Tender Entry</div>', unsafe_allow_html=True)

        # Live duplicate check
        c1,c2 = st.columns(2)
        chk_cl  = client_selectbox("🏢 Client (check duplicate):", "te_cl_check", col=c1)
        chk_ref = c2.text_input("🔢 Ref No (check duplicate):",
                                  placeholder="REF/2025/001", key="te_ref_check")
        if chk_cl or chk_ref:
            dup = _check_tender_duplicate(chk_cl, chk_ref)
            if dup["found"]:
                for msg in dup["messages"]:
                    st.markdown(f'<div class="alert-amber">⚠️ Possible Duplicate: {msg}</div>',
                                unsafe_allow_html=True)
            else:
                st.markdown('<div class="alert-green">✅ No duplicate found — safe to enter!</div>',
                            unsafe_allow_html=True)

        st.markdown("---")
        with st.form("new_tender_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                t_date     = st.date_input("📅 Date", key="te_date")
                t_client   = client_selectbox_form("🏢 Client Name *", "te_client")
                t_product  = st.text_input("📦 Product/Service", placeholder="TLV Steam Trap Survey")
                t_value    = st.number_input("💰 Tender Value (Rs)", min_value=0.0, value=0.0, step=10000.0)
                t_ref_no   = st.text_input("🔢 Ref No", placeholder="REF/2025/001")
            with c2:
                t_qty      = st.number_input("🔢 Quantity", min_value=0.0, value=1.0, step=1.0)
                t_po_status= st.selectbox("📋 PO Status", ["Enquiry","Quoted","Order Received","PO Received","Cancelled"])
                t_po_no    = st.text_input("📋 PO Number", placeholder="PO/2025/001")
                t_po_date  = st.date_input("📅 PO Date", key="te_po_date")
                t_employee = st.selectbox("👤 Employee", ["CM","PMB","Venu","Vijay","Sathya","Surender","Sarma","Krishna","Other"])
                t_notes    = st.text_area("📝 Notes", placeholder="Additional notes...", height=80)

            if st.form_submit_button("✅ Save Tender Entry", use_container_width=True, type="primary"):
                if not t_client:
                    st.error("⚠️ Client name is required!")
                else:
                    try:
                        from utils.data_entry import add_tender_entry
                        data = {
                            "Date": str(t_date), "client_name": t_client,
                            "product": t_product, "tender_value": t_value,
                            "ref_no": t_ref_no, "quantity": t_qty,
                            "po_status": t_po_status, "po_number": t_po_no,
                            "po_date": str(t_po_date), "employee": t_employee,
                            "notes": t_notes
                        }
                        if add_tender_entry(data):
                            st.success(f"✅ Tender saved! {t_client} | Rs {t_value:,.0f} | {t_po_status}")
                            st.cache_data.clear()
                        else:
                            st.error("❌ Save failed!")
                    except Exception as e:
                        st.error(f"Error: {e}")


# ── STOCK IN ──────────────────────────────────────────────────
def _stock_in_tab(tab):
    with tab:
        st.markdown('<div class="section-header">📥 Stock In — New Stock Received</div>', unsafe_allow_html=True)

        # Current stock summary
        with st.expander("📊 Current Stock Summary", expanded=False):
            try:
                from utils.stock_loader import get_stock_summary
                summ = get_stock_summary()
                cats = summ.get("categories", {})
                if cats:
                    cols = st.columns(min(4, len(cats)))
                    for i, (cat, info) in enumerate(cats.items()):
                        cols[i % 4].metric(cat, f"Bal: {info['total_bal']:.0f}")
            except: st.info("Could not load stock data")

        with st.form("stock_in_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                si_date     = st.date_input("📅 Date", key="si_date")
                si_category = st.selectbox("🏷️ Category", [
                    "OMEGA","MAGNA","TLV","CTRL","NANO PAINT",
                    "VELPLEX","ADDITIVE","ZETA LUBE","TLV REPAIR KIT","Other"
                ])
                si_product  = st.text_input("📦 Product Name *", placeholder="OMEGA 85 / MAGNA 303...")
                si_pack     = st.text_input("📦 Pack/Size", placeholder="200L / 20L / 5KG")
            with c2:
                si_qty      = st.number_input("🔢 Quantity Received *", min_value=0.0, value=0.0, step=1.0)
                si_supplier = st.text_input("🏭 Supplier / Source", placeholder="Supplier name...")
                si_invoice  = st.text_input("🔢 Invoice/Bill No", placeholder="INV/2025/001")
                si_remarks  = st.text_area("📝 Remarks", placeholder="Notes...", height=80)

            if st.form_submit_button("✅ Save Stock In", use_container_width=True, type="primary"):
                if not si_product or si_qty <= 0:
                    st.error("⚠️ Product name and quantity are required!")
                else:
                    try:
                        _save_stock_entry("IN", {
                            "Date": str(si_date), "Category": si_category,
                            "Product": si_product, "Pack": si_pack,
                            "Qty In": si_qty, "Supplier": si_supplier,
                            "Invoice No": si_invoice, "Remarks": si_remarks,
                            "Type": "IN"
                        })
                        st.success(f"✅ Stock In saved! {si_product} — {si_qty} units added")
                        st.cache_data.clear()
                    except Exception as e:
                        st.error(f"Error: {e}")


# ── STOCK DISPATCH ────────────────────────────────────────────
def _stock_dispatch_tab(tab):
    with tab:
        st.markdown('<div class="section-header">📤 Stock Dispatch — Stock Dispatched</div>', unsafe_allow_html=True)

        with st.form("stock_dispatch_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                sd_date     = st.date_input("📅 Date", key="sd_date")
                sd_category = st.selectbox("🏷️ Category", [
                    "OMEGA","MAGNA","TLV","CTRL","NANO PAINT",
                    "VELPLEX","ADDITIVE","ZETA LUBE","TLV REPAIR KIT","Other"
                ])
                sd_product  = st.text_input("📦 Product Name *", placeholder="OMEGA 85 / MAGNA 303...")
                sd_client   = client_selectbox_form("🏢 Client/Party *", "sd_client")
                sd_place    = st.text_input("📍 Place/Location", placeholder="City / Location")
            with c2:
                sd_qty      = st.number_input("🔢 Quantity Dispatched *", min_value=0.0, value=0.0, step=1.0)
                sd_inv_no   = st.text_input("🔢 Invoice No", placeholder="INV/2025/001")
                sd_courier  = st.text_input("🚚 Courier/Transport", placeholder="DTDC / Self")
                sd_dkt      = st.text_input("🔢 Docket No", placeholder="DKT/001")
                sd_remarks  = st.text_area("📝 Remarks", placeholder="Notes...", height=80)

            if st.form_submit_button("✅ Save Dispatch", use_container_width=True, type="primary"):
                if not sd_product or not sd_client or sd_qty <= 0:
                    st.error("⚠️ Product, Client and Quantity are required!")
                else:
                    try:
                        _save_stock_entry("OUT", {
                            "Date": str(sd_date), "Category": sd_category,
                            "Product": sd_product, "Client": sd_client,
                            "Place": sd_place, "Qty Out": sd_qty,
                            "Invoice No": sd_inv_no, "Courier": sd_courier,
                            "Docket No": sd_dkt, "Remarks": sd_remarks,
                            "Type": "OUT"
                        })
                        st.success(f"✅ Dispatch saved! {sd_product} → {sd_client} — {sd_qty} units")
                        st.cache_data.clear()
                    except Exception as e:
                        st.error(f"Error: {e}")


# ── OUTSTANDING UPDATE ────────────────────────────────────────
def _outstanding_update_tab(tab):
    with tab:
        st.markdown('<div class="section-header">💸 Outstanding Update — Payment Received</div>', unsafe_allow_html=True)

        # Current outstanding summary
        billing = load_billing()
        if not billing.empty and "client_name" in billing.columns and "outstanding_amount" in billing.columns:
            pend = billing[pd.to_numeric(billing["outstanding_amount"], errors="coerce") > 0]
            if not pend.empty:
                st.markdown("**📋 Current Pending Clients:**")
                top_pend = pend.groupby("client_name")["outstanding_amount"].sum().nlargest(10)
                for cl, amt in top_pend.items():
                    st.markdown(f'<div class="alert-amber">⚠️ <b>{cl}</b> — Rs {float(amt):,.0f}</div>', unsafe_allow_html=True)
                st.markdown("<br>", unsafe_allow_html=True)

        with st.form("outstanding_update_form", clear_on_submit=True):
            c1,c2 = st.columns(2)
            with c1:
                ou_date     = st.date_input("📅 Payment Date", key="ou_date")
                # Client list from billing
                client_list = ["Select Client..."]
                if not billing.empty and "client_name" in billing.columns:
                    client_list += sorted(billing["client_name"].dropna().unique().tolist())
                ou_client   = st.selectbox("🏢 Client *", client_list)
                ou_inv_no   = st.text_input("🔢 Invoice No", placeholder="INV/2025/001")
            with c2:
                ou_amount   = st.number_input("💰 Amount Received (Rs) *", min_value=0.0, value=0.0, step=1000.0)
                ou_mode     = st.selectbox("💳 Payment Mode", ["NEFT","RTGS","Cheque","Cash","UPI","DD"])
                ou_ref      = st.text_input("🔢 Transaction / Cheque No", placeholder="TXN123456")
                ou_remarks  = st.text_area("📝 Remarks", placeholder="Notes...", height=60)

            if st.form_submit_button("✅ Save Payment Received", use_container_width=True, type="primary"):
                if ou_client == "Select Client..." or ou_amount <= 0:
                    st.error("⚠️ Client and amount are required!")
                else:
                    try:
                        _save_outstanding_update({
                            "Date": str(ou_date), "Client": ou_client,
                            "Invoice No": ou_inv_no, "Amount Received": ou_amount,
                            "Payment Mode": ou_mode, "Transaction No": ou_ref,
                            "Remarks": ou_remarks
                        })
                        st.success(f"✅ Payment saved! {ou_client} — Rs {ou_amount:,.0f} received via {ou_mode}")
                        st.cache_data.clear()
                    except Exception as e:
                        st.error(f"Error: {e}")


# ── VIEW ENTRIES ──────────────────────────────────────────────
def _view_entries_tab(tab, show=None):
    with tab:
        st.markdown('<div class="section-header">📋 Recent Entries</div>', unsafe_allow_html=True)
        show = show or ["sales","billing","tender","stock"]

        STOCK_FILE_LOG = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_entries.xlsx"
        OUT_FILE_LOG   = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\outstanding_entries.xlsx"

        if "sales" in show:
            try:
                from utils.data_entry import get_new_entries, SALES_FILE as DE_SALES_FILE
                df_s = get_new_entries(DE_SALES_FILE)
                st.markdown("**📦 Sales Entries:**")
                if df_s.empty: st.info("No new sales entries yet")
                else:
                    st.dataframe(df_s, use_container_width=True, hide_index=True)
                    st.caption(f"{len(df_s)} entries | Rs {pd.to_numeric(df_s.get('Gross Total', pd.Series()), errors='coerce').sum():,.0f}")
                st.markdown("---")
            except: pass

        if "billing" in show:
            try:
                from utils.data_entry import get_new_entries, BILLING_FILE
                df_b = get_new_entries(BILLING_FILE)
                st.markdown("**💳 Billing Entries:**")
                if df_b.empty: st.info("No new billing entries yet")
                else: st.dataframe(df_b, use_container_width=True, hide_index=True)
                st.markdown("---")
            except: pass

        if "tender" in show:
            try:
                from utils.data_entry import get_new_entries, TENDER_FILE
                df_t = get_new_entries(TENDER_FILE)
                st.markdown("**📝 Tender Entries:**")
                if df_t.empty: st.info("No new tender entries yet")
                else: st.dataframe(df_t, use_container_width=True, hide_index=True)
                st.markdown("---")
            except: pass

        if "stock" in show:
            st.markdown("**📦 Stock Entries:**")
            try:
                import openpyxl
                if os.path.exists(STOCK_FILE_LOG):
                    df_stk = pd.read_excel(STOCK_FILE_LOG, sheet_name="Stock Entries")
                    if not df_stk.empty:
                        # Filter last 30 days
                        df_stk["Date"] = pd.to_datetime(df_stk["Date"], errors="coerce")
                        recent = df_stk.tail(50)
                        # Color IN green, OUT red
                        st.dataframe(recent, use_container_width=True, hide_index=True)
                        in_qty  = pd.to_numeric(recent[recent["Type"]=="IN"].get("Qty In", pd.Series()), errors="coerce").sum()
                        out_qty = pd.to_numeric(recent[recent["Type"]=="OUT"].get("Qty Out", pd.Series()), errors="coerce").sum()
                        c1,c2 = st.columns(2)
                        c1.metric("📥 Total In",  f"{in_qty:.0f} units")
                        c2.metric("📤 Total Out", f"{out_qty:.0f} units")
                    else:
                        st.info("No stock entries yet")
                else:
                    st.info("No stock entries yet")
            except: st.info("Could not load stock entries")


# ── Helper: Save Stock Entry ──────────────────────────────────
def _save_stock_entry(entry_type: str, data: dict):
    import openpyxl
    from datetime import datetime

    file_path = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock\stock_entries.xlsx"
    sheet_name = "Stock Entries"

    columns = ["Date","Category","Product","Pack","Qty In","Qty Out",
               "Client","Place","Supplier","Invoice No","Courier",
               "Docket No","Remarks","Type","Saved At"]

    data["Saved At"] = str(datetime.now().strftime("%Y-%m-%d %H:%M"))

    if os.path.exists(file_path):
        wb = openpyxl.load_workbook(file_path)
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            ws.append(columns)
        else:
            ws = wb[sheet_name]
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.append(columns)

    row = [data.get(col, "") for col in columns]
    ws.append(row)
    wb.save(file_path)


# ── Helper: Save Outstanding Update ──────────────────────────
def _save_outstanding_update(data: dict):
    import openpyxl
    from datetime import datetime

    file_path  = r"C:\Users\rajpu\Desktop\permaweld_ai\data\desk3_accounts\outstanding_entries.xlsx"
    sheet_name = "Payment Updates"

    columns = ["Date","Client","Invoice No","Amount Received",
               "Payment Mode","Transaction No","Remarks","Saved At"]

    data["Saved At"] = str(datetime.now().strftime("%Y-%m-%d %H:%M"))

    if os.path.exists(file_path):
        wb = openpyxl.load_workbook(file_path)
        if sheet_name not in wb.sheetnames:
            ws = wb.create_sheet(sheet_name)
            ws.append(columns)
        else:
            ws = wb[sheet_name]
    else:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = sheet_name
        ws.append(columns)

    row = [data.get(col, "") for col in columns]
    ws.append(row)
    wb.save(file_path)

# ════════════════════════════════════════════════════════════
# STOCK
# ════════════════════════════════════════════════════════════

def _load_stock_txns():
    """Load stock transactions, using session state as short-term cache."""
    if "_stock_txns_cache" not in st.session_state:
        try:
            if os.path.exists(STOCK_TXN):
                with open(STOCK_TXN, encoding='utf-8') as _f: st.session_state["_stock_txns_cache"] = _json.load(_f)
            else:
                st.session_state["_stock_txns_cache"] = []
        except: st.session_state["_stock_txns_cache"] = []
    return st.session_state["_stock_txns_cache"]


def show_stock():
    ph("📦 Stock Intelligence", "Category-wise Stock — OMEGA | CTRL | MAGNA | TLV | VELPLEX")

    try:
        from utils.stock_loader import (load_stock_data, get_stock_summary,
                                        get_product_list, get_product_details,
                                        update_stock_dispatch, reset_cache,
                                        get_dispatch_df)
    except Exception as e:
        st.error(f"Stock loader error: {e}")
        return

    # ── Refresh ───────────────────────────────────────────────
    rc1, _ = st.columns([1, 6])
    if rc1.button("🔄 Refresh", key="stock_refresh"):
        reset_cache()
        st.session_state.pop("_stock_df", None)
        st.rerun()

    # ── Load data ─────────────────────────────────────────────
    df = st.session_state.get("_stock_df")
    if df is None or df.empty:
        df = load_stock_data()
        if not df.empty:
            st.session_state["_stock_df"] = df

    if df.empty:
        st.warning("No stock data found!")
        st.info("Make sure stock_data.xlsx exists in C:\\Users\\rajpu\\Desktop\\permaweld_ai\\data\\stock\\")
        return

    # Load dispatch sheet from Excel (live data)
    disp_df = get_dispatch_df()

    summary = get_stock_summary()
    cats    = summary.get("categories", {})

    # ── Category colour map ───────────────────────────────────
    CAT_COLORS = {
        "OMEGA":   ("#E8F5E9", "#2E7D32", "#1B5E20"),
        "CTRL":    ("#E3F2FD", "#1565C0", "#0D47A1"),
        "MAGNA":   ("#FFF3E0", "#E65100", "#BF360C"),
        "TLV":     ("#F3E5F5", "#6A1B9A", "#4A148C"),
        "VELPLEX": ("#FCE4EC", "#C62828", "#880E4F"),
    }
    CAT_ICONS = {
        "OMEGA": "🛢️", "CTRL": "🎨", "MAGNA": "⚙️", "TLV": "🔧", "VELPLEX": "🧪"
    }

    # ── KPI row ───────────────────────────────────────────────
    cs_num = pd.to_numeric(df.get("current_stock", pd.Series(dtype=float)), errors="coerce").fillna(0)
    total_prods  = len(df)
    total_in_stk = int((cs_num > 0).sum())
    total_oos    = int((cs_num <= 0).sum())
    total_bal    = cs_num.sum()

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("📦 Total Products", total_prods)
    k2.metric("✅ In Stock",       total_in_stk)
    k3.metric("❌ Out of Stock",   total_oos,  delta_color="inverse")
    k4.metric("📊 Total Balance",  f"{total_bal:,.0f}")
    k5.metric("🚚 Dispatch Records", len(disp_df) if not disp_df.empty else 0)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Category summary cards ────────────────────────────────
    st.markdown('<div class="section-header">📂 Category Overview</div>', unsafe_allow_html=True)
    cat_order = [c for c in ["OMEGA", "CTRL", "MAGNA", "TLV", "VELPLEX"]
                 if c in cats]
    cat_cols_ui = st.columns(len(cat_order))
    for i, cat in enumerate(cat_order):
        info  = cats[cat]
        bg, border, dark = CAT_COLORS.get(cat, ("#f8f8f8","#888","#333"))
        icon  = CAT_ICONS.get(cat, "📦")
        bal   = info.get("total_bal", info.get("total_qty", 0))
        oos_c = info.get("out_of_stock", 0)
        cnt   = info.get("count", 0)
        cat_cols_ui[i].markdown(f"""
        <div style="background:{bg};border:1.5px solid {border};border-radius:12px;
                    padding:14px 10px;text-align:center;">
          <div style="font-size:22px;">{icon}</div>
          <div style="font-size:13px;font-weight:700;color:{dark};margin:4px 0;">{cat}</div>
          <div style="font-size:22px;font-weight:800;color:{dark};">{bal:,.0f}</div>
          <div style="font-size:11px;color:{border};">{cnt} products</div>
          {"<div style='font-size:10px;color:#C62828;margin-top:2px;'>"+str(oos_c)+" out of stock</div>" if oos_c else ""}
        </div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Main tabs ─────────────────────────────────────────────
    tab_names = (["📊 Overview"] +
                 [f"{CAT_ICONS.get(c,'📦')} {c}" for c in cat_order] +
                 ["🚚 Dispatch Log", "📥 Stock IN", "📤 Stock OUT", "📄 Report"])
    tabs = st.tabs(tab_names)

    # ────────────────────────────────────────────────────────
    # TAB 0: OVERVIEW
    # ────────────────────────────────────────────────────────
    with tabs[0]:
        oc1, oc2 = st.columns(2)

        with oc1:
            # Pie — category balance
            pie_df = df.groupby("category")["current_stock"].apply(
                lambda x: pd.to_numeric(x, errors="coerce").fillna(0).sum()
            ).reset_index()
            pie_df.columns = ["Category", "Balance"]
            pie_df = pie_df[pie_df["Balance"] > 0]
            if not pie_df.empty:
                colors_pie = [CAT_COLORS.get(c, ("#ddd","#888","#333"))[1]
                              for c in pie_df["Category"]]
                fig = go.Figure(go.Pie(
                    labels=pie_df["Category"], values=pie_df["Balance"],
                    hole=0.52, marker=dict(colors=colors_pie,
                                          line=dict(color="white", width=2)),
                    hovertemplate="<b>%{label}</b><br>Balance: %{value:,.0f}<extra></extra>"
                ))
                fig.update_layout(**PL, height=300, title="Balance by Category")
                st.plotly_chart(fig, use_container_width=True)

        with oc2:
            # Bar — top 12 products by balance
            top = (df[pd.to_numeric(df["current_stock"], errors="coerce").fillna(0) > 0]
                   .assign(cs=pd.to_numeric(df["current_stock"], errors="coerce").fillna(0))
                   .nlargest(12, "cs"))
            if not top.empty:
                bar_colors = [CAT_COLORS.get(c, ("#ddd","#888","#333"))[1]
                              for c in top["category"]]
                fig2 = go.Figure(go.Bar(
                    x=top["cs"], y=top["product_name"],
                    orientation="h",
                    marker=dict(color=bar_colors),
                    text=[f"{v:,.0f}" for v in top["cs"]],
                    textposition="outside", textfont=dict(size=9)
                ))
                fig2.update_layout(**PL, height=300, title="Top Products by Balance",
                                   xaxis=dict(showgrid=True, gridcolor="#E8F5E9"),
                                   yaxis=dict(showgrid=False))
                st.plotly_chart(fig2, use_container_width=True)

        # Sub-category breakdown
        if "sub_category" in df.columns:
            st.markdown('<div class="section-header">📑 Sub-Category Breakdown</div>',
                        unsafe_allow_html=True)
            sub_df = df.groupby(["category","sub_category"]).agg(
                Products=("product_name","count"),
                Balance=("current_stock", lambda x: pd.to_numeric(x, errors="coerce").fillna(0).sum()),
                OOS=("current_stock", lambda x: (pd.to_numeric(x, errors="coerce").fillna(0) <= 0).sum()),
            ).reset_index()
            sub_df = sub_df.sort_values(["category","sub_category"])
            st.dataframe(sub_df, use_container_width=True, hide_index=True,
                         column_config={
                             "category":     st.column_config.TextColumn("Category"),
                             "sub_category": st.column_config.TextColumn("Sub-Category"),
                             "Products":     st.column_config.NumberColumn("Products"),
                             "Balance":      st.column_config.NumberColumn("Balance", format="%.0f"),
                             "OOS":          st.column_config.NumberColumn("Out of Stock"),
                         })

        # Out-of-stock summary
        oos_df = df[pd.to_numeric(df["current_stock"], errors="coerce").fillna(0) <= 0]
        if not oos_df.empty:
            st.markdown(f'<div class="section-header">❌ Out of Stock — {len(oos_df)} products</div>',
                        unsafe_allow_html=True)
            show_c = [c for c in ["category","sub_category","product_name","pack","grade","size","qty_in"]
                      if c in oos_df.columns]
            st.dataframe(oos_df[show_c], use_container_width=True, hide_index=True)

    # ────────────────────────────────────────────────────────
    # TABs 1..N: Each Category
    # ────────────────────────────────────────────────────────
    for ci, cat in enumerate(cat_order):
        with tabs[ci + 1]:
            cat_df = df[df["category"] == cat].copy()
            cs_cat = pd.to_numeric(cat_df["current_stock"], errors="coerce").fillna(0)
            bg, border, dark = CAT_COLORS.get(cat, ("#f8f8f8","#888","#333"))

            # KPI row
            ck1, ck2, ck3 = st.columns(3)
            ck1.metric("Products",      len(cat_df))
            ck2.metric("Total Balance", f"{cs_cat.sum():,.0f}")
            ck3.metric("Out of Stock",  int((cs_cat <= 0).sum()), delta_color="inverse")

            # Sub-category sections
            sub_cats = cat_df["sub_category"].dropna().unique().tolist()                        if "sub_category" in cat_df.columns else [cat]

            # Search + filter
            sf1, sf2 = st.columns([3, 1])
            search_cat = sf1.text_input(f"Search {cat}:", key=f"srch_{cat}")
            show_oos   = sf2.checkbox("Show out-of-stock only", key=f"oos_{cat}")

            filtered = cat_df.copy()
            if search_cat:
                m = pd.Series([False]*len(filtered), index=filtered.index)
                for col in ["product_name","pack","grade","size","sub_category"]:
                    if col in filtered.columns:
                        m |= filtered[col].astype(str).str.contains(search_cat, case=False, na=False)
                filtered = filtered[m]
            if show_oos:
                filtered = filtered[pd.to_numeric(filtered["current_stock"], errors="coerce").fillna(0) <= 0]

            if sub_cats and not search_cat and not show_oos:
                for sc in sub_cats:
                    sc_df = cat_df[cat_df["sub_category"] == sc] if "sub_category" in cat_df.columns else cat_df
                    sc_bal = pd.to_numeric(sc_df["current_stock"], errors="coerce").fillna(0).sum()
                    sc_oos = int((pd.to_numeric(sc_df["current_stock"], errors="coerce").fillna(0) <= 0).sum())
                    with st.expander(
                        f"**{sc}** — {len(sc_df)} products | Balance: {sc_bal:,.0f}"
                        + (f" | ❌ {sc_oos} OOS" if sc_oos else ""),
                        expanded=True
                    ):
                        show_c = [c for c in ["product_name","pack","grade","size","qty_in","current_stock"]
                                  if c in sc_df.columns]
                        # Rename for display
                        disp = sc_df[show_c].rename(columns={
                            "product_name":  "Product",
                            "pack":          "Pack / Size",
                            "grade":         "Grade",
                            "size":          "Size",
                            "qty_in":        "Qty In",
                            "current_stock": "Balance",
                        })
                        # Colour balance column
                        st.dataframe(disp, use_container_width=True, hide_index=True,
                                     column_config={
                                         "Balance": st.column_config.NumberColumn(
                                             "Balance", format="%.0f")
                                     })
            else:
                # Show filtered results flat
                show_c = [c for c in ["sub_category","product_name","pack","grade","size","qty_in","current_stock"]
                          if c in filtered.columns]
                if not filtered.empty:
                    disp = filtered[show_c].rename(columns={
                        "sub_category":  "Sub-Category",
                        "product_name":  "Product",
                        "pack":          "Pack",
                        "grade":         "Grade",
                        "size":          "Size",
                        "qty_in":        "Qty In",
                        "current_stock": "Balance",
                    })
                    st.dataframe(disp, use_container_width=True, hide_index=True)
                else:
                    st.info("No products match your filter.")

    # ────────────────────────────────────────────────────────
    # TAB: DISPATCH LOG (from Excel Billing & Dispatch sheet)
    # ────────────────────────────────────────────────────────
    next_tab = len(cat_order) + 1
    with tabs[next_tab]:
        st.markdown('<div class="section-header">🚚 Dispatch Log — Billing & Dispatch Sheet</div>',
                    unsafe_allow_html=True)

        if disp_df.empty:
            st.info("No dispatch data found in Excel Billing & Dispatch sheet.")
        else:
            # KPIs
            dk1, dk2, dk3, dk4 = st.columns(4)
            dk1.metric("Total Dispatches", len(disp_df))
            if "qty" in disp_df.columns:
                dk2.metric("Total Qty Dispatched", f"{disp_df['qty'].sum():,.0f}")
            if "inv_date" in disp_df.columns:
                last_d = disp_df["inv_date"].dropna().max()
                dk3.metric("Last Dispatch", str(last_d.date()) if pd.notna(last_d) else "—")

            # Filters
            df1, df2, df3 = st.columns(3)
            d_search  = df1.text_input("Search customer/product:", key="disp_search")
            d_month   = df2.text_input("Filter month (e.g. April):", key="disp_month")
            d_sort    = df3.selectbox("Sort:", ["Newest first","Oldest first"], key="disp_sort")

            dsp = disp_df.copy()
            if d_search:
                dm = pd.Series([False]*len(dsp), index=dsp.index)
                for col in ["customer","product","inv_no","delivery_place"]:
                    if col in dsp.columns:
                        dm |= dsp[col].astype(str).str.contains(d_search, case=False, na=False)
                dsp = dsp[dm]
            if d_month:
                if "inv_date" in dsp.columns:
                    dsp = dsp[dsp["inv_date"].astype(str).str.contains(d_month, case=False, na=False)]
            if "inv_date" in dsp.columns:
                dsp = dsp.sort_values("inv_date", ascending=(d_sort == "Oldest first"))

            show_c = [c for c in ["inv_date","inv_no","customer","delivery_place",
                                   "product","qty_display","courier","remarks"] if c in dsp.columns]
            st.dataframe(dsp[show_c], use_container_width=True, hide_index=True)
            st.caption(f"Showing {len(dsp)} of {len(disp_df)} dispatches")

            csv_d = dsp.to_csv(index=False).encode("utf-8")
            st.download_button("⬇️ Download Dispatch CSV", csv_d,
                               "dispatch_log.csv", "text/csv", key="dl_disp_csv")

    # ────────────────────────────────────────────────────────
    # TAB: STOCK IN
    # ────────────────────────────────────────────────────────
    with tabs[next_tab + 1]:
        st.markdown('<div class="section-header">📥 Stock IN — Purchase / Receipt</div>',
                    unsafe_allow_html=True)
        STOCK_TXN = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"
        import json as _json

        with st.form("stock_in_form"):
            c1, c2, c3 = st.columns(3)
            si_date  = c1.date_input("Date:", value=datetime.now().date(), key="si_date")
            si_cat   = c2.selectbox("Category:",
                                    ["OMEGA","CTRL","MAGNA","TLV","VELPLEX"], key="si_cat")
            si_prod  = c3.selectbox("Product:", ["-- Type below --"] + get_product_list(si_cat),
                                    key="si_prod_sel")
            si_prod_txt = st.text_input("Or type product name:", key="si_prod_txt",
                                        placeholder="e.g. Omega 77")
            prod_name = si_prod_txt if si_prod_txt else (si_prod if si_prod != "-- Type below --" else "")

            c1, c2, c3, c4 = st.columns(4)
            si_pack  = c1.text_input("Pack/Size:", key="si_pack", placeholder="5 KGS")
            si_grade = c2.text_input("Grade:",     key="si_grade", placeholder="NLGI 2")
            si_qty   = c3.number_input("Quantity:", min_value=0.0, step=1.0, key="si_qty")
            si_price = c4.number_input("Price/Unit (Rs):", min_value=0.0, step=100.0, key="si_price")

            c1, c2 = st.columns(2)
            si_sup  = c1.text_input("Supplier:", key="si_supplier")
            si_inv  = c2.text_input("Invoice/Ref:", key="si_inv")
            si_rem  = st.text_area("Remarks:", height=50, key="si_remarks")

            if si_qty > 0 and si_price > 0:
                st.markdown(f'<div class="alert-green">Total: {fmt_inr(si_qty*si_price, exact=True)}</div>',
                            unsafe_allow_html=True)
            if st.form_submit_button("💾 Save Stock IN", type="primary", use_container_width=True):
                if not prod_name:
                    st.error("Enter product name!")
                elif si_qty <= 0:
                    st.error("Enter quantity > 0!")
                else:
                    try:
                        txns = []
                        if os.path.exists(STOCK_TXN):
                            with open(STOCK_TXN, encoding='utf-8') as f: txns = _json.load(f)
                        txns.append({
                            "type": "IN", "date": str(si_date), "category": si_cat,
                            "product_name": prod_name, "pack": si_pack, "grade": si_grade,
                            "quantity": si_qty, "price_per_unit": si_price,
                            "total_value": si_qty*si_price, "supplier": si_sup,
                            "invoice_no": si_inv, "remarks": si_rem,
                            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        })
                        with open(STOCK_TXN, "w", encoding='utf-8') as f: _json.dump(txns, f, indent=2)
                        reset_cache()
                        st.session_state.pop("_stock_df", None)
                        st.session_state.pop("_stock_txns_cache", None)
                        st.success(f"Saved: {prod_name} — {si_qty} units")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")

        if os.path.exists(STOCK_TXN):
            try:
                txns = _load_stock_txns()
                in_t = [t for t in txns if t.get("type")=="IN"]
                if in_t:
                    st.markdown("**Recent Stock IN:**")
                    in_df = pd.DataFrame(in_t).sort_values("date", ascending=False).head(20)
                    sc = [c for c in ["date","category","product_name","pack","grade",
                                      "quantity","price_per_unit","supplier","invoice_no"] if c in in_df.columns]
                    st.dataframe(in_df[sc], use_container_width=True, hide_index=True)
            except: pass

    # ────────────────────────────────────────────────────────
    # TAB: STOCK OUT
    # ────────────────────────────────────────────────────────
    with tabs[next_tab + 2]:
        st.markdown('<div class="section-header">📤 Stock OUT — Dispatch / Issue</div>',
                    unsafe_allow_html=True)
        STOCK_TXN = r"C:\Users\rajpu\Desktop\permaweld_ai\data\stock_transactions.json"

        with st.form("stock_out_form"):
            c1, c2, c3 = st.columns(3)
            so_date  = c1.date_input("Date:", value=datetime.now().date(), key="so_date")
            so_cat   = c2.selectbox("Category:",
                                    ["OMEGA","CTRL","MAGNA","TLV","VELPLEX"], key="so_cat")
            so_prods = get_product_list(so_cat)
            so_prod  = c3.selectbox("Product:", ["-- Select --"] + so_prods, key="so_prod")
            if so_prod == "-- Select --": so_prod = ""

            if so_prod:
                pdet  = get_product_details(so_prod)
                curr  = pdet.get("current_stock", 0)
                color = "alert-red" if curr <= 0 else "alert-amber" if curr < 10 else "alert-green"
                st.markdown(f'<div class="{color}">Current Stock: <b>{curr:,.0f}</b> {pdet.get("unit","")}</div>',
                            unsafe_allow_html=True)

            c1, c2, c3, c4 = st.columns(4)
            so_qty  = c1.number_input("Quantity:", min_value=0.0, step=1.0, key="so_qty")
            so_unit = c2.text_input("Unit:", value="KG", key="so_unit")
            so_inv  = c3.text_input("Invoice/Ref:", key="so_inv")
            so_cli  = client_selectbox_form("Customer:", "so_client", container=c4)

            c1, c2 = st.columns(2)
            so_dest = c1.text_input("Destination:", key="so_dest")
            so_cour = c2.text_input("Courier:", key="so_courier")
            so_rem  = st.text_area("Remarks:", height=50, key="so_remarks")

            if st.form_submit_button("💾 Save Dispatch", type="primary", use_container_width=True):
                if not so_prod:
                    st.error("Select a product!")
                elif so_qty <= 0:
                    st.error("Enter quantity > 0!")
                else:
                    try:
                        txns = []
                        if os.path.exists(STOCK_TXN):
                            with open(STOCK_TXN, encoding='utf-8') as f: txns = _json.load(f)
                        txns.append({
                            "type": "OUT", "date": str(so_date), "category": so_cat,
                            "product_name": so_prod, "quantity": so_qty, "unit": so_unit,
                            "invoice_no": so_inv, "client": so_cli,
                            "destination": so_dest, "courier": so_cour, "remarks": so_rem,
                            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                        })
                        with open(STOCK_TXN, "w", encoding='utf-8') as f: _json.dump(txns, f, indent=2)
                        update_stock_dispatch(so_prod, so_qty, so_inv)
                        reset_cache()
                        st.session_state.pop("_stock_df", None)
                        st.success(f"Saved: {so_prod} — {so_qty} dispatched")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Error: {e}")

        if os.path.exists(STOCK_TXN):
            try:
                with open(STOCK_TXN, encoding='utf-8') as f: txns = _json.load(f)
                out_t = [t for t in txns if t.get("type")=="OUT"]
                if out_t:
                    st.markdown("**Recent Dispatches:**")
                    out_df = pd.DataFrame(out_t).sort_values("date", ascending=False).head(20)
                    sc = [c for c in ["date","category","product_name","quantity","unit",
                                      "invoice_no","client","destination","courier"] if c in out_df.columns]
                    st.dataframe(out_df[sc], use_container_width=True, hide_index=True)
            except: pass

    # ────────────────────────────────────────────────────────
    # TAB: REPORT (PDF + CSV)
    # ────────────────────────────────────────────────────────
    with tabs[next_tab + 3]:
        st.markdown('<div class="section-header">📄 Stock Report — PDF & CSV Download</div>',
                    unsafe_allow_html=True)

        r1, r2 = st.columns(2)
        rpt_cat  = r1.selectbox("Category:", ["All Categories"] + cat_order, key="rpt_cat")
        rpt_type = r2.selectbox("Include:", ["All Products","In-Stock Only","Out of Stock Only"],
                                key="rpt_type")

        r3, r4 = st.columns(2)
        rpt_disp = r3.checkbox("Include Dispatch History (from Excel)", value=True, key="rpt_disp")
        rpt_csv  = r4.checkbox("Also generate CSV", value=True, key="rpt_csv")

        if st.button("📄 Generate Report", type="primary", use_container_width=True,
                     key="stock_pdf_btn"):
            with st.spinner("Building report..."):
                try:
                    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                                     Table, TableStyle, PageBreak)
                    from reportlab.lib import colors
                    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
                    from reportlab.lib.pagesizes import A4, landscape
                    from reportlab.lib.units import mm
                    import io

                    # Filter data
                    df_r = df.copy()
                    if rpt_cat != "All Categories":
                        df_r = df_r[df_r["category"] == rpt_cat]
                    cs_r = pd.to_numeric(df_r["current_stock"], errors="coerce").fillna(0)
                    if rpt_type == "In-Stock Only":
                        df_r = df_r[cs_r > 0]
                    elif rpt_type == "Out of Stock Only":
                        df_r = df_r[cs_r <= 0]

                    buf = io.BytesIO()
                    doc = SimpleDocTemplate(buf, pagesize=A4,
                                            rightMargin=12*mm, leftMargin=12*mm,
                                            topMargin=12*mm, bottomMargin=12*mm)
                    styles = getSampleStyleSheet()
                    S  = ParagraphStyle('s',  parent=styles['Normal'], fontSize=8,  leading=11)
                    SB = ParagraphStyle('sb', parent=styles['Normal'], fontSize=8,  leading=11,
                                        fontName='Helvetica-Bold')
                    T  = ParagraphStyle('t',  parent=styles['Normal'], fontSize=13, leading=16,
                                        fontName='Helvetica-Bold')
                    SM = ParagraphStyle('sm', parent=styles['Normal'], fontSize=10, leading=13,
                                        fontName='Helvetica-Bold')

                    GREEN  = colors.HexColor('#1B5E20')
                    LGREEN = colors.HexColor('#E8F5E9')
                    GREY   = colors.HexColor('#F5F5F5')

                    def tbl_style(hdr_color=GREEN):
                        return TableStyle([
                            ('BACKGROUND', (0,0), (-1,0), hdr_color),
                            ('TEXTCOLOR',  (0,0), (-1,0), colors.white),
                            ('FONTNAME',   (0,0), (-1,0), 'Helvetica-Bold'),
                            ('GRID',       (0,0), (-1,-1), 0.3, colors.grey),
                            ('ROWBACKGROUNDS', (0,1), (-1,-1), [colors.white, GREY]),
                            ('VALIGN',     (0,0), (-1,-1), 'MIDDLE'),
                            ('TOPPADDING',    (0,0), (-1,-1), 3),
                            ('BOTTOMPADDING', (0,0), (-1,-1), 3),
                        ])

                    elems = []

                    # Header
                    report_label = f"{rpt_cat} — {rpt_type}" if rpt_cat != "All Categories" else f"All Categories — {rpt_type}"
                    elems.append(Paragraph("PERMAWELD PVT LTD — STOCK REPORT", T))
                    elems.append(Paragraph(f"{report_label} | Generated: {datetime.now().strftime('%d-%b-%Y %H:%M')}", S))
                    elems.append(Spacer(1, 4*mm))

                    # Summary KPI table
                    ks_data = [[
                        Paragraph('<b>Total Products</b>', S),
                        Paragraph(f'<b>{len(df_r)}</b>', S),
                        Paragraph('<b>In Stock</b>', S),
                        Paragraph(f'<b>{int((pd.to_numeric(df_r["current_stock"],errors="coerce").fillna(0)>0).sum())}</b>', S),
                        Paragraph('<b>Out of Stock</b>', S),
                        Paragraph(f'<b>{int((pd.to_numeric(df_r["current_stock"],errors="coerce").fillna(0)<=0).sum())}</b>', S),
                        Paragraph('<b>Total Balance</b>', S),
                        Paragraph(f'<b>{pd.to_numeric(df_r["current_stock"],errors="coerce").fillna(0).sum():,.0f}</b>', S),
                    ]]
                    kt = Table(ks_data, colWidths=[32*mm,20*mm,25*mm,20*mm,30*mm,20*mm,30*mm,20*mm])
                    kt.setStyle(TableStyle([
                        ('BOX', (0,0), (-1,-1), 1, GREEN),
                        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor('#A5D6A7')),
                        ('BACKGROUND', (0,0), (-1,-1), LGREEN),
                        ('TOPPADDING', (0,0), (-1,-1), 5),
                        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
                    ]))
                    elems.append(kt)
                    elems.append(Spacer(1, 5*mm))

                    # Per-category tables
                    cats_in_report = [rpt_cat] if rpt_cat != "All Categories" else cat_order
                    for cat in cats_in_report:
                        cat_r = df_r[df_r["category"] == cat] if "category" in df_r.columns else df_r
                        if cat_r.empty:
                            continue
                        cat_c = colors.HexColor(CAT_COLORS.get(cat, ("#fff","#888","#333"))[1])

                        elems.append(Paragraph(
                            f"{CAT_ICONS.get(cat,'📦')} {cat} — {len(cat_r)} Products | "
                            f"Balance: {pd.to_numeric(cat_r['current_stock'],errors='coerce').fillna(0).sum():,.0f}",
                            SM))
                        elems.append(Spacer(1, 2*mm))

                        hdr = [
                            Paragraph('<b>Product</b>', S),
                            Paragraph('<b>Sub-Cat</b>', S),
                            Paragraph('<b>Pack</b>', S),
                            Paragraph('<b>Grade/Size</b>', S),
                            Paragraph('<b>Qty In</b>', S),
                            Paragraph('<b>Balance</b>', S),
                            Paragraph('<b>Status</b>', S),
                        ]
                        data_rows = [hdr]
                        for _, r in cat_r.sort_values("current_stock", ascending=True).iterrows():
                            stk = float(r.get("current_stock", 0) or 0)
                            if stk <= 0:   st_txt, st_c = "OUT", colors.HexColor('#DC2626')
                            elif stk < 5:  st_txt, st_c = "LOW", colors.HexColor('#D97706')
                            else:          st_txt, st_c = "OK",  colors.HexColor('#16A34A')
                            sz = str(r.get("size", r.get("grade", "")) or "")
                            data_rows.append([
                                Paragraph(str(r.get("product_name",""))[:30], S),
                                Paragraph(str(r.get("sub_category",""))[:20], S),
                                Paragraph(str(r.get("pack",""))[:12], S),
                                Paragraph(sz[:12], S),
                                Paragraph(f'{float(r.get("qty_in",0) or 0):,.0f}', S),
                                Paragraph(f'<b>{stk:,.0f}</b>', S),
                                Paragraph(f'<b>{st_txt}</b>',
                                          ParagraphStyle('x', parent=styles['Normal'],
                                                         fontSize=8, textColor=st_c)),
                            ])

                        t = Table(data_rows, colWidths=[47*mm,28*mm,20*mm,20*mm,18*mm,18*mm,16*mm])
                        ts = tbl_style(hdr_color=cat_c)
                        t.setStyle(ts)
                        elems.append(t)
                        elems.append(Spacer(1, 5*mm))

                    # Dispatch history from Excel
                    if rpt_disp and not disp_df.empty:
                        elems.append(PageBreak())
                        elems.append(Paragraph("DISPATCH HISTORY (from Excel Billing & Dispatch Sheet)", T))
                        elems.append(Spacer(1, 3*mm))
                        dh_hdr = [
                            Paragraph('<b>Date</b>', S),
                            Paragraph('<b>Inv. No.</b>', S),
                            Paragraph('<b>Customer</b>', S),
                            Paragraph('<b>Destination</b>', S),
                            Paragraph('<b>Product</b>', S),
                            Paragraph('<b>Qty</b>', S),
                            Paragraph('<b>Courier</b>', S),
                        ]
                        dh_rows = [dh_hdr]
                        disp_sorted = (disp_df.sort_values("inv_date", ascending=False).head(200)
                                       if "inv_date" in disp_df.columns else disp_df.head(200))
                        for _, r in disp_sorted.iterrows():
                            inv_d = str(r.get("inv_date",""))[:10] if pd.notna(r.get("inv_date")) else ""
                            dh_rows.append([
                                Paragraph(inv_d, S),
                                Paragraph(str(r.get("inv_no",""))[:12], S),
                                Paragraph(str(r.get("customer",""))[:28], S),
                                Paragraph(str(r.get("delivery_place",""))[:18], S),
                                Paragraph(str(r.get("product",""))[:22], S),
                                Paragraph(str(r.get("qty_display",""))[:10], S),
                                Paragraph(str(r.get("courier",""))[:14], S),
                            ])
                        dt = Table(dh_rows, colWidths=[22*mm,20*mm,50*mm,30*mm,38*mm,16*mm,22*mm])
                        dt.setStyle(tbl_style())
                        elems.append(dt)

                    # Footer
                    elems.append(Spacer(1, 5*mm))
                    elems.append(Paragraph(
                        f"Permaweld Pvt Ltd — Confidential — {datetime.now().strftime('%d-%b-%Y')}",
                        ParagraphStyle('ft', parent=styles['Normal'], fontSize=7,
                                       textColor=colors.grey)))

                    doc.build(elems)
                    buf.seek(0)
                    pdf_bytes = buf.read()

                    fname = f"Stock_{rpt_cat.replace(' ','_')}_{datetime.now().strftime('%Y%m%d')}.pdf"

                    # Save to session state so email section can send the exact same PDF
                    st.session_state["_stock_pdf_bytes"] = pdf_bytes
                    st.session_state["_stock_pdf_fname"] = fname
                    st.session_state["_stock_pdf_cat"]   = rpt_cat

                    st.download_button("⬇️ Download Stock PDF", pdf_bytes, fname,
                                       "application/pdf", use_container_width=True,
                                       key="dl_stock_pdf")
                    st.success(f"✅ PDF ready — {len(df_r)} products | Use 'Send via Email' below to send")

                    if rpt_csv:
                        csv_r = df_r.to_csv(index=False).encode("utf-8")
                        st.download_button("⬇️ Download CSV", csv_r,
                                           fname.replace(".pdf",".csv"), "text/csv",
                                           key="dl_stock_csv")

                except Exception as e:
                    st.error(f"Report error: {e}")
                    import traceback; st.code(traceback.format_exc())

        # ── Email & WhatsApp Send ─────────────────────────────
        st.markdown("---")
        st.markdown('<div class="section-header">📧 Send Report via Email & WhatsApp</div>',
                    unsafe_allow_html=True)

        from dotenv import load_dotenv as _lde; _lde(r"C:\Users\rajpu\Desktop\permaweld_ai\.env", override=True)
        _default_email = os.getenv("REPORT_EMAIL_TO", os.getenv("ALERT_TO_EMAIL",""))

        # WhatsApp status
        try:
            import importlib, utils.whatsapp_sender as _wms
            importlib.reload(_wms)
            _rpt_wa_cfg = _wms.get_setup_status()
        except:
            _rpt_wa_cfg = {"any_configured": False, "active_provider": "none"}

        send_emails = st.text_area(
            "📧 Email addresses (one per line):",
            value=_default_email.replace(",","\n"),
            height=70, key="rpt_emails"
        )

        if _rpt_wa_cfg["any_configured"]:
            _rpt_prov = _rpt_wa_cfg["active_provider"].replace("_"," ").title()
            _rpt_to   = os.getenv("WHATSAPP_TO","")
            st.markdown(f'<div class="alert-green">📱 WhatsApp: <b>{_rpt_prov}</b> → +{_rpt_to}</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="alert-amber">📱 WhatsApp not configured — go to Alerts tab → WhatsApp Setup</div>', unsafe_allow_html=True)

        save_to_env = st.checkbox("Save email settings to .env", key="rpt_save_env")

        # Show which PDF will be sent
        _saved_pdf   = st.session_state.get("_stock_pdf_bytes")
        _saved_fname = st.session_state.get("_stock_pdf_fname","")
        _saved_cat   = st.session_state.get("_stock_pdf_cat","All Categories")
        if _saved_pdf:
            st.markdown(
                f'<div class="alert-green">✅ <b>Ready to send:</b> {_saved_fname} '
                f'({_saved_cat}, {len(_saved_pdf)//1024} KB) — The PDF generated above via Generate Report will be sent.</div>',
                unsafe_allow_html=True
            )
        else:
            st.markdown(
                '<div class="alert-amber">⚠️ First click <b>Generate Report</b> above — '
                'that exact PDF will be sent via email. Or send directly to generate a fresh PDF for All Categories.</div>',
                unsafe_allow_html=True
            )

        sb1, sb2, sb3 = st.columns(3)
        send_email_btn = sb1.button("📧 Send via Email",     type="primary",
                                    use_container_width=True, key="btn_send_email")
        send_wa_btn    = sb2.button("📱 Send via WhatsApp",  type="primary",
                                    use_container_width=True, key="btn_send_wa")
        send_both_btn  = sb3.button("🚀 Send Both",          type="primary",
                                    use_container_width=True, key="btn_send_both")

        if send_email_btn or send_wa_btn or send_both_btn:
            email_list = [e.strip() for e in send_emails.replace(",","\n").split("\n") if e.strip()]
            do_email = send_email_btn or send_both_btn
            do_wa    = send_wa_btn    or send_both_btn

            if not email_list and do_email:
                st.error("Enter at least one email address!")
            elif do_wa and not _rpt_wa_cfg["any_configured"]:
                st.error("WhatsApp not configured — go to Alerts tab → WhatsApp Setup to set up Twilio.")
            else:
                with st.spinner("Sending report..."):
                    try:
                        from report_sender import generate_stock_pdf_and_summary, send_email_with_pdf
                        import importlib, utils.whatsapp_sender as _rpt_wm
                        importlib.reload(_rpt_wm)

                        # Use already-generated PDF if available, else generate fresh
                        if _saved_pdf:
                            pdf_b   = _saved_pdf
                            fname   = _saved_fname
                            cat_lbl = _saved_cat
                        else:
                            pdf_b, _, fname = generate_stock_pdf_and_summary("All")
                            cat_lbl = "All Categories"

                        # Build WhatsApp text summary from stock data
                        _, summary_txt, _ = generate_stock_pdf_and_summary(
                            "All" if cat_lbl == "All Categories" else cat_lbl
                        )

                        today_str = datetime.now().strftime("%d-%b-%Y")
                        subj = f"Permaweld Stock Report — {today_str} ({cat_lbl})"

                        if save_to_env:
                            try:
                                import re as _re
                                env_path = r"C:\Users\rajpu\Desktop\permaweld_ai\.env"
                                with open(env_path, "r", encoding='utf-8') as _ef: _env_txt = _ef.read()
                                if email_list:
                                    _new_val = ",".join(email_list)
                                    if "REPORT_EMAIL_TO=" in _env_txt:
                                        _env_txt = _re.sub(r"REPORT_EMAIL_TO=.*", f"REPORT_EMAIL_TO={_new_val}", _env_txt)
                                    else:
                                        _env_txt += f"\nREPORT_EMAIL_TO={_new_val}"
                                with open(env_path, "w", encoding='utf-8') as _ef: _ef.write(_env_txt)
                            except Exception as _se: st.warning(f"Could not save to .env: {_se}")

                        if do_email:
                            er = send_email_with_pdf(email_list, subj, summary_txt, pdf_b, fname)
                            if er["success"]:
                                st.success(f"✅ Email sent to: {', '.join(email_list)}")
                            else:
                                st.error(f"Email failed: {er['message']}")

                        if do_wa:
                            _wa_to = os.getenv("WHATSAPP_TO","")
                            wr = _rpt_wm.send_whatsapp(summary_txt)
                            if wr["success"]:
                                st.success(f"✅ WhatsApp sent (+{_wa_to}) via {wr.get('provider','').title()}")
                            else:
                                st.error(f"WhatsApp failed: {wr['message']}")

                    except Exception as _se:
                        st.error(f"Send error: {_se}")
                        import traceback; st.code(traceback.format_exc())

        # ── Auto-Schedule Setup ───────────────────────────────
        st.markdown("---")
        with st.expander("⏰ Auto-Schedule (Windows Task Scheduler)"):
            st.markdown("""**For automatic daily/weekly report sending:**

Steps:
1. Configure WhatsApp in **Alerts tab → WhatsApp Setup** (Twilio recommended)
2. Choose schedule below and click **Create Schedule**
3. A `.bat` file will be created — Windows Task Scheduler will run it automatically

> **Note**: Computer must be ON at the scheduled report time.""")

            sc1, sc2, sc3 = st.columns(3)
            sch_freq  = sc1.selectbox("Frequency:", ["Daily","Weekly (Monday)","Weekly (Friday)"],
                                      key="sch_freq")
            sch_time  = sc2.time_input("Time:", value=datetime.strptime("08:00","%H:%M").time(),
                                       key="sch_time")
            sch_cat   = sc3.selectbox("Category:", ["All Categories","OMEGA","CTRL","MAGNA","TLV","VELPLEX"],
                                      key="sch_cat")

            if st.button("📅 Create Auto-Schedule", key="btn_create_schedule",
                         use_container_width=True, type="secondary"):
                try:
                    import subprocess
                    _sch_cat = "All" if sch_cat == "All Categories" else sch_cat
                    _time_str = sch_time.strftime("%H:%M")

                    # Create bat script
                    bat_content = f"""@echo off
cd /d C:\\Users\\rajpu\\Desktop\\permaweld_ai
python report_sender.py --category {_sch_cat}
"""
                    bat_path = r"C:\Users\rajpu\Desktop\permaweld_ai\auto_report.bat"
                    with open(bat_path, "w", encoding='utf-8') as _bf:
                        _bf.write(bat_content)

                    # Create Windows Task Scheduler task
                    task_name = "PermaweldStockReport"
                    if "Weekly" in sch_freq:
                        day = "MON" if "Monday" in sch_freq else "FRI"
                        schtasks_cmd = (
                            f'schtasks /create /f /tn "{task_name}" /tr "{bat_path}" '
                            f'/sc WEEKLY /d {day} /st {_time_str}'
                        )
                    else:
                        schtasks_cmd = (
                            f'schtasks /create /f /tn "{task_name}" /tr "{bat_path}" '
                            f'/sc DAILY /st {_time_str}'
                        )

                    result_sch = subprocess.run(schtasks_cmd, shell=True,
                                                capture_output=True, text=True)
                    if result_sch.returncode == 0:
                        st.success(
                            f"Schedule created! Report will be sent {sch_freq} at {_time_str}. "
                            f"Task: '{task_name}' in Windows Task Scheduler."
                        )
                    else:
                        st.warning(f"Task Scheduler: {result_sch.stderr or result_sch.stdout}")
                        st.info(f"bat file created at: {bat_path}\n"
                                f"Run manually: `{bat_path}`\n"
                                f"Or add to Task Scheduler manually.")
                except Exception as _se:
                    st.error(f"Schedule error: {_se}")


# ════════════════════════════════════════════════════════════
# MAIN EXECUTION
# ════════════════════════════════════════════════════════════
if not st.session_state.get("logged_in", False):
    show_login()
    st.stop()

# Logged in
_preload_data()

# Warm up billing cache once per session (2s first time, instant after)
if "billing_warmed" not in st.session_state:
    with st.spinner("⚡ Loading data..."):
        load_billing()
    st.session_state["billing_warmed"] = True

user = st.session_state.get("user", {})
role = st.session_state.get("role", "md")

try: df1,df2,df3 = load_data()
except: df1=df2=df3=pd.DataFrame()

if not st.session_state.get("active_page"):
    st.session_state.active_page = {
        "md":"overview","desk1":"sales","desk2":"tender",
        "desk3":"accounts","desk4":"stock"
    }.get(role,"overview")

show_sidebar(user,role,df1,df2,df3)
pg = st.session_state.active_page

if   pg=="overview"      : show_overview()
elif pg=="sales"         : show_sales(df1)
elif pg=="tender"        : show_tender(df2)
elif pg=="accounts"      : show_accounts(df3)
elif pg=="stock"         : show_stock()
elif pg=="data_entry"    : show_data_entry()
elif pg=="finance_update": show_finance_update(df3)
elif pg=="ai_analysis"   : show_ai_analysis(role,df1,df2,df3)
elif pg=="ai_predictions": show_predictions(df1,df2,df3)
elif pg=="alerts"        : show_alerts(df1,df2,df3)
elif pg=="gmail"         : show_gmail()
elif pg=="finance"       : show_finance(df1,df2,df3)
elif pg=="pdf"           : show_pdf(df1)
elif pg=="users"         : show_users()
elif pg=="analytics"     : show_analytics()
elif pg=="search"        : show_global_search()
elif pg=="client_profile": show_client_profile()
elif pg=="backup"        : show_backup()
elif pg=="visit_tracker" : show_visit_tracker()
elif pg=="quotation"     : show_quotation()
elif pg=="doc_reader"    : show_doc_reader()
elif pg=="presentation"  : show_presentation_maker()
elif pg=="ai_command"    : show_ai_command_center()
elif pg=="tally_connect" : show_tally_connect()
elif pg=="tally"         : show_tally_intelligence()
elif pg=="financial_ai"  : show_financial_ai()
elif pg=="quarter"       : show_quarter_page()
elif pg=="import_plan"   : show_import_planning()
elif pg=="live_sync"     : show_live_sync()
elif pg=="forecasting"   : show_forecasting()