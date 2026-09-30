import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


def _records(df: pd.DataFrame, limit: int = 200) -> list:
    if df is None or df.empty:
        return []
    return df.fillna("").head(limit).to_dict(orient="records")


@router.get("/revenue")
def revenue():
    def compute():
        from forecasting import forecast_next_month_revenue
        f = forecast_next_month_revenue()
        if "monthly_data" in f:
            f = {**f, "monthly_data": _records(f["monthly_data"])}
        return f

    data, _ = get_or_set("forecasting:revenue", ttl=600, loader=compute)
    return data


@router.get("/demand")
def demand():
    def compute():
        from forecasting import predict_stock_demand
        return {"rows": _records(predict_stock_demand(), limit=300)}

    data, _ = get_or_set("forecasting:demand", ttl=600, loader=compute)
    return data


@router.get("/risks")
def risks():
    def compute():
        from forecasting import analyze_business_risks
        return {"risks": analyze_business_risks()}

    data, _ = get_or_set("forecasting:risks", ttl=600, loader=compute)
    return data


@router.get("/ai-summary")
async def ai_summary():
    def compute():
        from forecasting import analyze_business_risks, forecast_next_month_revenue, get_ai_forecast, predict_stock_demand
        f = forecast_next_month_revenue()
        risks_list = analyze_business_risks()
        demand_df = predict_stock_demand()
        return get_ai_forecast(f, risks_list, demand_df)

    summary = await run_in_threadpool(compute)
    return {"summary": summary}
