"""Tally AI Agent — natural-language business questions, grounded in real
data only — Phase 7 of the Tally AI Agent spec.

Deliberately NOT a free-form LLM call: `_classify_intent()` is a
deterministic keyword router over a FIXED set of intents, each backed by a
real, already-tested computation (agent_core.tally_intelligence.analytics
for Tally-scoped business questions; agent_core.pattern_intelligence /
agent_core.customer_identity.customer_360 for a single customer, which
already safely merges Tally + Excel sources for that one customer). No
model ever invents a number here — the `answer` string is built by
formatting the REAL structured result already computed, never generated
freely. A question that matches no known intent returns UNRECOGNIZED,
never a guess.
"""
from __future__ import annotations

import re
from typing import Any

ALLOWED_ROLES = ("md",)


class UnauthorizedTallyAgentError(Exception):
    pass


def _check_role(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedTallyAgentError(f"role {role!r} is not permitted to query the Tally AI Agent (md only)")


# Narrow, specific business patterns — checked BEFORE the generic
# customer-scoped bare-word patterns below, so e.g. "show receipt trends"
# or "which customers have payment activity" (business questions that
# happen to contain the word "payment"/"receipt") are never swallowed by
# CUSTOMER_PAYMENT_HISTORY's much broader \bpayment\b/\breceipt\b match.
_SPECIFIC_BUSINESS_INTENT_PATTERNS: list[tuple[str, list[str]]] = [
    ("JOURNAL_ACTIVITY", [r"journal"]),
    ("CONTRA_ACTIVITY", [r"\bcontra\b"]),
    ("FINANCIAL_ACTIVITY_SUMMARY", [r"financial activity"]),
    ("RECEIPTS_TOTAL", [r"how much.*received", r"money.*received", r"total receipts?"]),
    ("RECEIPT_TRENDS", [r"receipt trend"]),
    ("PAYMENT_TRENDS", [r"payment trend"]),
    ("CUSTOMERS_WITH_PAYMENT_ACTIVITY", [r"payment activity"]),
]

# Customer-scoped intents — checked next, REGARDLESS of whether a
# canonical_customer_id was actually supplied (a question like "show me
# this customer's sales history" is still recognizably a customer-scoped
# question even before a specific customer is chosen — the dispatched
# handler itself returns NEEDS_CUSTOMER honestly when none was given;
# classification and "do we have enough to answer" are different concerns).
# outstanding/balance/receivable wording is deliberately NOT listed here —
# see _OUTSTANDING_PATTERN below, which is the one genuinely ambiguous
# phrase this router disambiguates using has_customer_id, since the exact
# same words mean a single customer's own balance when a customer is
# specified and the business-wide list when one is not.
_CUSTOMER_INTENT_PATTERNS: list[tuple[str, list[str]]] = [
    ("CUSTOMER_LAST_TRANSACTION", [r"last transaction", r"when was.*last", r"most recent transaction"]),
    ("CUSTOMER_TRANSACTION_FREQUENCY", [r"how frequently", r"how often", r"transaction frequency"]),
    ("CUSTOMER_PAYMENT_HISTORY", [r"\bpayment\b", r"\breceipt\b", r"\bpaid\b"]),
    ("CUSTOMER_SALES_HISTORY", [r"sales history", r"purchase history", r"how much.*business", r"how much did we sell", r"what did.*purchase", r"what did.*sell", r"complete history", r"this customer"]),
]

# Remaining, more general business-scoped intents — checked last (after
# the specific business patterns AND the customer-scoped patterns above),
# since several of these use broad catch-all words (e.g. "trend",
# "summary") that would otherwise shadow more specific matches.
_GENERAL_BUSINESS_INTENT_PATTERNS: list[tuple[str, list[str]]] = [
    ("DECLINING_CUSTOMERS", [r"declin"]),
    ("INACTIVE_CUSTOMERS", [r"not purchased", r"haven'?t purchased", r"inactive", r"stopped (buying|purchasing)", r"become inactive"]),
    ("TOP_CUSTOMERS", [r"purchased the most", r"top customers?", r"best customers?", r"generated the most", r"which customers? .*most"]),
    ("TOP_PRODUCTS", [r"products?.*(selling|sold|top|frequently)", r"top products?"]),
    ("PERIOD_COMPARISON", [r"compare.*period", r"compare.*sales between", r"this (month|quarter|year) vs", r"vs previous", r"compare.*this (month|quarter|year)"]),
    ("SALES_BY_MONTH", [r"sales by month", r"monthly sales", r"sales.*month"]),
    ("RECENT_SALES_ACTIVITY", [r"recent sales activity", r"recent activity"]),
    ("SALES_TRENDS", [r"trend", r"compared with", r"previous period", r"what changed", r"changed compared", r"total sales"]),
    ("BUSINESS_SUMMARY", [r"business summary", r"financial summary", r"give me a summary", r"overall summary"]),
]

_OUTSTANDING_PATTERN = r"outstanding|receivable|\bbalance\b|who owes|\bowe\b"


def _classify_intent(question: str, has_customer_id: bool) -> str:
    q = question.lower()
    if re.search(_OUTSTANDING_PATTERN, q):
        return "CUSTOMER_OUTSTANDING" if has_customer_id else "CUSTOMERS_WITH_OUTSTANDING"
    for group in (_SPECIFIC_BUSINESS_INTENT_PATTERNS, _CUSTOMER_INTENT_PATTERNS, _GENERAL_BUSINESS_INTENT_PATTERNS):
        for intent, patterns in group:
            if any(re.search(p, q) for p in patterns):
                return intent
    return "UNRECOGNIZED"


def _customer_sales_history(canonical_customer_id: str | None) -> dict[str, Any]:
    if not canonical_customer_id:
        return {"status": "NEEDS_CUSTOMER", "reason": "This question needs a specific VERIFIED customer — pass canonical_customer_id."}
    from agent_core.customer_identity.customer_360 import build_customer_360
    from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns

    c360 = build_customer_360(canonical_customer_id)
    if c360.get("status") == "NOT_FOUND":
        return {"status": "NOT_FOUND", "reason": "No VERIFIED canonical customer exists with this id."}
    patterns = generate_customer_patterns(canonical_customer_id)
    return {
        "status": "OBSERVED",
        "display_name": c360.get("identity", {}).get("display_name"),
        "sales_history": c360.get("sales_history"),
        "products_purchased": c360.get("products_purchased"),
        "outstanding_history": c360.get("outstanding_history"),
        "patterns": patterns.get("patterns", []),
    }


def _customer_payment_history(canonical_customer_id: str | None) -> dict[str, Any]:
    if not canonical_customer_id:
        return {"status": "NEEDS_CUSTOMER", "reason": "This question needs a specific VERIFIED customer — pass canonical_customer_id."}
    from agent_core.customer_identity.customer_360 import build_customer_360

    c360 = build_customer_360(canonical_customer_id)
    if c360.get("status") == "NOT_FOUND":
        return {"status": "NOT_FOUND", "reason": "No VERIFIED canonical customer exists with this id."}
    timeline = c360.get("historical_activity_timeline", [])
    payments = [e for e in timeline if e.get("event_type") in ("RECEIPT", "PAYMENT")]
    if not payments:
        return {"status": "NOT_AVAILABLE", "reason": "No real Receipt/Payment events have been ingested from Tally for this customer yet.", "display_name": c360.get("identity", {}).get("display_name")}
    return {
        "status": "OBSERVED",
        "display_name": c360.get("identity", {}).get("display_name"),
        "payment_events": payments,
        "total_receipts": round(sum(e["amount"] or 0 for e in payments if e["event_type"] == "RECEIPT"), 2),
        "total_payments": round(sum(e["amount"] or 0 for e in payments if e["event_type"] == "PAYMENT"), 2),
    }


def _customer_last_transaction(canonical_customer_id: str | None) -> dict[str, Any]:
    if not canonical_customer_id:
        return {"status": "NEEDS_CUSTOMER", "reason": "This question needs a specific VERIFIED customer — pass canonical_customer_id."}
    from agent_core.customer_identity.customer_360 import build_customer_360

    c360 = build_customer_360(canonical_customer_id)
    if c360.get("status") == "NOT_FOUND":
        return {"status": "NOT_FOUND", "reason": "No VERIFIED canonical customer exists with this id."}
    timeline = [e for e in c360.get("historical_activity_timeline", []) if e.get("event_date")]
    if not timeline:
        return {"status": "NOT_AVAILABLE", "reason": "No real, dated transaction exists for this customer yet.", "display_name": c360.get("identity", {}).get("display_name")}
    latest = max(timeline, key=lambda e: e["event_date"])
    return {
        "status": "OBSERVED",
        "display_name": c360.get("identity", {}).get("display_name"),
        "last_transaction_date": latest["event_date"],
        "event_type": latest.get("event_type"),
        "amount": latest.get("amount"),
        "source": latest.get("source"),
    }


def _customer_outstanding(canonical_customer_id: str | None) -> dict[str, Any]:
    if not canonical_customer_id:
        return {"status": "NEEDS_CUSTOMER", "reason": "This question needs a specific VERIFIED customer — pass canonical_customer_id."}
    from agent_core.customer_identity.customer_360 import build_customer_360, NOT_AVAILABLE as C360_NOT_AVAILABLE

    c360 = build_customer_360(canonical_customer_id)
    if c360.get("status") == "NOT_FOUND":
        return {"status": "NOT_FOUND", "reason": "No VERIFIED canonical customer exists with this id."}
    outstanding = c360.get("outstanding_history")
    if outstanding == C360_NOT_AVAILABLE or not outstanding:
        return {"status": "NOT_AVAILABLE", "reason": "No real outstanding balance has been observed for this customer.", "display_name": c360.get("identity", {}).get("display_name")}
    return {"status": "OBSERVED", "display_name": c360.get("identity", {}).get("display_name"), "outstanding": outstanding}


def _customer_transaction_frequency(canonical_customer_id: str | None) -> dict[str, Any]:
    if not canonical_customer_id:
        return {"status": "NEEDS_CUSTOMER", "reason": "This question needs a specific VERIFIED customer — pass canonical_customer_id."}
    from agent_core.customer_identity.customer_360 import build_customer_360
    from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns

    c360 = build_customer_360(canonical_customer_id)
    if c360.get("status") == "NOT_FOUND":
        return {"status": "NOT_FOUND", "reason": "No VERIFIED canonical customer exists with this id."}
    patterns = generate_customer_patterns(canonical_customer_id)
    recency = next((p for p in patterns.get("patterns", []) if p["pattern_type"] == "CUSTOMER_PURCHASE_FREQUENCY_RECENCY"), None)
    if not recency or recency["status"] != "OBSERVED_CHANGE":
        return {"status": "INSUFFICIENT_DATA", "reason": "Not enough real dated purchase history to compute transaction frequency for this customer yet.", "display_name": c360.get("identity", {}).get("display_name")}
    return {"status": "OBSERVED", "display_name": c360.get("identity", {}).get("display_name"), **recency["metrics"]}


def _customers_by_trend(direction: str) -> dict[str, Any]:
    from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns
    from agent_core.tally_intelligence.analytics import observed_canonical_customer_ids

    observed = sorted(observed_canonical_customer_ids())
    if not observed:
        return {"status": "NOT_AVAILABLE", "reason": "No real Tally-observed customers exist yet in this environment.", "customers": []}

    matches = []
    for cid in observed:
        patterns = generate_customer_patterns(cid)
        trend = next((p for p in patterns.get("patterns", []) if p["pattern_type"] == "CUSTOMER_SALES_TREND"), None)
        if trend and trend["status"] == "OBSERVED_CHANGE" and trend["metrics"].get("direction") == direction:
            matches.append({"canonical_customer_id": cid, "display_name": patterns.get("display_name"), "pct_change": trend["metrics"].get("pct_change")})
    return {"status": "OBSERVED", "customers": matches, "customers_evaluated": len(observed)}


def _inactive_customers() -> dict[str, Any]:
    from agent_core.pattern_intelligence.customer_patterns import generate_customer_patterns
    from agent_core.tally_intelligence.analytics import observed_canonical_customer_ids

    observed = sorted(observed_canonical_customer_ids())
    if not observed:
        return {"status": "NOT_AVAILABLE", "reason": "No real Tally-observed customers exist yet in this environment.", "customers": []}

    results = []
    for cid in observed:
        patterns = generate_customer_patterns(cid)
        recency = next((p for p in patterns.get("patterns", []) if p["pattern_type"] == "CUSTOMER_PURCHASE_FREQUENCY_RECENCY"), None)
        if recency and recency["status"] == "OBSERVED_CHANGE":
            results.append({
                "canonical_customer_id": cid,
                "display_name": patterns.get("display_name"),
                "days_since_last_observed_purchase": recency["metrics"]["days_since_last_observed_purchase"],
            })
    # Real recency numbers only, sorted most-inactive-first — no invented
    # "inactive after N days" threshold (never approved anywhere in this
    # project) is applied here.
    results.sort(key=lambda r: r["days_since_last_observed_purchase"], reverse=True)
    return {"status": "OBSERVED", "customers": results, "customers_evaluated": len(observed)}


def _top_products() -> dict[str, Any]:
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    stock = store.list_all("stock")
    if not stock:
        return {"status": "NOT_AVAILABLE", "reason": "No real Tally stock/product data has been ingested yet in this environment."}
    products = sorted((r["data"] for r in stock), key=lambda d: float(d.get("value") or 0), reverse=True)
    return {
        "status": "LIMITED",
        "reason": "Ranked by current stock value from Tally's Stock Summary — Tally's own Voucher Register does not expose a per-line-item product field, so this is NOT a sales-ranked list.",
        "products": products[:10],
    }


_INTENT_DISPATCH_BUSINESS = {
    "TOP_CUSTOMERS": lambda a: a.top_customers_by_tally_sales(),
    "CUSTOMERS_WITH_OUTSTANDING": lambda a: a.customers_with_tally_outstanding(),
    "SALES_TRENDS": lambda a: a.tally_sales_trend(),
    "BUSINESS_SUMMARY": lambda a: a.business_summary(),
    "SALES_BY_MONTH": lambda a: a.sales_by_month(),
    "RECEIPTS_TOTAL": lambda a: a.receipts_total(),
    "RECEIPT_TRENDS": lambda a: a.tally_receipt_trend(),
    "PAYMENT_TRENDS": lambda a: a.tally_payment_trend(),
    "CUSTOMERS_WITH_PAYMENT_ACTIVITY": lambda a: a.customers_with_payment_activity(),
    "JOURNAL_ACTIVITY": lambda a: a.journal_activity(),
    "CONTRA_ACTIVITY": lambda a: a.contra_activity(),
    "FINANCIAL_ACTIVITY_SUMMARY": lambda a: a.financial_activity_summary(),
    "RECENT_SALES_ACTIVITY": lambda a: a.recent_sales_activity(),
    "PERIOD_COMPARISON": lambda a: a.period_comparison(),
}

_INTENT_DISPATCH_CUSTOMER = {
    "CUSTOMER_SALES_HISTORY": _customer_sales_history,
    "CUSTOMER_PAYMENT_HISTORY": _customer_payment_history,
    "CUSTOMER_LAST_TRANSACTION": _customer_last_transaction,
    "CUSTOMER_OUTSTANDING": _customer_outstanding,
    "CUSTOMER_TRANSACTION_FREQUENCY": _customer_transaction_frequency,
}

_INTENT_DISPATCH_ZERO_ARG = {
    "DECLINING_CUSTOMERS": lambda: _customers_by_trend("DECREASING"),
    "INACTIVE_CUSTOMERS": _inactive_customers,
    "TOP_PRODUCTS": _top_products,
}


def _format_answer(intent: str, result: dict[str, Any]) -> str:
    """Step 9 — concise, business-friendly, traceable-to-data text. Built
    ENTIRELY from fields the dispatched intent function already computed —
    never a new calculation, never free generation."""
    status = result.get("status")
    if status in ("NOT_AVAILABLE", "INSUFFICIENT_DATA", "NEEDS_CUSTOMER", "NOT_FOUND", "UNRECOGNIZED"):
        return result.get("reason") or f"{status}: no grounded answer available for this question."

    name = result.get("display_name")
    if intent == "BUSINESS_SUMMARY":
        return f"{result['total_records']} real Tally record(s) across {sum(1 for v in result['record_counts'].values() if v)} categor(y/ies); last sync {result.get('last_sync_at') or 'never'}."
    if intent == "TOP_CUSTOMERS":
        top = result["customers"][0] if result["customers"] else None
        return f"Top customer by real Tally sales: {top['party']} ({top['total_sales']})." if top else "No customers observed."
    if intent in ("SALES_TRENDS", "RECEIPT_TRENDS", "PAYMENT_TRENDS"):
        pct = f", {result['pct_change']}% change" if result.get("pct_change") is not None else ""
        return f"{result['direction'].capitalize()}{pct}, based on {result.get('record_count', '?')} real dated record(s)."
    if intent == "PERIOD_COMPARISON":
        a, b = result["period_a"], result["period_b"]
        return f"{a['start']}..{a['end']} ({a['total']}, {a['record_count']} record(s)) vs {b['start']}..{b['end']} ({b['total']}, {b['record_count']} record(s)) — {result['direction'].lower()}."
    if intent == "SALES_BY_MONTH":
        return f"{len(result['months'])} real month(s) of Tally sales data available."
    if intent in ("RECEIPTS_TOTAL", "PAYMENTS_TOTAL", "JOURNAL_ACTIVITY", "CONTRA_ACTIVITY"):
        return f"{result['total']} across {result['record_count']} real record(s)."
    if intent == "CUSTOMER_LAST_TRANSACTION":
        return f"{name}'s last real transaction: {result['event_type']} on {result['last_transaction_date']}."
    if intent == "CUSTOMER_TRANSACTION_FREQUENCY":
        avg = result.get("average_interval_between_purchases_days")
        return f"{name}: {result.get('purchase_count')} observed purchase(s)" + (f", averaging {avg} day(s) apart." if avg is not None else ".")
    if intent == "CUSTOMER_OUTSTANDING":
        return f"{name}: real outstanding data available (see result)."
    if intent in ("CUSTOMER_SALES_HISTORY", "CUSTOMER_PAYMENT_HISTORY"):
        return f"Real Tally-grounded data available for {name}."
    return "Real, grounded data available — see result."


def answer_tally_question(question: str, role: str = "md", canonical_customer_id: str | None = None) -> dict[str, Any]:
    _check_role(role)
    intent = _classify_intent(question, has_customer_id=bool(canonical_customer_id))

    from agent_core.tally_intelligence import analytics

    if intent in _INTENT_DISPATCH_CUSTOMER:
        result = _INTENT_DISPATCH_CUSTOMER[intent](canonical_customer_id)
    elif intent in _INTENT_DISPATCH_BUSINESS:
        result = _INTENT_DISPATCH_BUSINESS[intent](analytics)
    elif intent in _INTENT_DISPATCH_ZERO_ARG:
        result = _INTENT_DISPATCH_ZERO_ARG[intent]()
    else:
        result = {
            "status": "UNRECOGNIZED",
            "reason": "This question did not match any supported Tally AI Agent intent. Try a known question type (sales history, top customers, outstanding, payments, trends, summary, journal/contra activity, period comparison).",
        }

    # MASTER TASK v3 — this agent reads TallyHistoricalStore directly, so
    # every answer it gives is only as current as the real data in that
    # store. Attached unconditionally (same convention as this module's
    # other always-present fields) so the system prompt can instruct
    # Claude to always say this date, never silently assume "today".
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    return {
        "question": question,
        "intent": intent,
        "role": role,
        "canonical_customer_id": canonical_customer_id,
        "result": result,
        "answer": _format_answer(intent, result),
        "tally_data_as_of": get_tally_data_as_of_date(),
    }
