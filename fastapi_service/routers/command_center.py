"""
Daily Briefing + Dollar Intelligence — the two genuinely-new parts of the old
AI Command Center. "Ask Anything" isn't ported (it's the same context+ask_claude
pattern as Global Search) and the old Daily Briefing/Dollar Intelligence code
paths (root orchestrator.py, dollar_history.py) were confirmed broken/missing —
this wraps agents/orchestrator.py's MasterOrchestrator instead, which is
self-contained and actually works.
"""
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.cache import get_or_set, invalidate

router = APIRouter()


@router.get("/daily-briefing")
async def daily_briefing(force_refresh: bool = False):
    def compute():
        from agents.orchestrator import get_orchestrator
        return get_orchestrator().run_all()

    if force_refresh:
        invalidate("command-center:briefing")

    # Runs 5 agents + a Claude summary call, so cache generously (30 min).
    data, _ = await run_in_threadpool(
        get_or_set, "command-center:briefing", 1800, compute
    )
    return data


@router.get("/last-report")
def last_report():
    from agents.orchestrator import get_orchestrator
    return get_orchestrator().load_last_report()


@router.get("/dollar")
def dollar_intelligence():
    def compute():
        from agents.orchestrator import get_dollar_trend
        return get_dollar_trend()

    data, _ = get_or_set("command-center:dollar", ttl=1800, loader=compute)
    return data


class QueryRequest(BaseModel):
    query: str
    agent: str = "all"


@router.post("/query")
async def query(body: QueryRequest):
    def compute():
        from agents.orchestrator import get_orchestrator
        return get_orchestrator().query(body.query, body.agent)

    answer = await run_in_threadpool(compute)
    return {"answer": answer}
