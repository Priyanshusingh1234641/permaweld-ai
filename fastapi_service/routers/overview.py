from fastapi import APIRouter
import pandas as pd

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai before the imports below
from services.cache import get_or_set
from services.data_helpers import dedup_df, load_billing_df

router = APIRouter()


def _load_overview_data(sel_year: str):
    result = {"sales_reg": pd.DataFrame(), "billing": pd.DataFrame(),
              "stock_summ": {}, "tender_df": pd.DataFrame(), "out_df": pd.DataFrame(),
              "authoritative_outstanding": None}
    try:
        from utils.sales_loader import load_register_by_year
        result["sales_reg"] = load_register_by_year(sel_year)
    except Exception:
        pass
    try:
        result["billing"] = load_billing_df()
    except Exception:
        pass
    try:
        from utils.stock_loader import get_stock_summary
        result["stock_summ"] = get_stock_summary()
    except Exception:
        pass
    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if frames:
            result["tender_df"] = pd.concat(frames, ignore_index=True)
    except Exception:
        pass
    # Phase 16 — Total Outstanding data authority fix. This used to try
    # smart_accounts.load_outstanding() and look for a "total_outstanding"
    # column on the result, but that function's real column is
    # "pending_amount" (verified live: it never has a "total_outstanding"
    # column), so the check below was always False and this endpoint
    # silently fell through to `total_out_bill` — a billing-register
    # payment-status estimate (accounts_agent.py's 50%-partial-payment
    # heuristic), not the real outstanding ledger. Measured live
    # divergence before this fix: this endpoint reported Rs 74.5L while
    # smart_accounts.calculate_outstanding_analysis() (the same function
    # OutstandingAgent, /api/accounts/outstanding, and the /outstanding
    # page's own headline all already treat as sole authoritative) was
    # Rs 175.3L for the same data. Calling that exact function directly —
    # not a new calculation — makes this endpoint agree with every other
    # authoritative surface. The old out_df/total_out_bill logic below is
    # kept, unchanged, as the fallback for the (untested-in-practice) case
    # where calculate_outstanding_analysis() itself raises.
    try:
        from smart_accounts import calculate_outstanding_analysis
        result["authoritative_outstanding"] = calculate_outstanding_analysis().get("total_outstanding")
    except Exception:
        pass
    try:
        from smart_accounts import load_outstanding as _lo
        result["out_df"] = dedup_df(_lo())
    except Exception:
        try:
            from utils.outstanding_loader import load_outstanding
            out_data = load_outstanding()
            result["out_df"] = dedup_df(out_data.get("sheet1", pd.DataFrame()))
        except Exception:
            pass
    return result


def _compute_kpis(sel_year: str) -> dict:
    ov = _load_overview_data(sel_year)
    sales_reg = ov["sales_reg"]
    billing = ov["billing"]
    stock_summ = ov["stock_summ"]
    tender_df = ov["tender_df"]
    out_df = ov["out_df"]

    sales_reg = sales_reg.loc[:, ~sales_reg.columns.duplicated()] if not sales_reg.empty else sales_reg
    total_rev = float(pd.to_numeric(sales_reg.get("gross_total", pd.Series()), errors="coerce").sum())
    total_cl = int(sales_reg["client_name"].dropna().nunique()) if "client_name" in sales_reg.columns else 0
    total_tx = len(sales_reg)

    total_billed = float(pd.to_numeric(billing.get("invoice_amount", pd.Series()), errors="coerce").sum())
    total_collected = float(pd.to_numeric(billing.get("payment_received", pd.Series()), errors="coerce").sum())
    total_out_bill = float(pd.to_numeric(billing.get("outstanding_amount", pd.Series()), errors="coerce").sum())
    pending_inv = int(len(billing[billing["payment_status"] == "pending"])) if "payment_status" in billing.columns else 0

    total_tenders = len(tender_df)
    po_received = 0
    if not tender_df.empty and "po_status" in tender_df.columns:
        po_received = int(len(tender_df[tender_df["po_status"].astype(str).str.lower().str.contains(
            "order received|received", na=False)]))
    tender_value = float(pd.to_numeric(tender_df.get("tender_value", pd.Series()), errors="coerce").sum()) if not tender_df.empty else 0.0

    authoritative_outstanding = ov["authoritative_outstanding"]
    if authoritative_outstanding is not None:
        total_outstanding = float(authoritative_outstanding)
    elif not out_df.empty and "total_outstanding" in out_df.columns:
        total_outstanding = float(pd.to_numeric(out_df["total_outstanding"], errors="coerce").sum())
    elif total_out_bill > 0:
        total_outstanding = total_out_bill
    else:
        total_outstanding = 0.0

    oos_count = stock_summ.get("out_of_stock", 0)
    low_count = stock_summ.get("low_stock", 0)
    if not isinstance(oos_count, int):
        oos_count = len(oos_count) if oos_count else 0
    if not isinstance(low_count, int):
        low_count = len(low_count) if low_count else 0

    return {
        "year": sel_year,
        "total_revenue": total_rev,
        "total_clients": total_cl,
        "total_transactions": total_tx,
        "total_billed": total_billed,
        "total_collected": total_collected,
        "pending_invoices": pending_inv,
        "total_tenders": total_tenders,
        "po_received": po_received,
        "tender_value": tender_value,
        "total_outstanding": total_outstanding,
        "out_of_stock": oos_count,
        "low_stock": low_count,
    }


@router.get("/years")
def years():
    from utils.sales_loader import get_available_years
    return {"years": get_available_years()}


@router.get("")
def overview(year: str):
    data, _ = get_or_set(f"overview:{year}", ttl=300, loader=lambda: _compute_kpis(year))
    return data
