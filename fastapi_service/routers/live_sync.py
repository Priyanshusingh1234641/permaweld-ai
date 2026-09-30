import pandas as pd
from fastapi import APIRouter

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


def _records(df: pd.DataFrame, limit: int = 50) -> list:
    if df is None or df.empty:
        return []
    return df.fillna("").head(limit).to_dict(orient="records")


@router.get("/status")
def status():
    from live_sync import get_live_status
    data = get_live_status()
    data["sync_status"] = {**data["sync_status"], "files": data["sync_status"].get("files", {})}
    return data


@router.post("/sync")
def sync():
    from live_sync import run_sync
    return run_sync()


@router.get("/today-summary")
def today_summary():
    from live_sync import get_today_summary
    summary = get_today_summary()
    if "recent_sales" in summary:
        summary["recent_sales"] = _records(summary["recent_sales"])
    return summary
