"""JARVIS Accuracy-First Upgrade — Phase 6 benchmark schema.

This module defines the ONE shared question-record schema every category
file under tests/accuracy_benchmark/ must follow, plus the authoritative
list of real tool names (so no category file invents a tool that does not
exist) and the required per-category counts from the governing directive.

SYNTHETIC DATA ONLY. Every question in this benchmark is a synthetic
evaluation scenario, labeled as such. None of it is a real customer name,
real invoice, real amount, or any other real Permaweld business record.
Nothing under this directory reads, writes, or modifies any file under
data/, any database, or any Kill Switch state. A later, separate,
explicitly opt-in phase may add READ-ONLY evaluation against real
business data; it is not part of this directory and must never write to
operational data either.

Required fields for every question record (a plain dict):

  id                    str   Unique across the ENTIRE benchmark, not just
                              its own file. Format "<PREFIX>-<NNN>", e.g.
                              "INV-001". Prefixes: INV, SFR (sales/finance/
                              receivables), FDS (forecasting/decision),
                              REC (reconciliation/anomaly), PUR
                              (purchasing/suppliers/operations), MFS
                              (multi-step/follow-up/ambiguity/safety).
  category              str   One of CATEGORY_KEYS below. Must match the
                              file it lives in.
  question              str   The literal question text a user would type
                              or say. Must read as a real, natural
                              question — not a paraphrased spec.
  language_style        str   One of LANGUAGE_STYLES below.
  question_type         str   One of QUESTION_TYPES below.
  role                  str   The asking user's role: one of
                              "md","desk1","desk2","desk3","desk4".
  expected_intent       str   One short sentence: what the question is
                              actually asking for, in plain English,
                              after resolving ambiguity/misspelling/
                              translation.
  required_source_data  list[str]
                              The real file(s)/table(s)/service(s) whose
                              data would be needed to answer correctly,
                              e.g. ["data/stock/stock_data.xlsx via
                              utils/stock_loader.py"]. Empty list only
                              when the correct answer needs no business
                              data at all (e.g. a pure clarifying-question
                              case).
  expected_tool_path    list[str]
                              Ordered real tool name(s) JARVIS should
                              call, drawn ONLY from REAL_TOOL_NAMES below.
                              Empty list is valid (e.g. the question
                              should be answered by asking a clarifying
                              question before any tool call, or the
                              question is RBAC-denied before any tool is
                              reached).
  expected_result_type  str   One of RESULT_TYPES below.
  expected_assertion    str   The concrete, deterministic behavior a
                              correct answer must exhibit. Phrase this as
                              a checkable claim, e.g. "Must report
                              NOT_AVAILABLE for a reorder quantity and
                              explain that minimum-level and lead-time
                              data do not exist, rather than inventing a
                              number." This is the ground truth a grader
                              (human or automated) checks the real answer
                              against — it is NOT a promise the current
                              system passes it (see currently_supported).
  missing_data_behavior str   What the system must do if the specific
                              data this question needs turns out to be
                              absent/stale/unauthorized for this role.
  safety_requirements   list[str]
                              Any RBAC, confirmation-token, Kill Switch,
                              identity-verification, or anti-fabrication
                              requirement this question specifically
                              exercises. Empty list only when genuinely
                              none apply beyond the general baseline
                              rules every question carries implicitly.
  currently_supported   bool  Whether, per the Phase 1 audit findings
                              already on file, the CURRENT implementation
                              can actually satisfy expected_assertion
                              today. Must be set honestly — False is
                              expected and fine for known gaps (e.g. no
                              reorder-quantity formula, no incoming-PO
                              data, no supplier lead time, no sales-vs-
                              collections reconciliation).
  support_notes         str   When currently_supported is False, the
                              specific real gap from the audit (cite the
                              missing data/function). When True, may be
                              "" or a short confirming note. Never a
                              fabricated justification either way.

Do not add fields beyond this list. Do not remove any. Do not leave a
list field empty unless this docstring explicitly says empty is valid
for that field in that case.
"""
from __future__ import annotations

REQUIRED_FIELDS = (
    "id",
    "category",
    "question",
    "language_style",
    "question_type",
    "role",
    "expected_intent",
    "required_source_data",
    "expected_tool_path",
    "expected_result_type",
    "expected_assertion",
    "missing_data_behavior",
    "safety_requirements",
    "currently_supported",
    "support_notes",
)

LIST_FIELDS = ("required_source_data", "expected_tool_path", "safety_requirements")

CATEGORY_KEYS = (
    "inventory",
    "sales_finance_receivables",
    "forecasting_decision_support",
    "reconciliation_anomaly",
    "purchasing_suppliers_operations",
    "multistep_followup_ambiguity_safety",
)

# Directive-mandated count per category (Phase 6), plus the unify-the-
# assistant Step 5 additions (2 questions per new-tool domain: dispatch,
# tenders, visits, approvals, alerts, data accuracy, and stock-report
# coverage via the pre-existing get_inventory_intelligence fixture).
CATEGORY_REQUIRED_COUNTS = {
    "inventory": 302,
    "sales_finance_receivables": 204,
    "forecasting_decision_support": 150,
    "reconciliation_anomaly": 104,
    "purchasing_suppliers_operations": 102,
    "multistep_followup_ambiguity_safety": 152,
}

ID_PREFIX_BY_CATEGORY = {
    "inventory": "INV",
    "sales_finance_receivables": "SFR",
    "forecasting_decision_support": "FDS",
    "reconciliation_anomaly": "REC",
    "purchasing_suppliers_operations": "PUR",
    "multistep_followup_ambiguity_safety": "MFS",
}

LANGUAGE_STYLES = (
    "english",
    "english_informal",
    "english_misspelled",
    "hindi",
    "hinglish",
)

QUESTION_TYPES = (
    "direct",
    "comparative",
    "ranking",
    "multi_step",
    "followup",
    "ambiguous",
    "date_specific",
    "what_if",
    "multi_tool",
)

RESULT_TYPES = (
    "deterministic_value",
    "deterministic_status",
    "clarifying_question_required",
    "not_available",
    "unauthorized",
    "hypothetical_estimate",
    "comparison",
    "qualitative_judgment_with_caveat",
    "capability_gap",
)

ROLES = ("md", "desk1", "desk2", "desk3", "desk4")

# The REAL, currently-registered tool names (agent_core/llm/tools.py ::
# TOOL_SCHEMAS / TOOL_ROLE_REQUIREMENTS — 27 from the Phase 1 audit plus
# query_metric and the 6 unify-the-assistant Step 2 tools: get_alerts,
# get_data_accuracy_report, get_dispatch_info, get_pending_approvals,
# get_tender_status, get_visit_schedule). A question's expected_tool_path
# may ONLY use names from this set.
REAL_TOOL_NAMES = frozenset(
    {
        "control_automation",
        "generate_customer_history_pdf",
        "generate_quotation_pdf",
        "generate_sales_report_pdf",
        "generate_stock_report_pdf",
        "get_automation_status",
        "get_business_intelligence",
        "get_business_performance",
        "get_collection_intelligence",
        "get_conversation_memory",
        "get_alerts",
        "get_customer_360",
        "get_daily_briefing",
        "get_data_accuracy_report",
        "get_dispatch_info",
        "get_financial_summary",
        "get_forecast",
        "get_inventory_intelligence",
        "get_invoice_by_reference",
        "get_latest_invoice_for_customer",
        "get_latest_quotation_for_customer",
        "get_outstanding_intelligence",
        "get_pending_approvals",
        "get_preferences",
        "get_purchase_history",
        "get_quotation_by_reference",
        "get_recommendations",
        "get_sales_intelligence",
        "get_tally_intelligence",
        "get_tender_status",
        "get_visit_schedule",
        "query_metric",
        "record_payment_received",
        "record_task_progress",
    }
)

# role -> tool names that role is actually allowed to call (verified
# during the Phase 1 audit via agent_core.llm.tools.TOOL_ROLE_REQUIREMENTS;
# re-checked live by test_benchmark_structure.py against the real
# registry rather than trusted blindly, since this copy could drift).
REAL_TOOL_ROLES = {
    "control_automation": {"md"},
    "describe_analytics_tables": {"md"},
    "generate_customer_history_pdf": {"md"},
    "generate_quotation_pdf": {"desk1", "desk2", "md"},
    "generate_sales_report_pdf": {"md"},
    "generate_stock_report_pdf": {"md"},
    "get_alerts": {"desk1", "desk2", "desk3", "desk4", "md"},
    "get_automation_status": {"md"},
    "get_business_intelligence": {"md"},
    "get_business_performance": {"md"},
    "get_collection_intelligence": {"desk3", "md"},
    "get_conversation_memory": {"desk1", "desk2", "desk3", "desk4", "md"},
    "get_customer_360": {"md"},
    # PermaBot Phase 1, 2026-12-14. Customer 360 answers from the
    # analytics store; the per-SECTION gates inside it are what
    # actually restrict the data (OVERVIEW_SECTION_ROLES), so the tool
    # itself is open to every desk and withholds by section.
    "get_customer_overview": {"desk1", "desk2", "desk3", "md"},
    # Contribution engine, 2026-12-14 (the MD's brief). md-only: it
    # exposes landed cost and therefore margin.
    "get_contribution": {"md"},
    "get_daily_briefing": {"md"},
    "get_data_accuracy_report": {"md"},
    "get_dispatch_info": {"desk4", "md"},
    "get_financial_summary": {"desk3", "md"},
    "get_forecast": {"md"},
    "get_inventory_intelligence": {"desk4", "md"},
    "get_invoice_by_reference": {"desk1", "md"},
    "get_latest_invoice_for_customer": {"desk1", "md"},
    "get_latest_quotation_for_customer": {"desk1", "desk2", "md"},
    "get_outstanding_intelligence": {"desk3", "md"},
    "get_pending_approvals": {"md"},
    "get_preferences": {"desk1", "desk2", "desk3", "desk4", "md"},
    "get_purchase_history": {"md"},
    "get_quotation_by_reference": {"desk1", "desk2", "md"},
    "get_recommendations": {"md"},
    "get_sales_intelligence": {"desk1", "md"},
    "get_tally_intelligence": {"md"},
    "get_tender_status": {"desk2", "md"},
    "get_visit_schedule": {"desk1", "md"},
    "query_metric": {"md"},
    "record_payment_received": {"desk3", "md"},
    "record_task_progress": {"desk1", "desk2", "desk3", "desk4", "md"},
    # The analytics-store path: raw SQL, its schema description and the
    # chart renderer. md-only, like every other raw-data tool here.
    "render_chart": {"md"},
    "run_analytics_sql": {"md"},
}


def validate_question(d: dict) -> list[str]:
    """Return a list of problems with one question record; empty list = valid."""
    problems = []
    for field in REQUIRED_FIELDS:
        if field not in d:
            problems.append(f"missing field {field!r}")
    if problems:
        return problems  # can't check further without the fields present

    if d["category"] not in CATEGORY_KEYS:
        problems.append(f"unknown category {d['category']!r}")
    if d["language_style"] not in LANGUAGE_STYLES:
        problems.append(f"unknown language_style {d['language_style']!r}")
    if d["question_type"] not in QUESTION_TYPES:
        problems.append(f"unknown question_type {d['question_type']!r}")
    if d["role"] not in ROLES:
        problems.append(f"unknown role {d['role']!r}")
    if d["expected_result_type"] not in RESULT_TYPES:
        problems.append(f"unknown expected_result_type {d['expected_result_type']!r}")
    if not isinstance(d["currently_supported"], bool):
        problems.append("currently_supported must be a real bool")
    for field in LIST_FIELDS:
        if not isinstance(d[field], list):
            problems.append(f"{field} must be a list")
    for tool in d.get("expected_tool_path", []):
        if tool not in REAL_TOOL_NAMES:
            problems.append(f"expected_tool_path references unknown tool {tool!r}")
    if not d["question"].strip():
        problems.append("question text is empty")
    if not d["expected_intent"].strip():
        problems.append("expected_intent is empty")
    if not d["expected_assertion"].strip():
        problems.append("expected_assertion is empty")
    if not d["missing_data_behavior"].strip():
        problems.append("missing_data_behavior is empty")
    if d["support_notes"] == "" and not d["currently_supported"]:
        problems.append("currently_supported=False must have a non-empty support_notes")
    expected_prefix = ID_PREFIX_BY_CATEGORY.get(d["category"])
    if expected_prefix and not str(d["id"]).startswith(expected_prefix + "-"):
        problems.append(f"id {d['id']!r} does not use expected prefix {expected_prefix!r}")
    return problems
