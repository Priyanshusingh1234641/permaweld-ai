import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()

# RBAC audit fix (2026-11-19, Fix 5) — this is a genuine Claude call
# (~30-35s observed live), uncached before this fix: every single GET
# recomputed revenue/risks/demand AND re-ran the LLM from scratch, every
# time, with no way to get back a prior result quickly. Cached for 6
# hours (far longer than /revenue /demand /risks's own 10-minute TTL — a
# strategic summary doesn't need to track minute-to-minute data changes
# the way those raw numbers do) so a page revisit is near-instant;
# `regenerate=true` bypasses the cache outright for an explicit,
# on-demand refresh. `generatedAt` travels inside the cached value
# itself (not services/cache.py's own internal timestamp, which nothing
# else exposes) so the frontend can show exactly how stale/fresh what
# it's looking at is.
AI_SUMMARY_CACHE_TTL_SECONDS = 6 * 60 * 60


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
async def ai_summary(regenerate: bool = False):
    def compute():
        from datetime import datetime, timezone

        from forecasting import analyze_business_risks, forecast_next_month_revenue, get_ai_forecast, predict_stock_demand
        f = forecast_next_month_revenue()
        risks_list = analyze_business_risks()
        demand_df = predict_stock_demand()
        summary = get_ai_forecast(f, risks_list, demand_df)
        return {"summary": summary, "generatedAt": datetime.now(timezone.utc).isoformat()}

    def get_or_compute():
        if regenerate:
            invalidate("forecasting:ai-summary")
        data, _ = get_or_set("forecasting:ai-summary", ttl=AI_SUMMARY_CACHE_TTL_SECONDS, loader=compute)
        return data

    return await run_in_threadpool(get_or_compute)
