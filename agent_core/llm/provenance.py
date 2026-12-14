"""Answer provenance — PermaBot upgrade, Phase 1 (2026-12-14).

Owner requirement: "Every answer shows source + 'data up to <date>'."

WHY THIS IS CODE AND NOT A PROMPT LINE. The instruction already existed,
in `agent_core/llm/system_prompt.py`: "Always state it plainly alongside
any Tally-sourced figure, e.g. 'Tally data up to 23 July 2025.'" That is
an instruction to a model, and a model complies most of the time. "Every
answer shows" is a guarantee, and a guarantee has to be computed from the
real tool results by code that cannot forget, cannot paraphrase, and
cannot state a date no tool actually returned.

So this module builds a provenance block the same way
`agent_core/llm/charts.py` builds a chart spec and
`agent_core/llm/actions.py` builds a ui_action: read off the REAL tool
payloads in `client.py`'s loop, validated against a closed vocabulary,
attached to the result, and rendered by the frontend as its own element
rather than as words inside the answer text.

WHAT IT NEVER DOES:

  * It never invents a date. Every date it reports was read verbatim from
    a field a tool actually returned, or (for `tally_store`) computed by
    `agent_core.tally_history.data_as_of.get_tally_data_as_of_date()`,
    which derives it from the real voucher data. A turn whose tools
    carried no date at all gets `data_as_of: None` and the frontend says
    the date is unavailable — never today's date, never a guess.
  * It never reads the answer text. Provenance describes where the
    FIGURES came from (which tools ran, what they say their source is),
    which is knowable without parsing prose.
  * It is not sent to Claude. Unlike `ui_action`/`_chart_spec`, nothing
    is POPPED from the payload here — the provenance fields a tool
    returns (`tally_data_as_of`, `data_freshness`, ...) are legitimate
    content the system prompt already asks Claude to read and restate.
    This module only *additionally* observes them, so adding it cannot
    change what any existing tool shows the model.

THE CONFLICT CASE, which is the whole reason `data_as_of` is not just
"the newest date seen". Two tools in one turn can legitimately have
different as-of dates: Tally voucher data may run to one date while a
live Excel stock sheet is current to another. Taking the maximum would
silently overstate how current the older half is, and taking the minimum
would understate the newer half. So when sources disagree the block
reports the EARLIEST date (the honest bound for the answer as a whole),
sets `as_of_conflict` true, and lists every source's own date in
`sources` so the UI can show the breakdown. The reader is told the
answer is only as current as its oldest input, which is true.
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

# A date we are willing to report. ISO only — a tool returning anything
# else is treated as having returned no date rather than having its
# string reformatted by guesswork (e.g. "23 July 2025" is unambiguous but
# "03/04/2026" is not, and this module refuses to decide which).
_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")

# The field names a tool may carry its own as-of date in. Every one of
# these is a real field already returned by a real tool in
# agent_core/llm/tools.py today — this is an observation of the existing
# contract, not a new one tools must be changed to satisfy.
_AS_OF_FIELDS = ("tally_data_as_of", "data_as_of", "as_of")

# How a source describes itself. Closed set: a payload claiming anything
# else is recorded as "unknown" rather than having its own string shown
# to the user, so a tool cannot put arbitrary text in the provenance
# line. Keep in step with SOURCE_LABELS below.
TALLY_STORE = "tally_store"
TALLY_LIVE = "tally_live"
LIVE_EXCEL = "live_excel"
APP_STORE = "app_store"
ANALYTICS_STORE = "analytics_store"
UNKNOWN_SOURCE = "unknown"

VALID_SOURCES = frozenset({TALLY_STORE, TALLY_LIVE, LIVE_EXCEL, APP_STORE, ANALYTICS_STORE, UNKNOWN_SOURCE})

# Shown to the user verbatim. Plain business language, sentence case — no
# developer vocabulary, per the repo's own UI convention.
SOURCE_LABELS: dict[str, str] = {
    TALLY_STORE: "Tally (synced accounts data)",
    TALLY_LIVE: "Tally (live connection)",
    LIVE_EXCEL: "Stock sheet (live Excel)",
    APP_STORE: "This app's own records",
    ANALYTICS_STORE: "Tally (synced accounts data)",
    UNKNOWN_SOURCE: "Source not declared",
}

# Which source each allowlisted tool reads from. Derived by reading each
# executor in agent_core/llm/tools.py, not guessed from its name. A tool
# absent from this map reports UNKNOWN_SOURCE rather than being assumed
# to be Tally — an honest "not declared" beats a confident wrong label.
TOOL_SOURCES: dict[str, str] = {
    # Tally historical store (the synced voucher/ledger data).
    "get_sales_intelligence": TALLY_STORE,
    "get_outstanding_intelligence": TALLY_STORE,
    "get_collection_intelligence": TALLY_STORE,
    "get_tally_intelligence": TALLY_STORE,
    "get_business_intelligence": TALLY_STORE,
    "get_business_performance": TALLY_STORE,
    "get_financial_summary": TALLY_STORE,
    "get_purchase_history": TALLY_STORE,
    "get_forecast": TALLY_STORE,
    "get_daily_briefing": TALLY_STORE,
    # The analytics store (DuckDB views over that same Tally data).
    "query_metric": ANALYTICS_STORE,
    "run_analytics_sql": ANALYTICS_STORE,
    "get_customer_overview": ANALYTICS_STORE,
    # Contribution engine, 2026-12-14. Tally for sales/purchase/duty/rate,
    # plus the company-filled landed-cost and contract sheets.
    "get_contribution": ANALYTICS_STORE,
    # Live Excel stock source.
    "get_inventory_intelligence": LIVE_EXCEL,
    # This app's own records (quotations, invoices, identity, memory).
    "get_customer_360": APP_STORE,
    "get_quotation_by_reference": APP_STORE,
    "get_invoice_by_reference": APP_STORE,
    "get_latest_invoice_for_customer": APP_STORE,
    "get_latest_quotation_for_customer": APP_STORE,
    "get_conversation_memory": APP_STORE,
    "get_preferences": APP_STORE,
    "get_recommendations": APP_STORE,
    "get_automation_status": APP_STORE,
}


# Tools that are not a data READ at all, and so contribute nothing to
# provenance. `render_chart` only ever restates figures another tool
# already returned (see agent_core/llm/charts.py) — listing it would add
# a meaningless "source not declared" row to a turn whose real sources
# are already named, and withholding it loses nothing, because a chart
# cannot be the only thing an answer is built on.
NON_SOURCE_TOOLS = frozenset({
    "render_chart",
    "record_task_progress",
})


def _valid_iso_date(value: Any) -> str | None:
    """The value if it is a real ISO calendar date, else None. Checked by
    constructing the actual date, so "2026-02-31" is rejected rather than
    shown to a user as a real as-of date."""
    if not isinstance(value, str):
        return None
    match = _ISO_DATE.match(value.strip())
    if match is None:
        return None
    year, month, day = (int(g) for g in match.groups())
    try:
        date(year, month, day)
    except ValueError:
        return None
    return f"{year:04d}-{month:02d}-{day:02d}"


def extract_as_of(payload: Any) -> str | None:
    """The as-of date a single tool payload declares, or None.

    Looks only at the payload's own top level and at its `data_freshness`
    sub-object — the two places the existing tools actually put it. A
    deep recursive search is deliberately avoided: it would start picking
    up unrelated business dates (a bill's due_date, a voucher's own date)
    and report one of them as "data up to", which would be worse than
    reporting nothing.
    """
    if not isinstance(payload, dict):
        return None
    for field in _AS_OF_FIELDS:
        found = _valid_iso_date(payload.get(field))
        if found:
            return found
    freshness = payload.get("data_freshness")
    if isinstance(freshness, dict):
        for field in _AS_OF_FIELDS:
            found = _valid_iso_date(freshness.get(field))
            if found:
                return found
    return None


def source_for_tool(tool_name: str) -> str:
    return TOOL_SOURCES.get(tool_name, UNKNOWN_SOURCE)


def extract_cost_basis(payload: Any) -> dict[str, Any] | None:
    """The cost-basis sentence a tool payload declares, or None.

    Owner requirement, 2026-12-15: the SAME footer on every answer —
    "estimate — cost from Tally average cost as of <date>" whenever a
    cost was used, alongside "data up to <last voucher date>".

    Computed here for the same reason `data_as_of` is: the system prompt
    also asks for the sentence, and a model complies most of the time,
    while "every answer" is a guarantee. The text is read verbatim from
    the payload's own `coverage.cost_basis_label`, which has exactly one
    author — agent_core/contribution/config.py's tally_cost_as_of_note()
    — so the footer, the screen and PermaBot's answer cannot drift apart.
    Nothing is composed here: a payload with no label contributes no
    footer, rather than one this module invented.
    """
    if not isinstance(payload, dict):
        return None
    coverage = payload.get("coverage")
    if not isinstance(coverage, dict):
        return None
    label = coverage.get("cost_basis_label")
    if not isinstance(label, str) or not label.strip():
        return None
    return {"label": label.strip(), "as_of": _valid_iso_date(coverage.get("cost_as_of"))}


def collect_signal(tool_name: str, payload: Any) -> dict[str, Any]:
    """One tool call's contribution to the turn's provenance.

    Called once per executed tool in client.py's loop, on the RAW payload
    (before masking), and it reads only — nothing is popped or altered,
    so this cannot change what the model sees.
    """
    if tool_name in NON_SOURCE_TOOLS:
        return {}
    return {
        "tool_name": tool_name,
        "source": source_for_tool(tool_name),
        "data_as_of": extract_as_of(payload),
        "cost_basis": extract_cost_basis(payload),
    }


def _tally_store_as_of() -> str | None:
    """The real latest voucher date, for a Tally-sourced tool that did not
    carry one on its own payload. One definition, shared with the rest of
    the app (see that module's docstring) — never recomputed here."""
    try:
        from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

        return _valid_iso_date(get_tally_data_as_of_date())
    except Exception:  # noqa: BLE001 — provenance must never fail a turn
        return None


def build_provenance(signals: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The validated provenance block for one chat turn, or None when the
    turn called no tool at all (a greeting, a clarifying question — there
    is no data behind it, so claiming a source would be a lie).

    Shape:
      {
        "sources":        [{"source", "label", "tools", "data_as_of"}, ...],
        "data_as_of":     "YYYY-MM-DD" | None,
        "as_of_conflict": bool,
        "tool_count":     int,
      }
    """
    executed = [s for s in signals if isinstance(s, dict) and s.get("tool_name")]
    if not executed:
        return None

    # Group by source, so the UI shows "Tally (synced accounts data)"
    # once rather than once per tool call that read it.
    by_source: dict[str, dict[str, Any]] = {}
    for signal in executed:
        source = signal.get("source")
        if source not in VALID_SOURCES:
            source = UNKNOWN_SOURCE
        as_of = _valid_iso_date(signal.get("data_as_of"))
        entry = by_source.setdefault(source, {"source": source, "label": SOURCE_LABELS[source], "tools": [], "data_as_of": None})
        if signal["tool_name"] not in entry["tools"]:
            entry["tools"].append(signal["tool_name"])
        # Within ONE source, a disagreement is not a real conflict —
        # the same store cannot be current to two different dates — so
        # the newest wins here, and genuine cross-source disagreement is
        # what sets as_of_conflict below.
        if as_of and (entry["data_as_of"] is None or as_of > entry["data_as_of"]):
            entry["data_as_of"] = as_of

    # A Tally-sourced tool that declared no date of its own still has a
    # knowable one: the store's real latest voucher. Filled in once, not
    # per tool, and only for the Tally sources — never for a source whose
    # currency this function cannot actually establish.
    tally_fallback: str | None = None
    for source in (TALLY_STORE, ANALYTICS_STORE):
        entry = by_source.get(source)
        if entry is not None and entry["data_as_of"] is None:
            if tally_fallback is None:
                tally_fallback = _tally_store_as_of()
            entry["data_as_of"] = tally_fallback

    dates = sorted({e["data_as_of"] for e in by_source.values() if e["data_as_of"]})
    # See the module docstring: the EARLIEST date is the honest bound for
    # the answer as a whole, because the answer is only as current as its
    # oldest input.
    data_as_of = dates[0] if dates else None

    # The cost-basis footer, when any tool in the turn used a cost. Only
    # one sentence is carried even if several tools declared one: they
    # all come from the same single author, so they are the same
    # sentence — and showing it twice would read as two different costs.
    cost_basis = None
    for signal in executed:
        candidate = signal.get("cost_basis")
        if isinstance(candidate, dict) and isinstance(candidate.get("label"), str):
            cost_basis = {
                "label": candidate["label"],
                "as_of": _valid_iso_date(candidate.get("as_of")),
            }
            break

    sources = sorted(by_source.values(), key=lambda e: e["source"])
    return {
        "sources": sources,
        "data_as_of": data_as_of,
        "as_of_conflict": len(dates) > 1,
        "cost_basis": cost_basis,
        "tool_count": len(executed),
    }


def is_valid_provenance(block: Any) -> bool:
    """Second, independent gate — mirrors is_valid_ui_action()'s role.
    Re-checks a block before it is attached to a result, so a malformed
    one is dropped rather than reaching the browser."""
    if not isinstance(block, dict):
        return False
    sources = block.get("sources")
    if not isinstance(sources, list) or not sources:
        return False
    for entry in sources:
        if not isinstance(entry, dict):
            return False
        if entry.get("source") not in VALID_SOURCES:
            return False
        if entry.get("label") != SOURCE_LABELS.get(entry.get("source")):
            return False
        if not isinstance(entry.get("tools"), list) or not entry["tools"]:
            return False
        if entry.get("data_as_of") is not None and _valid_iso_date(entry.get("data_as_of")) is None:
            return False
    if block.get("data_as_of") is not None and _valid_iso_date(block.get("data_as_of")) is None:
        return False
    if not isinstance(block.get("as_of_conflict"), bool):
        return False
    if not isinstance(block.get("tool_count"), int) or block["tool_count"] < 1:
        return False
    cost_basis = block.get("cost_basis")
    if cost_basis is not None:
        if not isinstance(cost_basis, dict):
            return False
        if not isinstance(cost_basis.get("label"), str) or not cost_basis["label"].strip():
            return False
        if cost_basis.get("as_of") is not None and _valid_iso_date(cost_basis.get("as_of")) is None:
            return False
    return True
