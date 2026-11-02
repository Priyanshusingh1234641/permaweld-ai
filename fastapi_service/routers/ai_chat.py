"""Claude business reasoning endpoint — Phase 42.

Thin router. All real logic lives in agent_core.llm.service.
ask_business_question(), which already never raises (see that module's
docstring) — the try/except here is a final defensive safety net only, so
this endpoint can NEVER 500 the app just because Claude (an external
service) is unavailable or misbehaves (Requirement 23).

get_recommendations is one of several tools whose implementation lives
here rather than in agent_core/llm/tools.py: it needs
services.daily_summary.build_recommendation_feed(), which — like
business_intelligence.py's own recommendation_feed cross-reference — is a
fastapi_service-layer-only dependency (agent_core never imports
fastapi_service). Same 4-agent dispatch pattern already used there.
Phase 71 adds get_quotation_by_reference/get_invoice_by_reference for the
same layering reason (routers.quotation and the repo-root modules_data
module are both outside agent_core).
"""
from __future__ import annotations

from typing import Any, Literal

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()


# Phase 63 — one prior turn of THIS conversation, as the frontend's own
# already-displayed question/answer pair. Validated strictly here (role
# literal, bounded length) so a malformed request fails fast with a clear
# 422 — agent_core.llm.service._sanitize_history() is the defense-in-depth
# layer behind this for anything that reaches it some other way, never the
# only check.
class AiChatHistoryMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AiChatRequest(BaseModel):
    message: str
    role: str
    username: str
    # Phase 52 — "text" (default, unchanged behavior) or "voice". Selects
    # only the system-prompt brevity note and the telemetry bucket
    # (agent_core/llm/service.py's own doc) — never a second Claude client
    # or a different tool/RBAC path.
    channel: str = "text"
    # Phase 63 — prior turns of this conversation, oldest first, as the
    # caller's own already-displayed history (no new backend session
    # store). Capped generously here (service.py applies the real,
    # smaller MAX_HISTORY_MESSAGES bound) — this limit exists only to
    # reject a pathological request body outright rather than silently
    # truncating a huge one.
    history: list[AiChatHistoryMessage] = Field(default_factory=list, max_length=40)
    # Phase 66 — optional opaque grouping key for the NEW persistent
    # conversation-memory store (agent_core/memory/conversation_memory_store.py).
    # Has no effect on `history` or on this call's own Claude request —
    # ask_business_question() falls back to a (channel, username, day)
    # grouping when omitted. Never trusted for anything beyond grouping
    # this user's OWN later-saved turns.
    conversation_id: str | None = None
    # Phase 90 — Screen-Aware JARVIS. The frontend's own already-normalized
    # screen label (next-app/lib/screen-context.ts) for the page the user is
    # currently viewing, or omitted entirely when the current route isn't a
    # recognized page. Bounded length here purely to reject a malformed
    # request outright — agent_core/llm/system_prompt.py applies the real,
    # authoritative check (a strict route-shape regex) before this value
    # ever becomes part of a system instruction, since it is UNTRUSTED
    # CONTEXT regardless of what reaches this endpoint.
    current_screen: str | None = Field(default=None, max_length=200)
    # Generative JARVIS Voice — only ever read when channel == "voice"
    # (agent_core/llm/system_prompt.py's build_system_prompt() ignores it
    # otherwise, same fail-safe pattern current_screen already uses).
    # Already resolved to one concrete value by the frontend before this
    # request is sent — "Auto" never reaches the backend as a literal
    # value, it's resolved client-side first (see the frontend's own
    # resolveAutoLanguage()). Bounded length purely to reject a malformed
    # request outright, same reasoning as current_screen's own Field().
    voice_language: str | None = Field(default=None, max_length=20)


def _tool_get_recommendations(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    if role != "md":
        return {"status": "UNAUTHORIZED", "reason": f"role {role!r} is not authorized to view recommendations"}
    try:
        from routers.agent_core_test import _dispatch
        from services.daily_summary import build_recommendation_feed

        sales = _dispatch("sales_intelligence_agent", role, {"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]})
        outstanding = _dispatch("outstanding_agent", role, {"capabilities": ["TOTAL_OUTSTANDING", "AGING_ANALYSIS", "OVERDUE_ANALYSIS", "RISK_ANALYSIS", "COLLECTION_PRIORITY", "TREND_ANALYSIS"]})
        stock = _dispatch("inventory_agent", role, {"modes": ["SUMMARY", "LOW_STOCK"]})
        risks = _dispatch("business_monitoring_agent", role, {"signals": ["revenue", "inventory_risk", "outstanding_risk", "sales_risk", "forecast_risk"]})
        feed = build_recommendation_feed(sales, outstanding, stock, risks)
    except Exception:
        return {"status": "NOT_AVAILABLE", "reason": "Recommendation feed could not be computed right now."}
    return {"status": "OBSERVED" if feed else "NOT_AVAILABLE", "recommendations": feed[:10]}


# Phase 50 Section 3/5/14 — found via real latency measurement (not
# assumption): agent_core.llm.tools.tool_get_business_intelligence() and
# tool_get_sales_intelligence() each take ~2.5-4.4 real seconds per call
# (management_business_intelligence() recomposes sales/stock/outstanding
# internally; the sales_intelligence_agent dispatch alone is ~2.5s) —
# versus ~25-60ms for the outstanding/stock tools. fastapi_service/routers/
# business_intelligence.py's OWN endpoint already accepts a 5-minute-stale
# cache for the same underlying kind of data (services/cache.py's
# get_or_set, the exact same helper command_center.py's daily briefing
# already uses) — this reuses that identical, already-proven-safe
# tradeoff for the two AI tools that compose the same expensive
# aggregations, rather than inventing new cache infrastructure. Both
# tools take no arguments (see their TOOL_SCHEMAS input_schema — empty
# properties), so a role-keyed cache key is the complete, correct key:
# no other parameter exists that could vary the result. Lives here (not
# in agent_core/llm/tools.py) because agent_core deliberately never
# imports fastapi_service (see business_intelligence.py's own docstring)
# — same reason _tool_get_recommendations above lives here rather than in
# tools.py, and the same override-via-extra_tool_executors mechanism.
def _tool_get_business_intelligence_cached(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from services.cache import get_or_set

    from agent_core.llm.tools import tool_get_business_intelligence

    data, _ = get_or_set(f"ai-tool:business-intelligence:{role}", 300, lambda: tool_get_business_intelligence(args, role))
    return data


def _tool_get_sales_intelligence_cached(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from services.cache import get_or_set

    from agent_core.llm.tools import tool_get_sales_intelligence

    data, _ = get_or_set(f"ai-tool:sales-intelligence:{role}", 300, lambda: tool_get_sales_intelligence(args, role))
    return data


# Phase 63 — closes a real gap found by audit: Phase 59's Payment
# Collection Intelligence & Cash Flow Monitoring (near-term cash
# visibility buckets, recorded receipts from both the manual desk3 form
# and real Tally RECEIPT/PAYMENT vouchers, collection priority/risk) was
# built but never exposed to the AI assistant — "which invoices are
# overdue, and by how much" / "what payments were received" had no tool
# path at all until this one. Lives here (not agent_core/llm/tools.py)
# for the same reason get_recommendations/get_business_intelligence do:
# services.collection_intelligence_service is a fastapi_service-layer
# module, and agent_core never imports fastapi_service.
#
# get_dashboard(role) takes no arguments (role only), so — exactly like
# the two cached tools above — a role-keyed 300s cache is the complete,
# correct key; customer_name filtering happens AFTER the cached fetch,
# never as part of the cache key, mirroring
# agent_core.llm.tools.tool_get_outstanding_intelligence's own pattern.
def _tool_get_collection_intelligence(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from services.cache import get_or_set
    from services.collection_intelligence_service import get_customer_receipts, get_dashboard

    from agent_core.customer_history.keys import normalize_customer_name
    from agent_core.llm.tools import _data_freshness, _resolve_customer_identity

    try:
        dashboard, _ = get_or_set(f"ai-tool:collection-intelligence:{role}", 300, lambda: get_dashboard(role))
    except PermissionError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}

    # Data minimization (Requirement 11) — the dashboard's own
    # outstanding_freshness already carries internal fields (path, hashes)
    # with no meaning to a business answer; _data_freshness() reads the
    # SAME underlying record but returns only the business-relevant ones,
    # the identical trimming every other tool's freshness citation uses.
    outstanding_freshness = _data_freshness("outstanding_data.xlsx")

    customer_name = args.get("customer_name")
    canonical_customer_id = args.get("canonical_customer_id")
    if customer_name or canonical_customer_id:
        identity = _resolve_customer_identity(customer_name, canonical_customer_id)
        if not identity["resolved"]:
            return {"status": identity["status"], "reason": identity["reason"]}

        priorities = dashboard.get("collection_priorities") or []
        matches = [p for p in priorities if normalize_customer_name(p.get("client", "")) in identity["match_names"]]

        try:
            receipts = get_customer_receipts(identity["display_name"], role)
        except PermissionError as exc:
            receipts = {"status": "UNAUTHORIZED", "reason": str(exc)}

        return {
            "status": "OBSERVED" if matches else "NOT_AVAILABLE",
            "canonical_customer_id": identity["canonical_customer_id"],
            "display_name": identity["display_name"],
            "collection_priority": matches[0] if matches else None,
            "recorded_receipts": receipts,
            "outstanding_freshness": outstanding_freshness,
        }

    top_priorities = sorted(dashboard.get("collection_priorities") or [], key=lambda c: c.get("total_outstanding") or 0, reverse=True)[:10]
    return {
        "generated_for_date": dashboard.get("generated_for_date"),
        "number_of_customers_with_outstanding": dashboard.get("number_of_customers_with_outstanding"),
        "top_collection_priorities": top_priorities,
        "cash_visibility": dashboard.get("cash_visibility"),
        "outstanding_freshness": outstanding_freshness,
        "data_authority_note": dashboard.get("data_authority_note"),
    }


# Phase 71 — closes a real gap: no tool existed to look up ONE quotation
# or invoice by its own reference number (get_customer_360's
# quotation_history is CUSTOMER-scoped, not reference-scoped). Both live
# here, not agent_core/llm/tools.py, for the same layering reason
# _tool_get_recommendations above does: routers.quotation and the
# repo-root modules_data module are both fastapi_service-layer/outside-
# agent_core dependencies. Both are read-only (never call _save_log or
# save_sales_invoice) and bounded (never return more than 5 matches) per
# the same data-minimization convention every other tool here follows.
def _tool_get_quotation_by_reference(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    reference = str(args.get("reference") or "").strip()
    if not reference:
        return {"status": "INVALID_REQUEST", "reason": "No quotation reference was provided."}

    from routers.quotation import _load_log

    needle = reference.casefold()
    matches = [q for q in _load_log() if needle in str(q.get("quote_no", "")).casefold()]
    if not matches:
        return {"status": "NOT_AVAILABLE", "reason": f"No quotation matching {reference!r} was found."}

    # Phase 72 — only attach a ui_action when the reference resolved to
    # EXACTLY one real quotation; an ambiguous (2+ match) result must never
    # suggest opening "the" quotation — Claude is expected to ask the user
    # which one they mean first (see this tool's own schema description).
    ui_action = None
    if len(matches) == 1:
        from agent_core.llm.actions import build_ui_action

        ui_action = build_ui_action("OPEN_QUOTATION", {"quote_no": matches[0]["quote_no"]})
    return {"status": "OBSERVED", "match_count": len(matches), "quotations": matches[:5], "ui_action": ui_action}


def _tool_get_invoice_by_reference(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    reference = str(args.get("reference") or "").strip()
    if not reference:
        return {"status": "INVALID_REQUEST", "reason": "No invoice reference was provided."}

    from modules_data import load_sales_invoices

    needle = reference.casefold()
    matches = [inv for inv in load_sales_invoices() if needle in str(inv.get("invoice_no", "")).casefold()]
    if not matches:
        return {"status": "NOT_AVAILABLE", "reason": f"No invoice matching {reference!r} was found."}

    # Phase 72 — same single-match-only rule as the quotation tool above.
    ui_action = None
    if len(matches) == 1:
        from agent_core.llm.actions import build_ui_action

        ui_action = build_ui_action("OPEN_INVOICE", {"invoice_no": matches[0]["invoice_no"]})
    return {"status": "OBSERVED", "match_count": len(matches), "invoices": matches[:5], "ui_action": ui_action}


# Phase 72 — "Is quotation ka PDF bana do" / voice-triggered PDF generation
# for ONE real quotation. Deliberately does NOT call generate_quotation_pdf()
# itself (that would generate the PDF bytes twice — once here "to check",
# once again when the frontend actually downloads it) — it only resolves
# and authorizes the SAME quote_no the lookup tool already resolves, then
# returns the EXISTING, unchanged GET /api/quotation/download/{quote_no}
# endpoint's own URL for the frontend to fetch directly (with its own
# existing cookie-based auth) when the user actually clicks to open/
# download it. No second PDF generator, no new file storage.
def _tool_generate_quotation_pdf(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    reference = str(args.get("reference") or "").strip()
    if not reference:
        return {"status": "INVALID_REQUEST", "reason": "No quotation reference was provided."}

    from urllib.parse import quote as urlquote

    from routers.quotation import _load_log

    needle = reference.casefold()
    matches = [q for q in _load_log() if needle in str(q.get("quote_no", "")).casefold()]
    if not matches:
        return {"status": "NOT_AVAILABLE", "reason": f"No quotation matching {reference!r} was found — cannot generate a PDF for it."}
    if len(matches) > 1:
        return {"status": "AMBIGUOUS", "match_count": len(matches), "quotations": matches[:5], "reason": "More than one quotation matches — ask which one before generating a PDF."}

    quote_no = matches[0]["quote_no"]
    download_url = f"/api/quotation/download/{urlquote(quote_no, safe='')}"

    from agent_core.llm.actions import build_ui_action

    ui_action = build_ui_action("GENERATE_QUOTATION_PDF", {"quote_no": quote_no, "download_url": download_url})
    return {"status": "PDF_READY", "quote_no": quote_no, "client": matches[0].get("client"), "download_url": download_url, "ui_action": ui_action}


@router.post("")
@router.post("/")
def ai_chat(body: AiChatRequest) -> dict[str, Any]:
    from agent_core.llm.telemetry import get_ai_chat_telemetry

    telemetry = get_ai_chat_telemetry()
    channel = body.channel if body.channel == "voice" else "text"

    # Phase 46 Section 14 — the controlled-rollout allowlist. Checked
    # before rate limiting (a not-yet-rolled-out user shouldn't be able to
    # consume the shared rate-limit budget at all). Unset/empty
    # AI_CHAT_ROLLOUT_USERS (the default) means no restriction — identical
    # to every prior phase's behavior.
    from agent_core.llm.config import get_rollout_allowed_usernames

    allowed_usernames = get_rollout_allowed_usernames()
    if allowed_usernames is not None and body.username not in allowed_usernames:
        telemetry.record(status="rollout_restricted", duration_ms=None, channel=channel)
        raise HTTPException(status_code=403, detail="Ask Business AI is not yet enabled for this account.")

    # Phase 43 — rate limit checked BEFORE the broad try/except below, so a
    # real 429 is returned to the caller rather than being swallowed into a
    # 200 "unavailable" response (same visible-429 convention
    # action_center.py's execute() endpoint already uses). Phase 46 — this
    # rejection is now also recorded in telemetry (Section 8: "rate-limit
    # events" must be visible in operational monitoring), which Phase 44's
    # telemetry never captured since this path returns before
    # ask_business_question() (and its own telemetry.record() calls) is
    # ever reached.
    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    limit_check = get_rate_limiter_registry().check("ai_chat", body.username)
    if not limit_check.allowed:
        telemetry.record(status="rate_limited", duration_ms=None, channel=channel)
        raise HTTPException(status_code=429, detail={"error": "rate limit exceeded for ai_chat", **limit_check.to_dict()})

    try:
        from agent_core.llm.service import ask_business_question

        return ask_business_question(
            body.message,
            body.role,
            body.username,
            extra_tool_executors={
                "get_recommendations": _tool_get_recommendations,
                "get_business_intelligence": _tool_get_business_intelligence_cached,
                "get_sales_intelligence": _tool_get_sales_intelligence_cached,
                "get_collection_intelligence": _tool_get_collection_intelligence,
                "get_quotation_by_reference": _tool_get_quotation_by_reference,
                "get_invoice_by_reference": _tool_get_invoice_by_reference,
                "generate_quotation_pdf": _tool_generate_quotation_pdf,
            },
            channel=channel,
            history=[m.model_dump() for m in body.history],
            conversation_id=body.conversation_id,
        )
    except Exception:  # noqa: BLE001 — see module docstring
        return {
            "answer": "AI assistant is temporarily unavailable. Existing business intelligence remains available.",
            "status": "unavailable",
            "tool_calls": [],
            "model": None,
            "input_tokens": None,
            "output_tokens": None,
            "duration_ms": None,
            "request_id": None,
            "ui_actions": [],
        }


def _stream_events(body: "AiChatStreamRequest") -> Any:
    """Voice Phase 2 — the actual SSE byte generator. A thin wrapper
    around agent_core.llm.service.ask_business_question_stream(): one
    `data: <json>\\n\\n` frame per event it yields, the standard SSE
    framing every browser EventSource/fetch-stream reader expects.
    Deliberately NOT itself wrapped in a try/except — the generator it
    wraps already never raises (same guarantee ask_business_question()
    gives; see that module's docstring), so there is nothing here that
    legitimately needs catching, and catching broadly here would risk
    silently swallowing a real bug instead of surfacing it as a 500
    before any bytes are sent (FastAPI's own handling for an exception
    raised before the first yield)."""
    import json

    from agent_core.llm.service import ask_business_question_stream

    # Voice Phase 2 — deliberately the SAME extra_tool_executors set
    # ai_chat()'s own committed version already uses (not the larger set
    # the current, mostly-uncommitted working tree's ai_chat() actually
    # calls with) — see this commit's own message for why: several of
    # those extra tools (get_daily_briefing, get_latest_invoice_for_
    # customer, get_latest_quotation_for_customer, get_financial_summary,
    # and especially the write-capable record_payment_received) are not
    # yet part of any committed history here, and record_payment_received
    # specifically still routes through the older send_confirmation.py
    # mechanism the master task's standing rules say never to touch.
    # Voice stays read-only regardless (tools.py's tool_schemas_for_
    # channel() already excludes every write-capable tool from what
    # Claude is even offered on a voice turn), so this restriction only
    # narrows which READ tools a streamed voice answer can use — a real,
    # temporary capability gap versus the non-streaming endpoint, closed
    # the moment those other tools' own owning phases are committed.
    for event in ask_business_question_stream(
        body.message,
        body.role,
        body.username,
        extra_tool_executors={
            "get_recommendations": _tool_get_recommendations,
            "get_business_intelligence": _tool_get_business_intelligence_cached,
            "get_sales_intelligence": _tool_get_sales_intelligence_cached,
            "get_collection_intelligence": _tool_get_collection_intelligence,
            "get_quotation_by_reference": _tool_get_quotation_by_reference,
            "get_invoice_by_reference": _tool_get_invoice_by_reference,
            "generate_quotation_pdf": _tool_generate_quotation_pdf,
        },
        history=[m.model_dump() for m in body.history],
        conversation_id=body.conversation_id,
        current_screen=body.current_screen,
        voice_language=body.voice_language,
    ):
        yield f"data: {json.dumps(event, default=str)}\n\n"


class AiChatStreamRequest(AiChatRequest):
    """Voice Phase 2 — identical fields to AiChatRequest; `channel` is
    accepted but ignored (this endpoint is voice-only by construction,
    see ask_business_question_stream()'s own docstring) rather than
    rejected, so a caller that reuses the same request-building code as
    the non-streaming endpoint doesn't need a special case."""


@router.post("/stream")
def ai_chat_stream(body: AiChatStreamRequest):
    from fastapi.responses import StreamingResponse

    from agent_core.llm.telemetry import get_ai_chat_telemetry

    telemetry = get_ai_chat_telemetry()

    # Same two pre-flight gates ai_chat() applies, in the same order, for
    # the same reasons (see that function's own comments) — checked here,
    # BEFORE the StreamingResponse is constructed, so a rejected request
    # gets a real 403/429 status code rather than a 200 stream that then
    # immediately emits an error event.
    from agent_core.llm.config import get_rollout_allowed_usernames

    allowed_usernames = get_rollout_allowed_usernames()
    if allowed_usernames is not None and body.username not in allowed_usernames:
        telemetry.record(status="rollout_restricted", duration_ms=None, channel="voice")
        raise HTTPException(status_code=403, detail="Ask Business AI is not yet enabled for this account.")

    from agent_core.operations.rate_limiter import get_rate_limiter_registry

    limit_check = get_rate_limiter_registry().check("ai_chat", body.username)
    if not limit_check.allowed:
        telemetry.record(status="rate_limited", duration_ms=None, channel="voice")
        raise HTTPException(status_code=429, detail={"error": "rate limit exceeded for ai_chat", **limit_check.to_dict()})

    return StreamingResponse(_stream_events(body), media_type="text/event-stream")


@router.get("/telemetry")
def ai_chat_telemetry(role: str = "md") -> dict[str, Any]:
    """Phase 44 — lightweight aggregate operational telemetry (Requirement
    4/15). Counts/durations/statuses only — never a prompt, answer, or
    tool payload. md-only, matching every other intelligence-adjacent
    endpoint in this service."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI telemetry")
    from agent_core.llm.telemetry import get_ai_chat_telemetry

    return get_ai_chat_telemetry().snapshot()


class AiChatFeedbackRequest(BaseModel):
    username: str
    role: str
    question: str
    tools_used: list[str] = []
    grounded_answer_status: str
    accepted: bool
    issue_category: str | None = None
    explanation: str | None = None
    # Phase 48 Sections 2/19 — optional, carried through verbatim from the
    # caller's own AiChatResult; request_id makes feedback submission
    # idempotent (see agent_core/llm/feedback.py's record()).
    request_id: str | None = None
    latency_ms: float | None = None
    tool_call_count: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@router.post("/feedback")
def ai_chat_feedback(body: AiChatFeedbackRequest) -> dict[str, Any]:
    """Phase 46 Section 5, extended Phase 48 — lightweight operational
    user-acceptance feedback for a single AI chat interaction. Deliberately
    separate from agent_core.learning.* (never fed into ML training
    labels, never alters Learning system semantics — see
    agent_core/llm/feedback.py's module docstring). Idempotent when
    request_id is supplied: resubmitting for the same request_id/username
    updates the existing record rather than creating a duplicate."""
    from agent_core.llm.feedback import get_ai_feedback_store

    record = get_ai_feedback_store().record(
        username=body.username,
        role=body.role,
        question=body.question,
        tools_used=body.tools_used,
        grounded_answer_status=body.grounded_answer_status,
        accepted=body.accepted,
        issue_category=body.issue_category,
        explanation=body.explanation,
        request_id=body.request_id,
        latency_ms=body.latency_ms,
        tool_call_count=body.tool_call_count,
        input_tokens=body.input_tokens,
        output_tokens=body.output_tokens,
    )
    return {"status": "recorded", "feedback_id": record.feedback_id}


@router.get("/feedback/summary")
def ai_chat_feedback_summary(role: str = "md") -> dict[str, Any]:
    """md-only aggregate summary — never raw question/explanation text in
    bulk, matching the telemetry endpoint's own convention."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI feedback summary")
    from agent_core.llm.feedback import get_ai_feedback_store

    return get_ai_feedback_store().summary()


class InsufficientDataReviewRequest(BaseModel):
    username: str
    role: str
    verdict: str


@router.post("/feedback/{feedback_id}/insufficient-data-review")
def ai_chat_feedback_insufficient_data_review(feedback_id: str, body: InsufficientDataReviewRequest) -> dict[str, Any]:
    """Phase 48 Section 8 — an MD reviewer's judgment on one interaction's
    insufficient-data handling. Never auto-computed."""
    from agent_core.llm.feedback import get_ai_feedback_store

    try:
        record = get_ai_feedback_store().record_insufficient_data_review(
            feedback_id=feedback_id, verdict=body.verdict, reviewer_username=body.username, reviewer_role=body.role
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "recorded", "feedback_id": record.feedback_id, "insufficient_data_verdict": record.insufficient_data_verdict}


@router.get("/quality/summary")
def ai_chat_quality_summary(role: str = "md") -> dict[str, Any]:
    """Phase 48 Section 10 — the lightweight AI quality management summary.
    md-only, aggregate-only (see agent_core.llm.quality.summarize_quality's
    own docstring for exactly what is and is not included)."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI quality summary")
    from agent_core.llm.feedback import get_ai_feedback_store
    from agent_core.llm.quality import summarize_quality

    return summarize_quality(get_ai_feedback_store().list_all())


@router.get("/quality/candidates")
def ai_chat_quality_candidates(role: str = "md") -> dict[str, Any]:
    """Phase 48 Section 10/11 — the current improvement-candidate registry,
    md-only."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI improvement candidates")
    from agent_core.llm.improvement_candidates import get_improvement_candidate_store

    return {"candidates": [c.to_dict() for c in get_improvement_candidate_store().list_all()]}


class GenerateCandidatesRequest(BaseModel):
    role: str = "md"


@router.post("/quality/candidates/generate")
def ai_chat_quality_candidates_generate(body: GenerateCandidatesRequest) -> dict[str, Any]:
    """Phase 48 Section 11 — deterministically (re)generates improvement
    candidates from the CURRENT real feedback evidence and upserts them as
    IDENTIFIED (or refreshes an existing candidate's evidence_count without
    resetting its review progress). Never applies anything — see
    agent_core.llm.improvement_candidates' module docstring."""
    if body.role != "md":
        raise HTTPException(status_code=403, detail=f"role {body.role!r} is not authorized to generate AI improvement candidates")
    from agent_core.llm.feedback import get_ai_feedback_store
    from agent_core.llm.improvement_candidates import get_improvement_candidate_store
    from agent_core.llm.quality import generate_improvement_candidates

    candidate_dicts = generate_improvement_candidates(get_ai_feedback_store().list_all())
    store = get_improvement_candidate_store()
    saved = [store.upsert_identified(c) for c in candidate_dicts]
    return {"candidates": [c.to_dict() for c in saved]}


class TransitionCandidateRequest(BaseModel):
    username: str
    role: str
    new_status: str
    # Phase 51 Section 17 — required only when new_status == DEPLOYED (see
    # agent_core.llm.improvement_candidates.transition()'s own validation);
    # optional here so every earlier, non-DEPLOYED transition keeps working
    # unchanged.
    version_info: dict[str, Any] | None = None


@router.post("/quality/candidates/{candidate_id}/transition")
def ai_chat_quality_candidate_transition(candidate_id: str, body: TransitionCandidateRequest) -> dict[str, Any]:
    """Phase 48 Section 13 — the ONLY way a candidate's lifecycle status
    changes. MD-only (agent_core.approval.approval_rules.APPROVER_ROLES).
    Never triggers any actual prompt/tool/model change itself. Phase 51
    Section 17 — a transition to DEPLOYED requires version_info; the same
    endpoint also represents a rollback (a fresh DEPLOYED->DEPLOYED call
    with new version_info — see improvement_candidates.py's module
    docstring)."""
    from agent_core.llm.improvement_candidates import (
        InvalidCandidateTransitionError,
        InvalidVersionInfoError,
        UnauthorizedCandidateTransitionError,
        get_improvement_candidate_store,
    )

    try:
        candidate = get_improvement_candidate_store().transition(
            candidate_id=candidate_id,
            new_status=body.new_status,
            username=body.username,
            role=body.role,
            version_info=body.version_info,
        )
    except UnauthorizedCandidateTransitionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (InvalidCandidateTransitionError, InvalidVersionInfoError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return candidate.to_dict()


class AttachTestRequest(BaseModel):
    username: str
    role: str
    test_question: str
    before_behavior: str
    after_behavior: str
    verdict: str
    synthetic: bool = True


@router.post("/quality/candidates/{candidate_id}/test")
def ai_chat_quality_candidate_test(candidate_id: str, body: AttachTestRequest) -> dict[str, Any]:
    """Phase 48 Section 12 — attaches one BEFORE/AFTER test record to a
    candidate. Does not itself run anything against Claude."""
    from agent_core.llm.improvement_candidates import UnauthorizedCandidateTransitionError, get_improvement_candidate_store

    try:
        candidate = get_improvement_candidate_store().attach_before_after_test(
            candidate_id=candidate_id,
            test_question=body.test_question,
            before_behavior=body.before_behavior,
            after_behavior=body.after_behavior,
            evaluator_username=body.username,
            evaluator_role=body.role,
            verdict=body.verdict,
            synthetic=body.synthetic,
        )
    except UnauthorizedCandidateTransitionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return candidate.to_dict()


class RecordOutcomeRequest(BaseModel):
    username: str
    role: str
    outcome_status: str
    note: str


@router.post("/outcomes/{feedback_id}")
def ai_chat_record_outcome(feedback_id: str, body: RecordOutcomeRequest) -> dict[str, Any]:
    """Phase 51 Section 4/5 — the ONLY way a real human-recorded business
    outcome for an AI interaction is captured. MD-only
    (agent_core.approval.approval_rules.APPROVER_ROLES); a real explanation
    is required (agent_core.llm.outcomes.OutcomeStore.record_manual_outcome's
    own validation). Resubmitting for the same feedback_id with a
    different outcome_status is recorded as a correction, not silently
    overwritten (see outcomes.py's is_correction history field) — same
    idempotent-by-key pattern as POST /feedback."""
    from agent_core.llm.outcomes import get_outcome_store

    try:
        record = get_outcome_store().record_manual_outcome(
            feedback_id=feedback_id,
            outcome_status=body.outcome_status,
            note=body.note,
            username=body.username,
            role=body.role,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return record.to_dict()


@router.get("/outcomes/{feedback_id}")
def ai_chat_get_outcome(feedback_id: str, role: str = "md") -> dict[str, Any]:
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI interaction outcomes")
    from agent_core.llm.outcomes import get_outcome_store

    record = get_outcome_store().get(feedback_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"No outcome recorded for feedback_id {feedback_id!r}")
    return record.to_dict()


@router.get("/dataset/readiness")
def ai_chat_dataset_readiness(role: str = "md") -> dict[str, Any]:
    """Phase 51 Sections 8-10, 20 — the honest READY/NOT_READY assessment
    of the current AI-interaction learning dataset, itemized blockers
    only, never a threshold relaxed to force READY. md-only."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI dataset readiness")
    from agent_core.llm.dataset import build_learning_dataset
    from agent_core.llm.dataset_readiness import assess_dataset_readiness
    from agent_core.llm.feedback import get_ai_feedback_store
    from agent_core.llm.outcomes import get_outcome_store

    feedback_records = get_ai_feedback_store().list_all()
    outcomes_by_id = {o.feedback_id: o for o in get_outcome_store().list_all()}
    examples = build_learning_dataset(feedback_records, outcomes_by_id)
    return assess_dataset_readiness(examples)


@router.get("/dataset/export")
def ai_chat_dataset_export(role: str = "md") -> dict[str, Any]:
    """Phase 51 Section 7 — the minimum-metadata learning dataset view, no
    raw question text or business record copies (see
    agent_core.llm.dataset's own module docstring). md-only."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to export the AI learning dataset")
    from agent_core.llm.dataset import build_learning_dataset, real_examples, synthetic_examples
    from agent_core.llm.feedback import get_ai_feedback_store
    from agent_core.llm.outcomes import get_outcome_store

    feedback_records = get_ai_feedback_store().list_all()
    outcomes_by_id = {o.feedback_id: o for o in get_outcome_store().list_all()}
    examples = build_learning_dataset(feedback_records, outcomes_by_id)
    return {
        "real_count": len(real_examples(examples)),
        "synthetic_count": len(synthetic_examples(examples)),
        "examples": [e.to_dict() for e in examples],
    }


@router.get("/quality/trend")
def ai_chat_quality_trend(role: str = "md", period_days: int = 7) -> dict[str, Any]:
    """Phase 51 Section 19 — current-vs-previous period evaluation trend.
    Reports INSUFFICIENT_DATA rather than a fabricated direction when
    either period's real sample is too small. md-only."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view the AI quality trend")
    from agent_core.llm.dataset import build_learning_dataset
    from agent_core.llm.feedback import get_ai_feedback_store
    from agent_core.llm.outcomes import get_outcome_store
    from agent_core.llm.quality import quality_trend

    feedback_records = get_ai_feedback_store().list_all()
    outcomes_by_id = {o.feedback_id: o for o in get_outcome_store().list_all()}
    examples = build_learning_dataset(feedback_records, outcomes_by_id)
    return quality_trend(examples, period_days=period_days)
