import json
import os

import pandas as pd
from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from core import config  # noqa: F401 — sets sys.path to C:\Users\rajpu\Desktop\permaweld_ai
from services.data_helpers import load_billing_df

router = APIRouter()

QUOTE_LOG = r"C:\Users\rajpu\Desktop\permaweld_ai\data\quotations\quote_log.json"


class ChatMessage(BaseModel):
    role: str
    text: str


class SearchRequest(BaseModel):
    query: str
    history: list[ChatMessage] = []


def _detect_customer_name(query: str, *dataframes: pd.DataFrame) -> str | None:
    """Phase 29 Part 8 — does this free-text query name a real, known
    customer? Checked against `client_name` values already loaded by this
    same function's sales/billing lookups (no new data source, no guess at
    company names never seen in real data). A match requires the real name
    (or the query) to appear as a case-insensitive substring of the other,
    with at least 4 characters, to avoid tripping on short common words.
    Returns the first, longest such real name — never invents one."""
    query_cf = query.strip().casefold()
    if len(query_cf) < 4:
        return None
    candidates: set[str] = set()
    for df in dataframes:
        if df is None or df.empty or "client_name" not in df.columns:
            continue
        candidates.update(str(v) for v in df["client_name"].dropna().unique())

    best: str | None = None
    for name in candidates:
        name_cf = name.strip().casefold()
        if len(name_cf) < 4:
            continue
        if name_cf in query_cf or query_cf in name_cf:
            if best is None or len(name_cf) > len(best.casefold()):
                best = name
    return best


def _format_customer_context(context: dict) -> str:
    """Renders build_customer_context()'s already-bounded, already-sourced
    dict as text for the LLM prompt — no new facts are computed here, only
    formatting of what that function returned (including its own
    NOT_AVAILABLE / empty-list honesty)."""
    if not context.get("customer_key"):
        return ""
    lines = [f"CUSTOMER 360 for '{context.get('display_name') or context['customer_key']}':"]
    lines.append(f"  Known since: {context.get('known_since') or 'NOT_AVAILABLE'} | Last interaction: {context.get('last_interaction') or 'NOT_AVAILABLE'}")
    metrics = context.get("metrics") or {}
    if metrics:
        lines.append("  Metrics: " + ", ".join(f"{k}={v}" for k, v in metrics.items()))
    recent = context.get("recent_events") or []
    if recent:
        lines.append(f"  Recent activity ({len(recent)} shown, most recent first):")
        for e in recent[:5]:
            lines.append(f"    - {e.get('event_date') or '?'} {e.get('event_type')} | {e.get('source')} | amount={e.get('amount')}")
    recs = context.get("prior_recommendations") or []
    if recs:
        lines.append(f"  Prior AI recommendations ({len(recs)}):")
        for r in recs[:5]:
            lines.append(f"    - {r.get('first_observed_at')}: {r.get('summary')} | feedback={r.get('feedback_status')} | outcome={r.get('outcome_status')}")
    lines.append(f"  Data completeness: {context.get('data_completeness_note')}")
    return "\n".join(lines)


def _build_context(query: str) -> str:
    """Gather business data matching `query` — ported from login_dashboard.py's
    _gs_build_context, using the canonical utils/*_loader.py functions instead of
    the file's own duplicate ad-hoc Excel parsing."""
    ctx_parts = []

    try:
        from utils.sales_loader import get_available_years, load_register_by_year
        years = get_available_years()
        reg = load_register_by_year(years[-1]) if years else pd.DataFrame()
        if not reg.empty:
            if "gross_total" in reg.columns:
                total_rev = reg["gross_total"].sum()
                ctx_parts.append(f"SALES (current year): Total revenue Rs {total_rev:,.0f}")
                if "client_name" in reg.columns:
                    top = reg.groupby("client_name")["gross_total"].sum().nlargest(5)
                    ctx_parts.append("Top 5 clients by revenue: " + "; ".join(f"{n}: Rs {v:,.0f}" for n, v in top.items()))
            mask = pd.Series([False] * len(reg), index=reg.index)
            for col in ["client_name", "product", "narration", "voucher_no"]:
                if col in reg.columns:
                    mask |= reg[col].astype(str).str.contains(query, case=False, na=False)
            if any(c.isdigit() for c in query):
                if "gross_total" in reg.columns:
                    mask |= reg["gross_total"].astype(str).str.contains(query, na=False)
            sales_res = reg[mask]
            if not sales_res.empty:
                sample = sales_res.head(10)
                rows = [f"  - {r.get('client_name','?')} | {r.get('product','?')} | Rs {r.get('gross_total',0):,.0f} | {r.get('date','')}"
                        for _, r in sample.iterrows()]
                ctx_parts.append(f"SALES matching '{query}' ({len(sales_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Sales data: unavailable ({e})")

    try:
        billing = load_billing_df()
        if not billing.empty:
            if "outstanding_amount" in billing.columns:
                total_out = billing["outstanding_amount"].sum()
                ctx_parts.append(f"BILLING: Total outstanding Rs {total_out:,.0f}")
                if "payment_status" in billing.columns:
                    overdue = billing[billing["payment_status"].astype(str).str.contains("overdue|pending|unpaid", case=False, na=False)]
                    if not overdue.empty:
                        ctx_parts.append(f"Overdue invoices: {len(overdue)} | Rs {overdue['outstanding_amount'].sum():,.0f}")
            mask = pd.Series([False] * len(billing), index=billing.index)
            for col in ["client_name", "invoice_no", "payment_status", "product", "centre", "month"]:
                if col in billing.columns:
                    mask |= billing[col].astype(str).str.contains(query, case=False, na=False)
            if any(c.isdigit() for c in query):
                for col in ["invoice_amount", "outstanding_amount"]:
                    if col in billing.columns:
                        mask |= billing[col].astype(str).str.contains(query, na=False)
            bill_res = billing[mask]
            if not bill_res.empty:
                sample = bill_res.head(10)
                rows = [f"  - {r.get('client_name','?')} | Inv: {r.get('invoice_no','?')} | Rs {r.get('outstanding_amount',0):,.0f} | {r.get('payment_status','?')}"
                        for _, r in sample.iterrows()]
                ctx_parts.append(f"BILLING matching '{query}' ({len(bill_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Billing data: unavailable ({e})")

    try:
        from utils.tender_loader import load_tender_data
        td = load_tender_data()
        frames = [v for v in td.values() if isinstance(v, pd.DataFrame) and not v.empty]
        if frames:
            tender_all = pd.concat(frames, ignore_index=True)
            if "tender_value" in tender_all.columns:
                ctx_parts.append(f"TENDER: {len(tender_all)} total tenders | Value Rs {tender_all['tender_value'].sum():,.0f}")
            if "po_status" in tender_all.columns:
                won = tender_all[tender_all["po_status"].astype(str).str.contains("received|won|order", case=False, na=False)]
                ctx_parts.append(f"PO Received: {len(won)}")
            mask = pd.Series([False] * len(tender_all), index=tender_all.index)
            for col in ["client_name", "product", "po_status", "po_number", "details", "employee"]:
                if col in tender_all.columns:
                    mask |= tender_all[col].astype(str).str.contains(query, case=False, na=False)
            tend_res = tender_all[mask]
            if not tend_res.empty:
                sample = tend_res.head(10)
                rows = [f"  - {r.get('client_name','?')} | {r.get('product','?')} | Rs {r.get('tender_value',0):,.0f} | {r.get('po_status','?')}"
                        for _, r in sample.iterrows()]
                ctx_parts.append(f"TENDER matching '{query}' ({len(tend_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Tender data: unavailable ({e})")

    try:
        from utils.stock_loader import get_combined_stock_df
        stock_all = get_combined_stock_df()
        if not stock_all.empty:
            bal_col = next((c for c in ["balance", "bal", "qty", "closing", "current_stock"] if c in stock_all.columns), None)
            if bal_col:
                ctx_parts.append(f"STOCK: {len(stock_all)} products | Total balance {stock_all[bal_col].sum():,.0f} units")
                low = stock_all[stock_all[bal_col] <= 0]
                if not low.empty:
                    ctx_parts.append(f"Out of stock: {len(low)} products")
            mask = pd.Series([False] * len(stock_all), index=stock_all.index)
            for col in ["product", "product_name", "category", "pack", "grade"]:
                if col in stock_all.columns:
                    mask |= stock_all[col].astype(str).str.contains(query, case=False, na=False)
            stk_res = stock_all[mask]
            if not stk_res.empty:
                sample = stk_res.head(10)
                rows = []
                for _, r in sample.iterrows():
                    bal = r.get(bal_col, "?") if bal_col else "?"
                    rows.append(f"  - {r.get('product', r.get('product_name','?'))} | {r.get('category','?')} | Balance: {bal}")
                ctx_parts.append(f"STOCK matching '{query}' ({len(stk_res)} records):\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Stock data: unavailable ({e})")

    try:
        if os.path.exists(QUOTE_LOG):
            with open(QUOTE_LOG, "r", encoding="utf-8") as f:
                quotes = json.load(f)
            ctx_parts.append(f"QUOTATIONS: {len(quotes)} total quotes")
            matched_q = [q for q in quotes if
                         query.lower() in str(q.get("client_name", "")).lower() or
                         query.lower() in str(q.get("client", "")).lower() or
                         query.lower() in str(q.get("quote_no", "")).lower() or
                         query.lower() in str(q.get("grand_total", "")).lower()]
            if matched_q:
                rows = [f"  - {q.get('quote_no','?')} | {q.get('client_name',q.get('client','?'))} | Rs {q.get('grand_total',0):,.0f} | {q.get('date','')[:10]}"
                        for q in matched_q[:8]]
                ctx_parts.append(f"QUOTATIONS matching '{query}':\n" + "\n".join(rows))
    except Exception as e:
        ctx_parts.append(f"Quotations: unavailable ({e})")

    try:
        from agent_core.customer_history.context import build_customer_context
        from agent_core.customer_history.keys import compute_customer_key

        customer_name = _detect_customer_name(query, locals().get("reg"), locals().get("billing"))
        if customer_name:
            customer_ctx = build_customer_context(compute_customer_key(customer_name))
            formatted = _format_customer_context(customer_ctx)
            if formatted:
                ctx_parts.append(formatted)
    except Exception as e:
        ctx_parts.append(f"Customer 360 context: unavailable ({e})")

    return "\n\n".join(ctx_parts)


def _ask_claude(query: str, context: str, chat_history: list) -> str:
    from utils.ai_helper import ask_claude

    system_prompt = """You are Permaweld's intelligent business assistant — 36-year-old industrial energy solutions company in Karnataka, India.
You have access to real business data: Sales, Billing, Tender, Stock, Quotations.

Answer rules:
- Give DETAILED, ACCURATE answers using the data provided
- Use specific numbers, client names, amounts from the data
- Format with markdown: use **bold** for key figures, bullet points for lists
- For financial queries: show exact rupee amounts
- For stock queries: show product details, balances
- Be conversational and precise — like a smart business advisor
- If data not found for query, say so clearly
- Remember previous questions in the conversation for context
- Maximum 4-5 paragraphs or bullet points — comprehensive but concise
- When asked to calculate — calculate exactly from the data"""

    conv_context = ""
    if chat_history:
        prev = chat_history[-6:]
        conv_context = "\n\nConversation so far:\n"
        for m in prev:
            role = "User" if m["role"] == "user" else "Assistant"
            conv_context += f"{role}: {m['text'][:200]}\n"

    prompt = f"""Business data context:
{context}
{conv_context}
Current question: {query}

Give a comprehensive, helpful answer based on the data above."""

    return ask_claude(prompt, system=system_prompt)


@router.post("")
async def search(body: SearchRequest):
    context = await run_in_threadpool(_build_context, body.query)
    history = [m.model_dump() for m in body.history]
    answer = await run_in_threadpool(_ask_claude, body.query, context, history)
    return {"answer": answer}
