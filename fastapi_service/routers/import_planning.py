import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set

router = APIRouter()


def _records(df: pd.DataFrame, limit: int = 300) -> list:
    if df is None or df.empty:
        return []
    return df.fillna("").head(limit).to_dict(orient="records")


@router.get("/velocity")
def velocity():
    def compute():
        from import_planning import get_sales_velocity, get_stock_table_last_updated
        return {"rows": _records(get_sales_velocity()), "source_last_updated": get_stock_table_last_updated()}

    data, _ = get_or_set("import-planning:velocity", ttl=600, loader=compute)
    return data


@router.get("/stock-aging")
def stock_aging():
    def compute():
        from import_planning import get_stock_aging_analysis, get_stock_table_last_updated
        return {"rows": _records(get_stock_aging_analysis()), "source_last_updated": get_stock_table_last_updated()}

    data, _ = get_or_set("import-planning:stock-aging", ttl=600, loader=compute)
    return data


@router.get("/plan")
def plan(budget_inr: float = 2000000):
    def compute():
        from import_planning import generate_import_plan, get_stock_table_last_updated
        return {"rows": _records(generate_import_plan(budget_inr)), "source_last_updated": get_stock_table_last_updated()}

    data, _ = get_or_set(f"import-planning:plan:{budget_inr}", ttl=600, loader=compute)
    return data


@router.get("/capital-allocation")
def capital_allocation(available_capital: float = 1000000):
    def compute():
        from import_planning import allocate_capital, get_stock_table_last_updated
        result = allocate_capital(available_capital)
        if isinstance(result.get("product_allocation"), pd.DataFrame):
            result["product_allocation"] = _records(result["product_allocation"])
        if isinstance(result.get("category_summary"), pd.DataFrame):
            result["category_summary"] = _records(result["category_summary"])
        result["source_last_updated"] = get_stock_table_last_updated()
        return result

    data, _ = get_or_set(f"import-planning:capital:{available_capital}", ttl=600, loader=compute)
    return data


@router.get("/fx-impact")
def fx_impact():
    def compute():
        from import_planning import get_fx_impact_analysis, get_stock_table_last_updated
        return {"rows": _records(get_fx_impact_analysis()), "source_last_updated": get_stock_table_last_updated()}

    data, _ = get_or_set("import-planning:fx", ttl=600, loader=compute)
    return data


@router.get("/ai-import-advice")
async def ai_import_advice(budget: float = 2000000):
    def compute():
        from import_planning import generate_import_plan, get_ai_import_advice
        p = generate_import_plan(budget)
        return get_ai_import_advice(budget, p)

    advice = await run_in_threadpool(compute)
    return {"advice": advice}


@router.get("/ai-capital-advice")
async def ai_capital_advice(capital: float = 1000000):
    def compute():
        from import_planning import allocate_capital, get_ai_capital_advice
        a = allocate_capital(capital)
        return get_ai_capital_advice(capital, a)

    advice = await run_in_threadpool(compute)
    return {"advice": advice}
