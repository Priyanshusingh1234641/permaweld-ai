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
    # Batch 2 (2026-12-02) — retired tally_master.load_all_tally_data()/
    # get_business_health()/get_working_capital() here: all three read
    # data/tally_exports/*.xlsx, a manual export that stopped being kept
    # current once the real Tally sync (agent_core.tally_history) existed.
    # agent_core.analytics_store.business_overview is the replacement —
    # reads ONLY the real synced store, returns None (never a fabricated
    # 0) for anything not yet synced, and the health score/status can
    # never read "Healthy"/100 while data is missing or stale.
    def compute():
        from agent_core.analytics_store.business_overview import get_live_business_health, get_live_working_capital
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date
        from utils.outstanding_loader import get_outstanding_summary
        from utils.sales_loader import load_all_years
        from utils.stock_loader import get_stock_summary

        health = get_live_business_health()
        wc = get_live_working_capital()

        return {
            "health": health,
            "working_capital": wc,
            "sales_summary": _safe(lambda: _sales_summary(load_all_years())),
            "stock_summary": _safe(get_stock_summary),
            "outstanding_summary": _safe(get_outstanding_summary),
            "as_of": get_tally_data_as_of_date(),
        }

    result, _ = get_or_set("tally:overview", ttl=300, loader=compute)
    return result


def _safe(loader):
    """A missing real-data summary function must degrade to None, never
    take the whole /overview response down."""
    try:
        return loader()
    except Exception:  # noqa: BLE001
        return None


def _sales_summary(df: pd.DataFrame) -> dict | None:
    if df.empty or "gross_total" not in df.columns:
        return None
    return {
        "total_revenue": float(df["gross_total"].sum()),
        "total_transactions": len(df),
        "total_clients": int(df["client_name"].nunique()) if "client_name" in df.columns else None,
    }


@router.get("/sales")
def sales():
    def compute():
        # Batch 2 — was utils.tally_loader.load_tally_sales() (Excel
        # export). utils.sales_loader.load_all_years() is the real,
        # Tally-primary loader the standalone Sales page already uses —
        # SAME column shape (client_name/gross_total/...), so nothing
        # below needs to change.
        from utils.sales_loader import load_all_years

        df = load_all_years()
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
        # Batch 2 — utils.stock_loader is already Tally-primary (stock
        # manager report, then live Tally, Excel only as a last-resort
        # bootstrap fallback — see its own module docstring); was
        # utils.tally_loader.load_tally_stock() (pure Excel export) here.
        from utils.stock_loader import get_stock_summary, load_stock_data

        df = load_stock_data()
        summary = get_stock_summary()
        summary["rows"] = _records(df)
        return summary

    result, _ = get_or_set("tally:stock", ttl=300, loader=compute)
    return result


@router.get("/outstanding")
def outstanding():
    def compute():
        # Batch 2 — was utils.tally_loader.load_tally_outstanding() (Excel
        # export, per-BILL pending_amount/overdue_days). utils.outstanding_
        # loader.load_outstanding() is the real, Tally-primary source
        # (agent_core.tally_history.outstanding_rollup), already
        # aggregated PER CUSTOMER with the six ageing buckets + an
        # aging_category label — a different shape, mapped below rather
        # than reused as-is, since there is no real per-bill overdue_days
        # column to filter on any more.
        from utils.outstanding_loader import load_outstanding

        df = load_outstanding()["sheet1"]
        if df.empty:
            return {"total_outstanding": None, "total_clients": None, "critical_count": None,
                    "high_risk_count": None, "top_outstanding": [], "ageing": [], "critical_list": [], "rows": []}

        total_outstanding = float(df["total_outstanding"].sum())
        critical = df[df["aging_category"] == "Critical (>360 days)"] if "aging_category" in df.columns else df.iloc[0:0]
        high_risk = df[df["aging_category"] == "High (180-360 days)"] if "aging_category" in df.columns else df.iloc[0:0]

        top_outstanding = []
        if "client_name" in df.columns:
            top = df.sort_values("total_outstanding", ascending=False).head(10)
            top_outstanding = [{"client": r["client_name"], "amount": float(r["total_outstanding"])} for _, r in top.iterrows()]

        bucket_cols = ["days_0_30", "days_30_60", "days_60_90", "days_90_180", "days_180_360", "days_360_plus"]
        ageing = [{"bucket": c, "amount": float(df[c].sum())} for c in bucket_cols if c in df.columns]

        critical_list = []
        if not critical.empty:
            critical_list = [
                {"client": r.get("client_name", ""), "amount": float(r.get("total_outstanding", 0))}
                for _, r in critical.iterrows()
            ]

        return {
            "total_outstanding": total_outstanding,
            "total_clients": len(df),
            "critical_count": len(critical),
            "high_risk_count": len(high_risk),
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
        # Batch 2 — was tally_master.get_purchase_analytics() over
        # utils.tally_purchase_loader.load_tally_purchases() (Excel
        # export, no real equivalent existed before this). Real voucher
        # rows come straight from the synced historical store; the
        # vendor/monthly aggregates come from the analytics store's
        # voucher-level `purchase` table (matches Tally's own Purchase
        # Register exactly — see business_overview.get_live_purchase_
        # summary()'s own docstring).
        from agent_core.analytics_store.business_overview import get_live_purchase_summary
        from agent_core.tally_history.store import get_tally_historical_store

        summary = get_live_purchase_summary()
        rows = [r["data"] for r in get_tally_historical_store().list_all("purchase")]
        summary["rows"] = rows[:200]
        return summary

    result, _ = get_or_set("tally:purchases", ttl=300, loader=compute)
    return result


@router.get("/analytics")
def analytics(current_rate: float = 84.0, new_rate: float = 89.0):
    def compute():
        # Batch 2 — working_capital is now the real, synced-store-backed
        # figure (agent_core.analytics_store.business_overview). slow_
        # movers/fx_simulation had no real (non-Excel) data source found
        # this phase — honestly "Not available" rather than a fabricated
        # replacement; tracked in docs/AUDIT_SUMMARY.md as a follow-up.
        from agent_core.analytics_store.business_overview import get_live_working_capital

        return {
            "working_capital": get_live_working_capital(),
            "slow_movers": None,
            "fx_simulation": None,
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
