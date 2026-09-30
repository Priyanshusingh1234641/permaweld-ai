"""Business & Customer Pattern Intelligence API — Phase 32. Thin HTTP layer
only; all real logic lives in agent_core/pattern_intelligence/. Role
enforcement happens at the Express layer (server/src/routes/
patternIntelligence.routes.ts), PLUS agent_core.pattern_intelligence.service
enforces md-only again internally (the same defense-in-depth pattern
agent_core.outstanding_intelligence / agent_core.stock_intelligence /
agent_core.operations.kill_switch already use)."""
from fastapi import APIRouter, HTTPException, Query

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai

router = APIRouter()


@router.get("")
def business_patterns(role: str = Query(default="md")):
    from agent_core.pattern_intelligence.service import UnauthorizedPatternIntelligenceError, get_business_pattern_intelligence

    try:
        return get_business_pattern_intelligence(role=role)
    except UnauthorizedPatternIntelligenceError as e:
        raise HTTPException(status_code=403, detail=str(e))


@router.get("/customer/{canonical_customer_id}")
def customer_patterns(canonical_customer_id: str, role: str = Query(default="md")):
    from agent_core.pattern_intelligence.service import UnauthorizedPatternIntelligenceError, get_customer_pattern_intelligence

    try:
        return get_customer_pattern_intelligence(canonical_customer_id, role=role)
    except UnauthorizedPatternIntelligenceError as e:
        raise HTTPException(status_code=403, detail=str(e))
