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

    from agent_core.llm.actions import build_ui_action

    # Phase 83A — backfill: /recommendations's own RecommendationsContent
    # renders this exact build_recommendation_feed() response via
    # useDailySummary (same query key/cache), confirmed by reading that
    # page before adding this.
    return {"status": "OBSERVED" if feed else "NOT_AVAILABLE", "recommendations": feed[:10], "ui_action": build_ui_action("OPEN_RECOMMENDATIONS", {})}


# ---------------------------------------------------------------------------
# Phase 94 — JARVIS Daily Business Briefing. Reuses the EXACT SAME
# deterministic composition the existing /daily-summary endpoint
# (routers/agent_core_test.py::daily_summary(), behind Command Center's
# and /recommendations's own useDailySummary hook/query-key) already
# computes — the identical 4-agent dispatch _tool_get_recommendations
# above already uses, plus services.daily_summary.build_daily_briefing()
# (sales/outstanding/stock/risks/actions sections, every line already
# traceable to one dispatched agent's own field, never re-derived or
# invented here) and compute_most_recent_sales_day(). No second daily-
# briefing engine: if that endpoint's own composition ever changes, this
# tool's output changes with it automatically, since both call the exact
# same underlying functions. Lives here, not agent_core/llm/tools.py, for
# the same layering reason _tool_get_recommendations above does
# (services.daily_summary is a fastapi_service-layer-only dependency).
#
# md-only, matching /daily-summary's own existing role gate and
# get_recommendations' own md-only restriction above — not a new
# permission policy.
# ---------------------------------------------------------------------------
def _tool_get_daily_briefing(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    if role != "md":
        return {"status": "UNAUTHORIZED", "reason": f"role {role!r} is not authorized to view the daily business briefing"}
    try:
        from routers.agent_core_test import _dispatch
        from services.daily_summary import build_daily_briefing, build_recommendation_feed, compute_most_recent_sales_day

        sales = _dispatch("sales_intelligence_agent", role, {"capabilities": ["SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES", "SALES_RISK"]})
        sales["most_recent_day"] = compute_most_recent_sales_day()
        outstanding = _dispatch("outstanding_agent", role, {"capabilities": ["TOTAL_OUTSTANDING", "AGING_ANALYSIS", "OVERDUE_ANALYSIS", "RISK_ANALYSIS", "COLLECTION_PRIORITY", "TREND_ANALYSIS"]})
        stock = _dispatch("inventory_agent", role, {"modes": ["SUMMARY", "LOW_STOCK"]})
        risks = _dispatch("business_monitoring_agent", role, {"signals": ["revenue", "inventory_risk", "outstanding_risk", "sales_risk", "forecast_risk"]})

        # The SAME stale-SQLite-stock-value freshness check /daily-summary's
        # own endpoint already attaches (never the live Excel current_stock
        # source, which has no freshness check anywhere in this codebase —
        # see that endpoint's own comment/SMART_STOCK_DATA_AUDIT.md §8).
        from agent_core.agents._shared_inventory_data import stock_sqlite_freshness_warning

        try:
            stock["stock_value_sqlite_freshness_warning"] = stock_sqlite_freshness_warning()
        except Exception:  # noqa: BLE001
            stock["stock_value_sqlite_freshness_warning"] = None

        briefing = build_daily_briefing(sales, outstanding, stock, risks)
        recommendation_feed = build_recommendation_feed(sales, outstanding, stock, risks)
    except Exception:  # noqa: BLE001 — a tool bug must never crash the conversation
        return {"status": "NOT_AVAILABLE", "reason": "The daily business briefing could not be computed right now."}

    from agent_core.operations.automation_status import get_automation_status

    try:
        automation_status = get_automation_status()
        # Data minimization (Requirement 11) — only the two fields
        # tool_get_automation_status (agent_core/llm/tools.py) already
        # treats as business-relevant here (overall status and Kill
        # Switch state), never the full circuit-breaker/component_health
        # internals that tool's own fuller response carries.
        automation_summary = {"system_status": automation_status.get("system_status"), "kill_switch": automation_status.get("kill_switch")}
    except Exception:  # noqa: BLE001
        automation_summary = {"system_status": "DATA_NOT_AVAILABLE"}

    from datetime import datetime, timezone

    from agent_core.llm.actions import build_ui_action

    # Phase 83A-style backfill: /command-center's own Daily Business
    # Intelligence panel and /recommendations both already render this
    # exact useDailySummary() response — confirmed by reading
    # routers/agent_core_test.py::daily_summary() (the same endpoint)
    # before adding this tool.
    return {
        "status": "OBSERVED",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "briefing": briefing,
        "recommendation_feed": recommendation_feed[:10],
        "most_recent_sales_day": sales.get("most_recent_day"),
        "stock_value_sqlite_freshness_warning": stock.get("stock_value_sqlite_freshness_warning"),
        "automation_status": automation_summary,
        "ui_action": build_ui_action("OPEN_COMMAND_CENTER", {}),
    }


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
    from agent_core.llm.tools import _outstanding_freshness, _resolve_customer_identity
    from agent_core.llm.actions import build_ui_action

    try:
        dashboard, _ = get_or_set(f"ai-tool:collection-intelligence:{role}", 300, lambda: get_dashboard(role))
    except PermissionError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}

    # Outstanding freshness is the TALLY BILL SYNC's own timestamp, not a
    # file's mtime — changed 2026-12-06 with the rest of the "outstanding
    # comes only from Tally" work. This previously read the ingestion
    # record for outstanding_data.xlsx, a file archived on 2026-11-05, so
    # every outstanding answer carried a "source file not found, last
    # refreshed 29 September 2026" warning about a file it had not read.
    # _outstanding_freshness() now reports when the bills actually synced,
    # or NOT_AVAILABLE with the real reason.
    outstanding_freshness = _outstanding_freshness()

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
            # Phase 83A — backfill: /outstanding's own useCollectionDashboard
            # hook renders this exact get_dashboard() response (confirmed by
            # reading that page before adding this). Reuses the EXISTING
            # OPEN_OUTSTANDING action type already used by
            # get_outstanding_intelligence — same destination page.
            "ui_action": build_ui_action("OPEN_OUTSTANDING", {}),
            # Phase 83B — identity["resolved"] already guaranteed a real
            # VERIFIED customer above.
            "_context_update": {
                "active_customer": {
                    "customer_name": identity["display_name"],
                    "canonical_customer_id": identity["canonical_customer_id"],
                    "confidence": "VERIFIED",
                    "source": "get_collection_intelligence",
                }
            },
        }

    top_priorities = sorted(dashboard.get("collection_priorities") or [], key=lambda c: c.get("total_outstanding") or 0, reverse=True)[:10]
    return {
        "generated_for_date": dashboard.get("generated_for_date"),
        "number_of_customers_with_outstanding": dashboard.get("number_of_customers_with_outstanding"),
        "top_collection_priorities": top_priorities,
        "cash_visibility": dashboard.get("cash_visibility"),
        "outstanding_freshness": outstanding_freshness,
        "data_authority_note": dashboard.get("data_authority_note"),
        "ui_action": build_ui_action("OPEN_OUTSTANDING", {}),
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
    context_update = None
    if len(matches) == 1:
        from agent_core.llm.actions import build_ui_action

        quote = matches[0]
        ui_action = build_ui_action("OPEN_QUOTATION", {"quote_no": quote["quote_no"]})
        # Phase 83B — an unambiguous (exactly one match) resolution
        # becomes this conversation's active_document, and — when the
        # quote record itself names a client — ALSO its active_customer,
        # satisfying the "document → customer" relationship (Section 9):
        # a later "show its outstanding" should resolve back to this same
        # customer. client_name/client fallback mirrors
        # routers.quotation.intelligence_summary()'s own identical
        # fallback for the same two possible field names.
        client_name = quote.get("client_name") or quote.get("client") or None
        context_update = {
            "active_document": {
                "document_type": "quotation",
                "document_reference": quote["quote_no"],
                "customer_name": client_name,
                "canonical_customer_id": None,
                "confidence": "VERIFIED",
                "source": "get_quotation_by_reference",
            }
        }
    result = {"status": "OBSERVED", "match_count": len(matches), "quotations": matches[:5], "ui_action": ui_action}
    if context_update:
        result["_context_update"] = context_update
    return result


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
    context_update = None
    if len(matches) == 1:
        from agent_core.llm.actions import build_ui_action

        invoice = matches[0]
        ui_action = build_ui_action("OPEN_INVOICE", {"invoice_no": invoice["invoice_no"]})
        # Phase 83B — same document→customer linkage as the quotation
        # tool above (see its own comment for the full reasoning).
        context_update = {
            "active_document": {
                "document_type": "invoice",
                "document_reference": invoice["invoice_no"],
                "customer_name": invoice.get("client_name"),
                "canonical_customer_id": None,
                "confidence": "VERIFIED",
                "source": "get_invoice_by_reference",
            }
        }
    result = {"status": "OBSERVED", "match_count": len(matches), "invoices": matches[:5], "ui_action": ui_action}
    if context_update:
        result["_context_update"] = context_update
    return result


# Phase 83B Part 7 — closes the Phase 83 audit's "no tool resolves 'the
# most recent X for customer Y'" gap. Reuses the EXACT SAME data access
# the by-reference tools above already use (modules_data.load_sales_invoices
# / routers.quotation._load_log) — no second invoice/quotation store.
# Ordering reuses the EXISTING, already-established deterministic rule
# routers/quotation.py::intelligence_summary() uses for its own "recent
# quotations" list (sorted by created_at, a "YYYY-MM-DD HH:MM" string that
# sorts correctly lexicographically) — never a new date-parsing scheme.
# Falls back to the user-entered date field, then to the reference string
# itself, so a tie or a missing created_at can never be resolved by
# chance (Section 7: "never randomly choose").
def _latest_matching_record(
    records: list[dict[str, Any]],
    match_names: set[str],
    client_fields: tuple[str, ...],
    date_fields: tuple[str, ...],
    reference_field: str,
) -> dict[str, Any] | None:
    from agent_core.customer_history.keys import normalize_customer_name

    def client_of(record: dict[str, Any]) -> str:
        for field_name in client_fields:
            value = record.get(field_name)
            if value:
                return str(value)
        return ""

    matches = [r for r in records if normalize_customer_name(client_of(r)) in match_names]
    if not matches:
        return None

    def sort_key(record: dict[str, Any]) -> tuple[str, str]:
        date_value = ""
        for field_name in date_fields:
            value = record.get(field_name)
            if value:
                date_value = str(value)
                break
        return (date_value, str(record.get(reference_field, "")))

    matches.sort(key=sort_key, reverse=True)
    return matches[0]


def _tool_get_latest_invoice_for_customer(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from agent_core.llm.tools import _resolve_customer_identity

    identity = _resolve_customer_identity(args.get("customer_name"), args.get("canonical_customer_id"))
    if not identity["resolved"]:
        return {"status": identity["status"], "reason": identity["reason"]}

    from modules_data import load_sales_invoices

    latest = _latest_matching_record(load_sales_invoices(), identity["match_names"], ("client_name",), ("created_at", "invoice_date"), "invoice_no")
    if latest is None:
        return {
            "status": "NOT_AVAILABLE",
            "canonical_customer_id": identity["canonical_customer_id"],
            "display_name": identity["display_name"],
            "reason": f"No invoice was found for {identity['display_name']}.",
        }

    from agent_core.llm.actions import build_ui_action

    invoice_no = latest.get("invoice_no")
    return {
        "status": "OBSERVED",
        "canonical_customer_id": identity["canonical_customer_id"],
        "display_name": identity["display_name"],
        "invoice_no": invoice_no,
        "invoice_date": latest.get("invoice_date"),
        "grand_total": latest.get("grand_total"),
        "ui_action": build_ui_action("OPEN_INVOICE", {"invoice_no": invoice_no}),
        # Phase 83B — a single, unambiguous resolution: sets BOTH
        # active_customer (a real VERIFIED identity) and active_document
        # in one update, satisfying the "customer → document" relationship
        # (Section 8) in a single tool call.
        "_context_update": {
            "active_customer": {"customer_name": identity["display_name"], "canonical_customer_id": identity["canonical_customer_id"], "confidence": "VERIFIED", "source": "get_latest_invoice_for_customer"},
            "active_document": {
                "document_type": "invoice",
                "document_reference": invoice_no,
                "customer_name": identity["display_name"],
                "canonical_customer_id": identity["canonical_customer_id"],
                "confidence": "VERIFIED",
                "source": "get_latest_invoice_for_customer",
            },
        },
    }


def _tool_get_latest_quotation_for_customer(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from agent_core.llm.tools import _resolve_customer_identity

    identity = _resolve_customer_identity(args.get("customer_name"), args.get("canonical_customer_id"))
    if not identity["resolved"]:
        return {"status": identity["status"], "reason": identity["reason"]}

    from routers.quotation import _load_log

    latest = _latest_matching_record(_load_log(), identity["match_names"], ("client_name", "client"), ("created_at", "date"), "quote_no")
    if latest is None:
        return {
            "status": "NOT_AVAILABLE",
            "canonical_customer_id": identity["canonical_customer_id"],
            "display_name": identity["display_name"],
            "reason": f"No quotation was found for {identity['display_name']}.",
        }

    from agent_core.llm.actions import build_ui_action

    quote_no = latest.get("quote_no")
    return {
        "status": "OBSERVED",
        "canonical_customer_id": identity["canonical_customer_id"],
        "display_name": identity["display_name"],
        "quote_no": quote_no,
        "date": latest.get("date"),
        "grand_total": latest.get("grand_total"),
        "ui_action": build_ui_action("OPEN_QUOTATION", {"quote_no": quote_no}),
        "_context_update": {
            "active_customer": {"customer_name": identity["display_name"], "canonical_customer_id": identity["canonical_customer_id"], "confidence": "VERIFIED", "source": "get_latest_quotation_for_customer"},
            "active_document": {
                "document_type": "quotation",
                "document_reference": quote_no,
                "customer_name": identity["display_name"],
                "canonical_customer_id": identity["canonical_customer_id"],
                "confidence": "VERIFIED",
                "source": "get_latest_quotation_for_customer",
            },
        },
    }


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


# Phase 73B — the first genuinely WRITE-capable business tool outside
# control_automation (agent_core/llm/tools.py). Lives here, not
# agent_core/llm/tools.py, for the same layering reason
# _tool_get_quotation_by_reference above does: routers.data_entry is a
# fastapi_service-layer-only dependency (agent_core never imports
# fastapi_service).
#
# Reuses control_automation's exact propose/confirm shape (same module,
# agent_core.communication.send_confirmation, built for the Email
# Copilot's confirm-before-send gate): the first call (no
# confirmation_token) NEVER writes anything — it only resolves the
# customer via the SAME _resolve_customer_identity() every other tool
# uses (VERIFIED only; never fuzzy-merges, never creates), validates the
# amount, runs the existing-pattern advisory duplicate check (mirrors
# check_duplicate_quotation's same-day/same-amount shape, never blocks),
# and issues a confirmation_token. Only a second call presenting that
# exact token executes the real write, via the EXACT SAME
# _write_outstanding_entry() the manual Data Entry form's
# outstanding_update() route also calls — one implementation, two
# callers, never two.
#
# User-binding (Phase 73B's one extension to send_confirmation.py's
# existing design, made WITHOUT touching that module): the store's
# `role` argument is a plain opaque string it only ever hashes — passing
# the composite f"{role}|{username}" makes issue()/consume() enforce
# both role AND individual-user binding for free, so a token issued for
# one user can never be consumed by another, even one with the same
# role.
#
# Defense in depth: role is re-checked here even though
# TOOL_ROLE_REQUIREMENTS["record_payment_received"] (agent_core/llm/
# tools.py) already gates this tool centrally before any executor runs
# — this tool is reachable only in-process (never through Express's
# requireRole("md","desk3") on /outstanding-update), so it must not rely
# solely on that earlier check holding.
#
# "reference" (returned on DONE) is generated HERE, by this tool, purely
# for the AI's reply and the audit trail — outstanding_entries.xlsx
# itself has no record-id column and nothing before Phase 73B ever
# generated one. This is a new, phase-introduced convention, not a
# pre-existing one.
def _tool_record_payment_received(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    import uuid

    from agent_core.communication.send_confirmation import get_send_confirmation_store
    from agent_core.integrations.activity_logging import persist_activity_log
    from agent_core.llm.tools import _resolve_customer_identity
    from agent_core.logging.agent_activity_models import AgentActivityLog
    from routers.data_entry import (
        OutstandingEntryValidationError,
        _check_duplicate_outstanding,
        _write_outstanding_entry,
    )

    if role not in ("md", "desk3"):
        return {"status": "UNAUTHORIZED", "reason": f"role {role!r} may not record a received payment."}

    def _audit(trigger: str, status: str, decision_summary: str, error: str | None = None) -> None:
        try:
            persist_activity_log(AgentActivityLog(
                agent_name="record_payment_received",
                trigger=trigger,
                action=f"record_payment_received.{trigger}()",
                result=status,
                status="success" if status in ("CONFIRMATION_REQUIRED", "DONE") else "failed",
                input_summary=f"role={role} username={username}",
                tools_used=[],
                decision_summary=decision_summary,
                risk_level="medium",
                error=error,
            ))
        except OSError:
            pass  # logging must never break the actual response — same rule every other _log() helper follows

    customer_name = args.get("customer_name")
    canonical_customer_id = args.get("canonical_customer_id")
    confirmation_token = args.get("confirmation_token")

    identity = _resolve_customer_identity(customer_name, canonical_customer_id)
    if not identity["resolved"]:
        return {"status": identity["status"], "reason": identity["reason"]}
    display_name = identity["display_name"]

    amount_received = args.get("amount_received")
    try:
        amount_received = float(amount_received)
    except (TypeError, ValueError):
        return {"status": "INVALID_AMOUNT", "reason": "amount_received must be a positive number."}
    if amount_received <= 0:
        return {"status": "INVALID_AMOUNT", "reason": "amount_received must be greater than zero."}

    payment_date = args.get("payment_date")
    if not payment_date:
        return {"status": "MISSING_INPUT", "reason": "payment_date is required (YYYY-MM-DD)."}

    invoice_no = args.get("invoice_no") or ""
    payment_mode = args.get("payment_mode") or ""
    transaction_no = args.get("transaction_no") or ""
    remarks = args.get("remarks") or ""

    # The exact payload that is hashed into the confirmation token — any
    # field changing between propose and confirm invalidates the token.
    payload = {
        "client_name": display_name,
        "amount_received": amount_received,
        "payment_date": str(payment_date),
        "invoice_no": invoice_no,
        "payment_mode": payment_mode,
        "transaction_no": transaction_no,
        "remarks": remarks,
    }
    confirmation_key = f"{role}|{username}"
    store = get_send_confirmation_store()

    if not confirmation_token:
        dup = _check_duplicate_outstanding(display_name, payload["payment_date"], amount_received)
        token = store.issue(confirmation_key, payload)
        _audit("propose", "CONFIRMATION_REQUIRED", f"client={display_name} amount={amount_received} date={payload['payment_date']}")
        return {
            "status": "CONFIRMATION_REQUIRED",
            **payload,
            "possible_duplicate": dup["found"],
            "duplicate_warnings": dup["messages"],
            "confirmation_token": token,
            "message": (
                f"State this intended action to the user in plain words and wait for their explicit, unambiguous "
                f"confirmation before proceeding: record a payment of {amount_received} received from "
                f"{display_name} on {payload['payment_date']}. This will modify real business data "
                f"(outstanding_entries.xlsx)."
                + (" " + " ".join(dup["messages"]) if dup["found"] else "")
                + " Only call record_payment_received again with this exact confirmation_token after that explicit "
                "confirmation — never infer confirmation from ordinary conversation."
            ),
        }

    if not store.consume(confirmation_token, confirmation_key, payload):
        _audit("execute", "CONFIRMATION_EXPIRED_OR_INVALID", f"client={display_name} amount={amount_received}", error="CONFIRMATION_EXPIRED_OR_INVALID")
        return {"status": "CONFIRMATION_EXPIRED_OR_INVALID", "reason": "Please state the payment again so a fresh confirmation can be requested."}

    try:
        _write_outstanding_entry(
            payload["payment_date"], display_name, invoice_no, amount_received,
            payment_mode, transaction_no, remarks,
        )
    except OutstandingEntryValidationError as exc:
        _audit("execute", "ERROR", f"client={display_name} amount={amount_received}", error=str(exc))
        return {"status": "ERROR", "reason": str(exc)}

    reference = f"PAY-{uuid.uuid4().hex[:12].upper()}"
    _audit("execute", "DONE", f"client={display_name} amount={amount_received} date={payload['payment_date']} reference={reference}")
    return {
        "status": "DONE",
        "reference": reference,
        **payload,
        "note": "reference is generated by this tool for tracking purposes (Phase 73B) — outstanding_entries.xlsx itself has no record-id column.",
    }


# Phase 79 — migrates /ca-chat's one unique capability (P&L/GST/Salary/
# Working-Capital/OD Q&A, per the Phase 78 read-only audit) into the main
# tool-calling path. Lives here, not agent_core/llm/tools.py, for the same
# layering reason _tool_get_quotation_by_reference above does:
# smart_accounts.py is a repo-root module outside agent_core (agent_core
# never imports it directly — confirmed by tools.py's own
# test_tools_module_never_imports_raw_data_access_libraries guard, which
# treats a direct "smart_accounts" import the same as raw sqlite3/pandas/
# openpyxl access).
#
# Reuses smart_accounts.py::get_complete_dashboard() directly — the EXACT
# SAME function ask_ca_agent() (the /ca-chat implementation being
# retired) and the dedicated /pl, /gst, /salary, /working-capital REST
# endpoints (fastapi_service/routers/accounts.py) already call. No
# calculation is duplicated or re-derived here — every figure below is
# read straight from that one function's own return value.
def _tool_get_financial_summary(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from smart_accounts import get_complete_dashboard

    try:
        dashboard = get_complete_dashboard()
    except Exception as exc:  # noqa: BLE001 — a tool bug must never crash the conversation
        return {"status": "NOT_AVAILABLE", "reason": f"Could not compute the financial summary: {type(exc).__name__}"}

    if not isinstance(dashboard, dict):
        return {"status": "NOT_AVAILABLE", "reason": "Financial summary data is not currently available."}

    # Phase 83A Part D — deliberately answer-only, no ui_action. This
    # single response spans 5 different pages' worth of data (P&L, GST,
    # Salary, Working Capital, Outstanding — each already its own real
    # page), and no ONE of them honestly represents "the financial
    # summary" as a whole; picking one arbitrarily (e.g. always /pnl)
    # would misrepresent what the user actually asked for across the
    # other 4 domains. Per the Phase 83A brief: "Do NOT force a UI action
    # merely to increase the count." If a future phase wants this
    # navigable, the right fix is a dedicated summary page, not a
    # misleading redirect to one of its five components.
    return {
        "status": "OBSERVED",
        "generated_at": dashboard.get("generated_at"),
        "health_score": dashboard.get("health_score"),
        "health_status": dashboard.get("health_status"),
        "pl": dashboard.get("pl"),
        "working_capital": dashboard.get("wc"),
        "gst": dashboard.get("gst"),
        "salary": dashboard.get("salary"),
        "outstanding": dashboard.get("outstanding"),
        "od_settings": dashboard.get("od_settings"),
    }


# Unify-the-assistant, Step 2 — lives here, not agent_core/llm/tools.py,
# for the same layering reason _tool_get_recommendations above does:
# services.unified_approvals_service is a fastapi_service-layer module.
# Read-only — list_unified_pending() itself never approves/rejects
# anything; that stays Approval-Center-only, by design (never done via
# chat). _require_md inside list_unified_pending() is defense-in-depth
# behind TOOL_ROLE_REQUIREMENTS["get_pending_approvals"] (agent_core/llm/
# tools.py), same pattern as _tool_get_collection_intelligence's own
# PermissionError handling above.
def _tool_get_pending_approvals(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from services.unified_approvals_service import list_unified_pending

    try:
        result = list_unified_pending(role)
    except PermissionError as exc:
        return {"status": "UNAUTHORIZED", "reason": str(exc)}
    return {"status": "OBSERVED", **result}


# Unify-the-assistant, Step 2 — lives here for the same layering reason:
# routers.alerts (_compute_alerts) and agent_core.alerts.legacy_alert_access
# are the real data source server/src/routes/alerts.routes.ts's own
# GET /alerts already uses. Reused verbatim — never a second alerts
# computation — including the per-role group filtering, so a desk role
# gets exactly the same groups via chat it would see on the Alert Center
# page, never more.
def _tool_get_alerts(args: dict[str, Any], role: str, username: str = "") -> dict[str, Any]:
    from services.cache import get_or_set
    from routers.alerts import _compute_alerts
    from agent_core.alerts.legacy_alert_access import filter_legacy_alerts_for_role

    data, _ = get_or_set("alerts:all", 120, _compute_alerts)
    filtered = filter_legacy_alerts_for_role(data, role)
    return {"status": "OBSERVED", **filtered}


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
                "get_daily_briefing": _tool_get_daily_briefing,
                "get_business_intelligence": _tool_get_business_intelligence_cached,
                "get_sales_intelligence": _tool_get_sales_intelligence_cached,
                "get_collection_intelligence": _tool_get_collection_intelligence,
                "get_quotation_by_reference": _tool_get_quotation_by_reference,
                "get_invoice_by_reference": _tool_get_invoice_by_reference,
                "get_latest_invoice_for_customer": _tool_get_latest_invoice_for_customer,
                "get_latest_quotation_for_customer": _tool_get_latest_quotation_for_customer,
                "generate_quotation_pdf": _tool_generate_quotation_pdf,
                "record_payment_received": _tool_record_payment_received,
                "get_financial_summary": _tool_get_financial_summary,
                "get_pending_approvals": _tool_get_pending_approvals,
                "get_alerts": _tool_get_alerts,
            },
            channel=channel,
            history=[m.model_dump() for m in body.history],
            conversation_id=body.conversation_id,
            current_screen=body.current_screen,
            voice_language=body.voice_language,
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
            # PermaBot analyst mode, 2026-12-13 — same "present on every
            # response shape" convention as ui_actions above. A turn that
            # failed before reaching the model drew no chart.
            "charts": [],
            "speech_text": None,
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

    # Voice Phase 2 / Fix 6 (2026-11-05) — this previously excluded
    # get_daily_briefing, get_latest_invoice_for_customer, get_latest_
    # quotation_for_customer, and get_financial_summary because those
    # executors were not yet part of any committed history (see git
    # history on this file for the prior version of this comment). They
    # are committed now, and are added below. record_payment_received
    # stays excluded here, and always will be: it is write-capable, and
    # tools.py's tool_schemas_for_channel() already excludes every write-
    # capable tool from what Claude is even offered on a voice turn — so
    # voice remains strictly read-only regardless of this dict's contents.
    for event in ask_business_question_stream(
        body.message,
        body.role,
        body.username,
        extra_tool_executors={
            "get_recommendations": _tool_get_recommendations,
            "get_daily_briefing": _tool_get_daily_briefing,
            "get_business_intelligence": _tool_get_business_intelligence_cached,
            "get_sales_intelligence": _tool_get_sales_intelligence_cached,
            "get_collection_intelligence": _tool_get_collection_intelligence,
            "get_quotation_by_reference": _tool_get_quotation_by_reference,
            "get_invoice_by_reference": _tool_get_invoice_by_reference,
            "get_latest_invoice_for_customer": _tool_get_latest_invoice_for_customer,
            "get_latest_quotation_for_customer": _tool_get_latest_quotation_for_customer,
            "generate_quotation_pdf": _tool_generate_quotation_pdf,
            "get_financial_summary": _tool_get_financial_summary,
            "get_pending_approvals": _tool_get_pending_approvals,
            "get_alerts": _tool_get_alerts,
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


@router.get("/debug-log")
def ai_chat_debug_log(role: str = "md") -> dict[str, Any]:
    """Owner request, 2026-11-25 — the PII-masking admin debug view: the
    last 20 requests' ACTUAL outgoing payload (system prompt + messages),
    exactly as masked before being sent to Claude — never the raw
    originals (agent_core/llm/masking.py's MaskedPayloadDebugLog only
    ever receives the already-masked text). In-memory only, never
    written to disk. md-only, same role-gate convention as /telemetry
    above (real enforcement is the Express layer's requireRole("md") —
    see server/src/routes/aiChat.routes.ts)."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view the AI chat debug log")
    from agent_core.llm.masking import get_masked_payload_debug_log

    return {"entries": get_masked_payload_debug_log().list_recent()}


class AiChatFeedbackRequest(BaseModel):
    username: str
    role: str
    # Multi-person accounts — the real person who submitted this (a
    # shared login like "md" can be several people); optional so an
    # older caller still validates.
    person_name: str | None = None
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
    # MASTER TASK v3, Item 9 (2026-11-10) — the 👍/👎 widget's own fields;
    # answer is the real AiChatResult.answer text, carried through
    # verbatim (never re-generated). data_as_of stays None/omitted
    # whenever the chat UI has no single unambiguous as-of date for this
    # turn — never guessed.
    answer: str = ""
    data_as_of: str | None = None
    # PermaBot upgrade Phase 1, 2026-12-14 — which language this turn was
    # asked in, so a thumbs-down becomes an eval candidate tagged for the
    # right language (the golden eval is en/hi/hinglish). Carried through
    # from the chat request the browser already sent; defaults to "en"
    # rather than being inferred from the question text.
    voice_language: str | None = None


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
        person_name=body.person_name,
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
        answer=body.answer,
        data_as_of=body.data_as_of,
    )

    # PermaBot upgrade Phase 1, 2026-12-14 — owner requirement: "wrong
    # answers become eval candidates for my review". A 👎 about the
    # ANSWER becomes a reviewable candidate; a 👍, a SYSTEM_ERROR and a
    # NEEDS_CLARIFICATION do not (see should_become_candidate). Nothing
    # is written to the eval suite itself — a candidate is a review item
    # the owner accepts or dismisses, and only a human writes its
    # sql/check. See agent_core/llm/eval_candidates.py.
    #
    # Registration failure must never fail the feedback submission: the
    # user's rating is already safely recorded above, and losing the
    # derived candidate is strictly less bad than telling them their
    # feedback did not save.
    eval_candidate_id: str | None = None
    try:
        from agent_core.llm.eval_candidates import get_eval_candidate_store, should_become_candidate

        if should_become_candidate(body.accepted, body.issue_category):
            candidate = get_eval_candidate_store().register_from_feedback(
                question=body.question,
                answer=body.answer,
                issue_category=body.issue_category,
                explanation=body.explanation,
                tools_used=body.tools_used,
                reported_by=body.username,
                reported_by_role=body.role,
                language=body.voice_language or "en",
                data_as_of=body.data_as_of,
                request_id=body.request_id,
                person_name=body.person_name,
            )
            if candidate is not None:
                eval_candidate_id = candidate.candidate_id
    except Exception:  # noqa: BLE001 — see comment above
        eval_candidate_id = None

    return {"status": "recorded", "feedback_id": record.feedback_id, "eval_candidate_id": eval_candidate_id}


@router.get("/feedback/summary")
def ai_chat_feedback_summary(role: str = "md") -> dict[str, Any]:
    """md-only aggregate summary — never raw question/explanation text in
    bulk, matching the telemetry endpoint's own convention."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI feedback summary")
    from agent_core.llm.feedback import get_ai_feedback_store

    return get_ai_feedback_store().summary()


@router.get("/feedback/list")
def ai_chat_feedback_list(role: str = "md", limit: int = 50) -> dict[str, Any]:
    """MASTER TASK v3, Item 9 (2026-11-10) — md-only review list: the real
    individual records (question/answer/comment included), newest first.
    Deliberately a new, separate capability from /feedback/summary above
    (which never returns bulk raw text by design) — explicitly asked for
    this pass so a human reviewer can actually read what was rated."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view AI feedback")
    from agent_core.llm.feedback import get_ai_feedback_store

    limit = max(1, min(limit, 200))
    return {"feedback": [r.to_dict() for r in get_ai_feedback_store().list_recent(limit=limit)]}


# ---------------------------------------------------------------------------
# Eval candidates — PermaBot upgrade Phase 1, 2026-12-14.
#
# "Wrong answers become eval candidates for my review." These three
# endpoints are that review surface. All md-only, matching
# /feedback/list's own gate above (the same raw question/answer text is
# returned) — and the store itself re-checks the role on resolve(), so
# there is no unguarded path to a decision even if a future caller
# bypasses this router.
# ---------------------------------------------------------------------------
@router.get("/eval-candidates")
def ai_eval_candidates_list(role: str = "md", status: str | None = None, limit: int = 50) -> dict[str, Any]:
    """The candidate questions derived from real thumbs-down feedback,
    newest first. Returns the verbatim question and the answer that was
    rated wrong, so the owner reviews what was actually said."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view eval candidates")
    from agent_core.llm.eval_candidates import get_eval_candidate_store

    store = get_eval_candidate_store()
    try:
        candidates = store.list_candidates(status=status, limit=max(1, min(limit, 200)))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "candidates": [c.to_dict() for c in candidates],
        "pending_count": store.pending_count(),
    }


@router.get("/eval-candidates/{candidate_id}/yaml-stub")
def ai_eval_candidate_yaml_stub(candidate_id: str, role: str = "md") -> dict[str, Any]:
    """The skeleton of a golden-eval case for one candidate, with `sql`
    and `check` left as explicit TODOs for a human to write.

    Deliberately NOT a runnable case — a generated sql/check pair would
    agree with itself by construction and pin nothing. See
    agent_core/llm/eval_candidates.py's module docstring."""
    if role != "md":
        raise HTTPException(status_code=403, detail=f"role {role!r} is not authorized to view eval candidates")
    from agent_core.llm.eval_candidates import get_eval_candidate_store

    candidate = next((c for c in get_eval_candidate_store().list_candidates(limit=10_000) if c.candidate_id == candidate_id), None)
    if candidate is None:
        raise HTTPException(status_code=404, detail=f"No eval candidate {candidate_id!r}")
    return {"candidate_id": candidate_id, "yaml_stub": candidate.to_yaml_stub()}


class EvalCandidateResolutionRequest(BaseModel):
    username: str
    role: str
    status: str  # ACCEPTED | DISMISSED
    note: str | None = None


@router.post("/eval-candidates/{candidate_id}/resolve")
def ai_eval_candidate_resolve(candidate_id: str, body: EvalCandidateResolutionRequest) -> dict[str, Any]:
    """The owner's decision on one candidate. ACCEPTED records that it
    earns a golden-eval case — it does NOT write one; a human writes the
    sql/check, the same way improvement_candidates.py's DEPLOYED records
    a decision rather than performing an edit."""
    from agent_core.llm.eval_candidates import get_eval_candidate_store

    try:
        record = get_eval_candidate_store().resolve(
            candidate_id=candidate_id, status=body.status, resolved_by=body.username, role=body.role, note=body.note
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": record.status, "candidate_id": record.candidate_id}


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
