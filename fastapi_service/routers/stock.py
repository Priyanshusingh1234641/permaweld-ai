import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()


class DispatchUpdate(BaseModel):
    product_name: str
    quantity: float
    reference: str = ""


@router.get("/summary")
def summary():
    from utils.stock_loader import get_stock_summary
    data, _ = get_or_set("stock:summary", ttl=60, loader=get_stock_summary)
    return data


@router.get("/products")
def products(category: str | None = None):
    from utils.stock_loader import get_product_list
    data, _ = get_or_set(f"stock:products:{category or 'all'}", ttl=60,
                          loader=lambda: get_product_list(category))
    return {"products": data}


@router.get("/products/{product_name}")
def product_detail(product_name: str):
    from utils.stock_loader import get_product_details
    detail = get_product_details(product_name)
    if not detail:
        raise HTTPException(status_code=404, detail="Product not found")
    return detail


@router.get("/dispatch-log")
def dispatch_log():
    # Bug found and fixed this session (Batch 4 / next-app migration):
    # this route pre-existed but had no caller until now (confirmed by
    # grep — no Express pass-through, no web/ page). Deliveries still in
    # transit have a blank "Delivery Date" cell, which pandas represents
    # as float NaN, not empty string — `df.to_dict()` then handed a raw
    # NaN straight to Python's stdlib `json.dumps` (via FastAPI's default
    # JSONResponse), which rejects NaN as non-compliant JSON and 500'd
    # on every real call. Fix is at this API boundary only — replacing
    # NaN/NaT with None (→ JSON null) — utils/stock_loader.py's parsing
    # itself is untouched.
    from utils.stock_loader import get_dispatch_df
    df, _ = get_or_set("stock:dispatch", ttl=60, loader=get_dispatch_df)
    if df.empty:
        return {"rows": []}
    clean = df.astype(object).where(pd.notnull(df), None)
    return {"rows": clean.to_dict(orient="records")}


@router.post("/dispatch")
def record_dispatch(body: DispatchUpdate):
    from utils.stock_loader import update_stock_dispatch
    ok = update_stock_dispatch(body.product_name, body.quantity, body.reference)
    if not ok:
        raise HTTPException(status_code=500, detail="Failed to record dispatch")
    invalidate("stock:")  # only stock's own cache entries, not overview/search
    return {"status": "ok"}
