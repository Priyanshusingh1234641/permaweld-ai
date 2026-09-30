import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


def _records(df: pd.DataFrame, limit: int = 200) -> list:
    if df is None or df.empty:
        return []
    return df.fillna("").head(limit).to_dict(orient="records")


@router.get("/files-status")
def files_status():
    from utils.tally_loader import check_tally_files
    from utils.tally_purchase_loader import check_purchase_file
    status = check_tally_files()
    status["purchases"] = check_purchase_file()
    return status


@router.get("/overview")
def overview():
    def compute():
        from tally_master import get_business_health, get_working_capital, load_all_tally_data
        from utils.tally_loader import (
            get_tally_outstanding_summary,
            get_tally_sales_summary,
            get_tally_stock_summary,
        )

        data = load_all_tally_data()
        health = get_business_health(data)
        wc = get_working_capital(data)

        return {
            "health": health,
            "working_capital": wc,
            "sales_summary": get_tally_sales_summary(),
            "stock_summary": get_tally_stock_summary(),
            "outstanding_summary": get_tally_outstanding_summary(),
            "files": data.get("files", {}),
            "loaded_at": data.get("loaded_at"),
        }

    result, _ = get_or_set("tally:overview", ttl=300, loader=compute)
    return result


@router.get("/sales")
def sales():
    def compute():
        # Mirrors show_tally_intelligence()'s Sales tab in login_dashboard.py:
        # load_tally_sales() uses its own client_name/gross_total columns,
        # NOT tally_master's party/amount schema — don't mix the two.
        from utils.tally_loader import load_tally_sales

        df = load_tally_sales()
        if df.empty:
            return {"total_revenue": 0, "total_clients": 0, "total_transactions": 0,
                    "top_clients": [], "monthly": [], "rows": []}

        amt_col = "gross_total" if "gross_total" in df.columns else ("amount" if "amount" in df.columns else None)
        party_col = "client_name" if "client_name" in df.columns else ("party" if "party" in df.columns else None)

        total_revenue = float(df[amt_col].sum()) if amt_col else 0.0
        total_clients = int(df[party_col].nunique()) if party_col else 0

        top_clients = []
        if party_col and amt_col:
            top = df.groupby(party_col)[amt_col].sum().nlargest(10)
            top_clients = [{"client": k, "revenue": float(v)} for k, v in top.items()]

        monthly = []
        if "date" in df.columns and amt_col:
            df2 = df.copy()
            df2["month"] = df2["date"].dt.strftime("%b-%Y")
            m = df2.groupby("month")[amt_col].sum()
            monthly = [{"month": k, "revenue": float(v)} for k, v in m.items()]

        return {
            "total_revenue": total_revenue,
            "total_clients": total_clients,
            "total_transactions": len(df),
            "top_clients": top_clients,
            "monthly": monthly,
            "rows": _records(df),
        }

    result, _ = get_or_set("tally:sales", ttl=300, loader=compute)
    return result


@router.get("/stock")
def stock():
    def compute():
        from utils.tally_loader import get_tally_stock_summary, load_tally_stock

        df = load_tally_stock()
        summary = get_tally_stock_summary()
        summary["rows"] = _records(df)
        return summary

    result, _ = get_or_set("tally:stock", ttl=300, loader=compute)
    return result


@router.get("/outstanding")
def outstanding():
    def compute():
        # Mirrors show_tally_intelligence()'s Outstanding tab — load_tally_outstanding()
        # uses pending_amount/client_name/overdue_days, not tally_master's pending/party schema.
        from utils.tally_loader import load_tally_outstanding

        df = load_tally_outstanding()
        if df.empty:
            return {"total_outstanding": 0, "total_bills": 0, "overdue_count": 0,
                    "critical_count": 0, "top_outstanding": [], "ageing": [], "rows": []}

        total_outstanding = float(df["pending_amount"].sum()) if "pending_amount" in df.columns else 0.0
        has_od = "overdue_days" in df.columns
        overdue = df[df["overdue_days"] > 0] if has_od else df.iloc[0:0]
        critical = df[df["overdue_days"] > 45] if has_od else df.iloc[0:0]

        top_outstanding = []
        if "client_name" in df.columns and "pending_amount" in df.columns:
            top = df.groupby("client_name")["pending_amount"].sum().nlargest(10)
            top_outstanding = [{"client": k, "amount": float(v)} for k, v in top.items()]

        ageing = []
        if has_od:
            bins = pd.cut(df["overdue_days"], bins=[-1, 0, 30, 60, 90, 999],
                           labels=["Current", "0-30d", "31-60d", "61-90d", "90+d"])
            counts = bins.value_counts()
            ageing = [{"bucket": str(k), "count": int(v)} for k, v in counts.items()]

        critical_list = []
        if not critical.empty:
            critical_list = [
                {"client": r.get("client_name", ""), "amount": float(r.get("pending_amount", 0)),
                 "overdue_days": float(r.get("overdue_days", 0))}
                for _, r in critical.iterrows()
            ]

        return {
            "total_outstanding": total_outstanding,
            "total_bills": len(df),
            "overdue_count": len(overdue),
            "critical_count": len(critical),
            "top_outstanding": top_outstanding,
            "ageing": ageing,
            "critical_list": critical_list,
            "rows": _records(df),
        }

    result, _ = get_or_set("tally:outstanding", ttl=300, loader=compute)
    return result


@router.get("/purchases")
def purchases():
    def compute():
        from tally_master import get_purchase_analytics
        from utils.tally_purchase_loader import load_tally_purchases

        df = load_tally_purchases()
        analytics = get_purchase_analytics(df)
        analytics["rows"] = _records(df)
        return analytics

    result, _ = get_or_set("tally:purchases", ttl=300, loader=compute)
    return result


@router.get("/analytics")
def analytics(current_rate: float = 84.0, new_rate: float = 89.0):
    def compute():
        from tally_master import get_fx_simulation, get_slow_movers, get_working_capital, load_all_tally_data

        data = load_all_tally_data()
        wc = get_working_capital(data)
        slow_movers = get_slow_movers(data.get("stock", pd.DataFrame()), data.get("sales", pd.DataFrame()))
        fx = get_fx_simulation(data.get("purchases", pd.DataFrame()), current_rate, new_rate)

        return {
            "working_capital": wc,
            "slow_movers": _records(slow_movers),
            "fx_simulation": fx,
        }

    result, _ = get_or_set(f"tally:analytics:{current_rate}:{new_rate}", ttl=300, loader=compute)
    return result


class AskRequest(BaseModel):
    query: str
    history: list[dict] = []


@router.post("/ask")
async def ask(body: AskRequest):
    def run():
        try:
            from tally_mcp import is_connected
            if is_connected():
                from tally_agent import ask_tally_agent_simple
                answer, tools_used = ask_tally_agent_simple(body.query)
                return {"answer": answer, "tools_used": tools_used, "live": True}
        except Exception:
            pass

        from tally_master import ask_tally_ai
        answer = ask_tally_ai(body.query, body.history)
        return {"answer": answer, "tools_used": [], "live": False}

    return await run_in_threadpool(run)


@router.get("/quick-questions")
def quick_questions():
    from tally_master import QUICK_QUESTIONS
    return {"questions": QUICK_QUESTIONS}
