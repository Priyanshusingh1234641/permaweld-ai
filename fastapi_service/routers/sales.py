import pandas as pd
from fastapi import APIRouter

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


def _load(year: str) -> pd.DataFrame:
    from utils.sales_loader import load_register_by_year
    df = load_register_by_year(year)
    return df.loc[:, ~df.columns.duplicated()] if not df.empty else df


@router.get("/years")
def years():
    from utils.sales_loader import get_available_years
    return {"years": get_available_years()}


@router.get("/overview")
def overview(year: str):
    def compute():
        df = _load(year)
        if df.empty:
            return {"total_revenue": 0, "total_clients": 0, "total_transactions": 0,
                    "monthly": [], "top_clients": [], "product_mix": [], "quarterly": []}

        df["gross_total"] = pd.to_numeric(df.get("gross_total"), errors="coerce").fillna(0)
        total_revenue = float(df["gross_total"].sum())
        total_clients = int(df["client_name"].dropna().nunique()) if "client_name" in df.columns else 0

        monthly = []
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"], errors="coerce")
            m = df.dropna(subset=["date"]).groupby(df["date"].dt.to_period("M"))["gross_total"].sum()
            monthly = [{"month": str(k), "revenue": float(v)} for k, v in m.items()]

            q = df.dropna(subset=["date"]).groupby(df["date"].dt.to_period("Q"))["gross_total"].sum()
            quarterly = [{"quarter": str(k), "revenue": float(v)} for k, v in q.items()]
        else:
            quarterly = []

        top_clients = []
        if "client_name" in df.columns:
            tc = df.groupby("client_name")["gross_total"].sum().nlargest(8)
            top_clients = [{"client": k, "revenue": float(v)} for k, v in tc.items()]

        product_mix = []
        if "product" in df.columns:
            pm = df.groupby("product")["gross_total"].sum().nlargest(10)
            product_mix = [{"product": k, "revenue": float(v)} for k, v in pm.items()]

        return {
            "total_revenue": total_revenue,
            "total_clients": total_clients,
            "total_transactions": len(df),
            "monthly": monthly,
            "quarterly": quarterly,
            "top_clients": top_clients,
            "product_mix": product_mix,
        }

    data, _ = get_or_set(f"sales:overview:{year}", ttl=300, loader=compute)
    return data


@router.get("/clients")
def clients(year: str):
    def compute():
        df = _load(year)
        if df.empty or "client_name" not in df.columns:
            return {"rows": []}
        df["gross_total"] = pd.to_numeric(df.get("gross_total"), errors="coerce").fillna(0)
        grouped = df.groupby("client_name").agg(
            revenue=("gross_total", "sum"), transactions=("gross_total", "count")
        ).reset_index().sort_values("revenue", ascending=False)
        return {"rows": grouped.to_dict(orient="records")}

    data, _ = get_or_set(f"sales:clients:{year}", ttl=300, loader=compute)
    return data


@router.get("/monthly")
def monthly(year: str):
    def compute():
        df = _load(year)
        if df.empty or "date" not in df.columns:
            return {"rows": []}
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["gross_total"] = pd.to_numeric(df.get("gross_total"), errors="coerce").fillna(0)
        grouped = df.dropna(subset=["date"]).groupby(df["date"].dt.to_period("M")).agg(
            revenue=("gross_total", "sum"), transactions=("gross_total", "count")
        )
        rows = [{"month": str(k), "revenue": float(v["revenue"]), "transactions": int(v["transactions"])}
                for k, v in grouped.iterrows()]
        return {"rows": rows}

    data, _ = get_or_set(f"sales:monthly:{year}", ttl=300, loader=compute)
    return data
