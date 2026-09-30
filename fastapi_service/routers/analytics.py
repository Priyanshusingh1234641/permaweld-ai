import pandas as pd
from fastapi import APIRouter

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


@router.get("/year-comparison")
def year_comparison(year1: str, year2: str):
    def compute():
        from utils.sales_loader import load_register_by_year

        df1 = load_register_by_year(year1)
        df2 = load_register_by_year(year2)
        if df1.empty or df2.empty:
            return {"error": "Not enough data for comparison"}

        rev1 = float(pd.to_numeric(df1.get("gross_total", pd.Series()), errors="coerce").sum())
        rev2 = float(pd.to_numeric(df2.get("gross_total", pd.Series()), errors="coerce").sum())
        cl1 = int(df1["client_name"].nunique()) if "client_name" in df1.columns else 0
        cl2 = int(df2["client_name"].nunique()) if "client_name" in df2.columns else 0
        tr1, tr2 = len(df1), len(df2)

        rev_growth = ((rev2 - rev1) / rev1 * 100) if rev1 > 0 else 0
        cl_growth = ((cl2 - cl1) / cl1 * 100) if cl1 > 0 else 0

        monthly_comparison = []
        if "date" in df1.columns and "date" in df2.columns:
            month_names = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
                           7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}
            d1 = df1.copy()
            d2 = df2.copy()
            d1["date"] = pd.to_datetime(d1["date"], errors="coerce")
            d2["date"] = pd.to_datetime(d2["date"], errors="coerce")
            m1 = d1.groupby(d1["date"].dt.month)["gross_total"].sum()
            m2 = d2.groupby(d2["date"].dt.month)["gross_total"].sum()
            for month_num in sorted(set(m1.index) | set(m2.index)):
                monthly_comparison.append({
                    "month": month_names.get(int(month_num), str(month_num)),
                    "year1": float(m1.get(month_num, 0)),
                    "year2": float(m2.get(month_num, 0)),
                })

        top_clients_comparison = []
        new_clients = lost_clients = retained = 0
        if "client_name" in df1.columns and "client_name" in df2.columns:
            top1 = df1.groupby("client_name")["gross_total"].sum().nlargest(10)
            top2 = df2.groupby("client_name")["gross_total"].sum().nlargest(10)
            all_clients = set(top1.index) | set(top2.index)
            for c in all_clients:
                v1, v2 = float(top1.get(c, 0)), float(top2.get(c, 0))
                growth = ((v2 - v1) / v1 * 100) if v1 > 0 else 0
                top_clients_comparison.append({"client": c, "year1": v1, "year2": v2, "growth_pct": round(growth, 1)})
            top_clients_comparison.sort(key=lambda x: x["year2"], reverse=True)

            clients1 = set(df1["client_name"].dropna().unique())
            clients2 = set(df2["client_name"].dropna().unique())
            new_clients = len(clients2 - clients1)
            lost_clients = len(clients1 - clients2)
            retained = len(clients1 & clients2)

        return {
            "year1": year1, "year2": year2,
            "revenue1": rev1, "revenue2": rev2, "revenue_growth_pct": round(rev_growth, 1),
            "clients1": cl1, "clients2": cl2, "client_growth_pct": round(cl_growth, 1),
            "transactions1": tr1, "transactions2": tr2,
            "monthly_comparison": monthly_comparison,
            "top_clients_comparison": top_clients_comparison[:10],
            "new_clients": new_clients, "lost_clients": lost_clients, "retained_clients": retained,
        }

    data, _ = get_or_set(f"analytics:year-comparison:{year1}:{year2}", ttl=600, loader=compute)
    return data


@router.get("/growth")
def growth(year: str):
    def compute():
        from utils.sales_loader import load_register_by_year

        reg = load_register_by_year(year)
        if reg.empty or "date" not in reg.columns or "gross_total" not in reg.columns:
            return {"monthly": [], "best_month": None, "worst_month": None, "monthly_avg": 0, "rolling_avg_3m": None}

        reg = reg.copy()
        reg["date"] = pd.to_datetime(reg["date"], errors="coerce")
        reg["gross_total"] = pd.to_numeric(reg["gross_total"], errors="coerce").fillna(0)
        reg["month_num"] = reg["date"].dt.to_period("M")
        reg["month"] = reg["date"].dt.strftime("%b-%Y")

        monthly = reg.groupby(["month_num", "month"])["gross_total"].sum().reset_index().sort_values("month_num")
        monthly["growth_pct"] = monthly["gross_total"].pct_change() * 100
        monthly["cumulative"] = monthly["gross_total"].cumsum()
        monthly["rolling_avg"] = monthly["gross_total"].rolling(3).mean()

        client_growth = []
        if "client_name" in reg.columns:
            cg = reg.groupby(reg["date"].dt.to_period("M").astype(str))["client_name"].nunique()
            client_growth = [{"month": k, "unique_clients": int(v)} for k, v in cg.items()]

        best = monthly.loc[monthly["gross_total"].idxmax()]
        worst = monthly.loc[monthly["gross_total"].idxmin()]

        return {
            "monthly": [
                {"month": r["month"], "revenue": float(r["gross_total"]),
                 "growth_pct": None if pd.isna(r["growth_pct"]) else round(r["growth_pct"], 1),
                 "cumulative": float(r["cumulative"])}
                for _, r in monthly.iterrows()
            ],
            "client_growth": client_growth,
            "best_month": {"month": best["month"], "revenue": float(best["gross_total"])},
            "worst_month": {"month": worst["month"], "revenue": float(worst["gross_total"])},
            "monthly_avg": float(monthly["gross_total"].mean()),
            "rolling_avg_3m": None if monthly["rolling_avg"].isna().all() else float(monthly["rolling_avg"].iloc[-1]),
        }

    data, _ = get_or_set(f"analytics:growth:{year}", ttl=600, loader=compute)
    return data


@router.get("/seasonal")
def seasonal(year: str):
    def compute():
        from utils.sales_loader import load_register_by_year

        reg = load_register_by_year(year)
        if reg.empty or "date" not in reg.columns or "gross_total" not in reg.columns:
            return {"months": [], "quarters": [], "peak_month": None, "low_month": None, "product_seasonality": []}

        reg = reg.copy()
        reg["date"] = pd.to_datetime(reg["date"], errors="coerce")
        reg["month_name"] = reg["date"].dt.strftime("%B")
        reg["month_num"] = reg["date"].dt.month
        reg["quarter"] = reg["date"].dt.quarter
        reg["gross_total"] = pd.to_numeric(reg["gross_total"], errors="coerce").fillna(0)

        season = reg.groupby(["month_num", "month_name"]).agg(
            avg_revenue=("gross_total", "mean"), total_revenue=("gross_total", "sum"),
            transactions=("gross_total", "count")
        ).reset_index().sort_values("month_num")

        qtr = reg.groupby("quarter").agg(revenue=("gross_total", "sum"), transactions=("gross_total", "count")).reset_index()

        product_seasonality = []
        if "product" in reg.columns:
            top_products = reg.groupby("product")["gross_total"].sum().nlargest(5).index.tolist()
            ps = reg[reg["product"].isin(top_products)].groupby(["month_name", "product"])["gross_total"].sum().reset_index()
            product_seasonality = [
                {"month": r["month_name"], "product": r["product"], "revenue": float(r["gross_total"])}
                for _, r in ps.iterrows()
            ]

        peak = season.loc[season["total_revenue"].idxmax()]
        low = season.loc[season["total_revenue"].idxmin()]

        return {
            "months": [
                {"month": r["month_name"], "total_revenue": float(r["total_revenue"]),
                 "avg_revenue": float(r["avg_revenue"]), "transactions": int(r["transactions"])}
                for _, r in season.iterrows()
            ],
            "quarters": [
                {"quarter": f"Q{int(r['quarter'])}", "revenue": float(r["revenue"]), "transactions": int(r["transactions"])}
                for _, r in qtr.iterrows()
            ],
            "peak_month": {"month": peak["month_name"], "revenue": float(peak["total_revenue"])},
            "low_month": {"month": low["month_name"], "revenue": float(low["total_revenue"])},
            "product_seasonality": product_seasonality,
        }

    data, _ = get_or_set(f"analytics:seasonal:{year}", ttl=600, loader=compute)
    return data
