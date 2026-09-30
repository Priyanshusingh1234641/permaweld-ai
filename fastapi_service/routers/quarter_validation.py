import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


def _records(df: pd.DataFrame, limit: int = 100) -> list:
    if df is None or df.empty:
        return []
    return df.fillna("").head(limit).to_dict(orient="records")


@router.get("/report")
def report():
    def compute():
        from quarter_validation import get_quarter_validation_report
        r = get_quarter_validation_report()
        return {
            "quarter": r["quarter"],
            "period": r["period"],
            "current_revenue": r["current_revenue"],
            "current_orders": r["current_orders"],
            "quarterly_data": _records(r["quarterly_data"]),
            "top_customers": _records(r["top_customers"]),
            "customer_movement": _records(r["customer_movement"]),
        }

    data, _ = get_or_set("quarter-validation:report", ttl=600, loader=compute)
    return data


@router.get("/ai-validation")
async def ai_validation():
    def compute():
        from quarter_validation import get_quarter_validation_report, validate_with_ai
        report_data = get_quarter_validation_report()
        return validate_with_ai(report_data)

    validation = await run_in_threadpool(compute)
    return {"validation": validation}
