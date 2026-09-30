import pandas as pd
from fastapi import APIRouter

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.data_helpers import load_billing_df

router = APIRouter()


def _exact_match(series: pd.Series, name: str) -> pd.Series:
    """Case/whitespace-normalized EXACT match, not substring.

    Phase 12 fix: the previous `.str.contains(name, case=False)` substring
    match silently over-merged distinct real entities whenever one client
    name was a substring of another in the same sheet — confirmed live in
    this environment's actual data, e.g. selecting "Demo Customer 51 TECHNOPACK
    LIMITED" from the real Customer Lookup dropdown combined it with
    "Demo Customer 04", showing Rs 82,950 in sales
    revenue when the correct figure for that entity alone is Rs 40,950.
    Every caller of this endpoint passes an exact name already selected
    from client_list()'s own dropdown (confirmed: no free-text search UI
    exists anywhere in next-app or web/), so exact matching never narrows
    a legitimate use case — it only removes the over-merge risk. It does
    NOT fix cross-source name-convention mismatches (e.g. a sales register
    legal name vs. a shorter tender-sheet name for the same real company) —
    that would require a canonical customer ID, which does not exist and
    is not invented here. See PHASE12_CUSTOMER_MATCHING_REVIEW.md.
    """
    normalized = series.astype(str).str.strip().str.casefold()
    return normalized == name.strip().casefold()


@router.get("/list")
def client_list():
    from utils.sales_loader import get_available_years, load_register_by_year
    years = get_available_years()
    names = set()
    if years:
        df = load_register_by_year(years[-1])
        if "client_name" in df.columns:
            names.update(df["client_name"].dropna().unique().tolist())
    return {"clients": sorted(names)}


@router.get("/{name}")
def client_profile(name: str):
    result = {
        "client": name,
        "sales_revenue": 0.0, "sales_transactions": 0, "sales_history": [],
        "billed": 0.0, "collected": 0.0, "billing_history": [],
        "tender_count": 0, "tender_value": 0.0, "tenders": [],
        "outstanding": 0.0,
    }

    try:
        from utils.sales_loader import get_available_years, load_register_by_year
        years = get_available_years()
        if years:
            reg = load_register_by_year(years[-1])
            if "client_name" in reg.columns:
                match = reg[_exact_match(reg["client_name"], name)]
                if not match.empty:
                    match = match.copy()
                    match["gross_total"] = pd.to_numeric(match.get("gross_total"), errors="coerce").fillna(0)
                    result["sales_revenue"] = float(match["gross_total"].sum())
                    result["sales_transactions"] = len(match)
                    result["sales_history"] = match.fillna("").head(50).to_dict(orient="records")
    except Exception:
        pass

    try:
        billing = load_billing_df()
        if "client_name" in billing.columns:
            match = billing[_exact_match(billing["client_name"], name)]
            if not match.empty:
                match = match.copy()
                if "invoice_amount" in match.columns:
                    result["billed"] = float(pd.to_numeric(match["invoice_amount"], errors="coerce").fillna(0).sum())
                if "payment_received" in match.columns:
                    result["collected"] = float(pd.to_numeric(match["payment_received"], errors="coerce").fillna(0).sum())
                result["billing_history"] = match.fillna("").head(50).to_dict(orient="records")
    except Exception:
        pass

    try:
        from utils.tender_loader import get_combined_tender_df
        tdf = get_combined_tender_df()
        if "client_name" in tdf.columns:
            match = tdf[_exact_match(tdf["client_name"], name)]
            if not match.empty:
                result["tender_count"] = len(match)
                if "tender_value" in match.columns:
                    result["tender_value"] = float(pd.to_numeric(match["tender_value"], errors="coerce").fillna(0).sum())
                result["tenders"] = match.fillna("").head(50).to_dict(orient="records")
    except Exception:
        pass

    try:
        from utils.outstanding_loader import load_outstanding
        out_data = load_outstanding()
        out_df = out_data.get("sheet1", pd.DataFrame()) if isinstance(out_data, dict) else pd.DataFrame()
        if "client_name" in out_df.columns:
            match = out_df[_exact_match(out_df["client_name"], name)]
            if not match.empty and "total_outstanding" in match.columns:
                result["outstanding"] = float(pd.to_numeric(match["total_outstanding"], errors="coerce").fillna(0).sum())
    except Exception:
        pass

    return result
