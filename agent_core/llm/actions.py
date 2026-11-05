"""Phase 72 — Typed, allowlisted UI Action Registry.

A "ui_action" is a small, structural hint a TRUSTED tool executor attaches
to its own result so the frontend can offer a safe, one-click navigation
or PDF-download affordance — e.g. "Open this customer's profile" after
get_customer_360 resolves a VERIFIED identity, or "Open the generated PDF"
after a PDF-link tool resolves a real quotation.

This is NOT an arbitrary command executor and never will be. It is a
closed, finite set of READ_ONLY UI hints:

  build_ui_action() below is the ONLY place a ui_action dict is ever
  constructed, and it is called ONLY by this phase's own trusted tool
  code (agent_core/llm/tools.py, fastapi_service/routers/ai_chat.py) —
  NEVER by Claude directly, and NEVER from an action type or parameter
  Claude supplies in its own text. The customer_name/quote_no/invoice_no
  values that end up inside a ui_action always come from a value THIS
  SAME tool call already independently verified/resolved against real
  data (e.g. _resolve_customer_identity()'s own output) — never copied
  verbatim from the user's raw message or from Claude's free text.

  agent_core/llm/client.py's run_chat() is the second, independent gate:
  every ui_action a tool payload carries is re-validated against
  is_valid_ui_action() before it is ever attached to a ChatResult and
  returned to the caller — a malformed or unknown action type is silently
  dropped, never passed through "as-is".

  next-app/lib/actions/action-registry.ts is the THIRD, independent gate
  on the frontend: a fixed TypeScript Record<ActionType, executor> map.
  There is no code path anywhere in this stack that takes a free-form
  string and turns it into a route change, a fetch URL, or any other
  executable operation — every action type must appear in all three
  allowlists (this file, client.py's validation, and the frontend
  registry) or it does nothing.

Every action type defined here is READ_ONLY (see risk_level below) —
Phase 72 implements no WRITE, DESTRUCTIVE, or EXTERNAL_SEND action. A
future phase adding one MUST reuse the existing confirmation-token
pattern already proven by agent_core.llm.tools.tool_control_automation
(issue → explicit user confirmation → consume-and-execute) rather than
inventing a second approval mechanism — see that function's own
docstring for the exact contract to follow.
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# The allowlist. Each action type maps to its EXACT required parameter key
# set — an action with extra, missing, or renamed keys is rejected outright
# (frozenset equality, not "contains"), so a future bug that accidentally
# attaches an unexpected extra field (e.g. a raw file path) can never slip
# through silently.
# ---------------------------------------------------------------------------
ACTION_PARAM_SCHEMA: dict[str, frozenset[str]] = {
    # Navigate to one VERIFIED customer's full profile (Customer Lookup).
    "OPEN_CUSTOMER": frozenset({"canonical_customer_id", "display_name"}),
    # Navigate to the Quotations page, pre-filtered to one real quote_no.
    "OPEN_QUOTATION": frozenset({"quote_no"}),
    # Navigate to the Invoices page, pre-filtered to one real invoice_no.
    "OPEN_INVOICE": frozenset({"invoice_no"}),
    # Offer the EXISTING quotation-PDF download endpoint for one real quote.
    "GENERATE_QUOTATION_PDF": frozenset({"quote_no", "download_url"}),
    # Offer the EXISTING client-report PDF endpoint for one VERIFIED customer.
    "GENERATE_CUSTOMER_HISTORY_PDF": frozenset({"canonical_customer_id", "display_name", "download_url"}),
    # Offer the EXISTING monthly sales-report PDF endpoint.
    "GENERATE_SALES_REPORT_PDF": frozenset({"month", "year", "download_url"}),
    # Phase 83A — offer the EXISTING stock-report PDF endpoint. No
    # customer/month-year scoping exists for this report (unlike the two
    # above), so download_url is the only real parameter — not a
    # placeholder, the honest schema for an unfiltered, single report.
    "GENERATE_STOCK_REPORT_PDF": frozenset({"download_url"}),
    # Phase 75 — flat navigation to an existing page, no pre-filter
    # possible: none of these 4 target pages reads any search param
    # (confirmed by inspection of each page.tsx before adding these),
    # unlike OPEN_CUSTOMER/OPEN_QUOTATION/OPEN_INVOICE above, which all
    # pre-filter their target page via a real query param. An empty
    # frozenset is therefore the correct, honest schema here — not a
    # placeholder for parameters this phase chose to omit.
    "OPEN_OUTSTANDING": frozenset(),
    "OPEN_SALES": frozenset(),
    "OPEN_STOCK": frozenset(),
    "OPEN_AUTOMATION_CENTER": frozenset(),
    # Phase 77 — navigate to the new /purchase-history page, pre-filtered
    # to one real party. Same shape as OPEN_CUSTOMER: parameters come
    # from an already-VERIFIED identity, never from Claude's raw text.
    "OPEN_PURCHASE_HISTORY": frozenset({"canonical_customer_id", "display_name"}),
    # Phase 83A — backfilling ui_actions onto 5 previously answer-only
    # tools (Phase 83 audit Part D). Same flat-navigation shape as the
    # Phase 75 four above: each target page reads no search param, so an
    # empty frozenset is the correct, honest schema — not a placeholder.
    "OPEN_RECOMMENDATIONS": frozenset(),
    "OPEN_COMMAND_CENTER": frozenset(),
    "OPEN_TALLY": frozenset(),
    "OPEN_FORECASTING": frozenset(),
    "OPEN_AI_MEMORY": frozenset(),
}

# Every action type this phase defines is read-only: none creates, edits,
# or deletes a business record, sends an external message, or requires
# confirmation (Section 7/8 of the Phase 72 brief: "do not ask unnecessary
# confirmation for safe read-only actions"). PDF generation is included as
# READ_ONLY per the brief's own Section 5 guidance ("GENERATE_PDF: READ_ONLY
# if local generation only") — every PDF tool here only ever re-renders
# already-saved business data through an EXISTING generator; none creates
# a new quotation/invoice/customer record.
ACTION_RISK_LEVELS: dict[str, str] = {name: "READ_ONLY" for name in ACTION_PARAM_SCHEMA}

ALLOWED_ACTION_TYPES = frozenset(ACTION_PARAM_SCHEMA.keys())


def build_ui_action(action_type: str, parameters: dict[str, Any]) -> dict[str, Any] | None:
    """Validate and construct one ui_action dict. Returns None (never
    raises) if action_type is unknown or parameters don't match that
    type's exact required key set — a tool's real answer must never be
    broken by a UI-hint construction bug, so callers always do
    `result["ui_action"] = build_ui_action(...)`, happily storing None."""
    if action_type not in ACTION_PARAM_SCHEMA:
        return None
    if not isinstance(parameters, dict) or frozenset(parameters.keys()) != ACTION_PARAM_SCHEMA[action_type]:
        return None
    return {"type": action_type, "parameters": parameters, "risk_level": ACTION_RISK_LEVELS[action_type]}


def is_valid_ui_action(action: Any) -> bool:
    """The second, independent gate — used by agent_core/llm/client.py to
    re-validate a tool's ui_action before it is ever returned to a caller.
    Deliberately duplicates build_ui_action()'s own check against the raw
    dict shape (rather than trusting that a payload shaped like a
    ui_action was actually produced by build_ui_action()) so a future tool
    author can never bypass validation by hand-constructing the dict."""
    if not isinstance(action, dict):
        return False
    action_type = action.get("type")
    parameters = action.get("parameters")
    if action_type not in ACTION_PARAM_SCHEMA or not isinstance(parameters, dict):
        return False
    # risk_level must match the ONE known-correct value for this action
    # type exactly — never trusted from the candidate dict itself. Every
    # action type this phase defines is READ_ONLY, so in practice this
    # rejects any candidate claiming WRITE/DESTRUCTIVE/EXTERNAL_SEND (or
    # anything else) even if its type/parameters are otherwise well-formed.
    if action.get("risk_level") != ACTION_RISK_LEVELS[action_type]:
        return False
    return frozenset(parameters.keys()) == ACTION_PARAM_SCHEMA[action_type]
