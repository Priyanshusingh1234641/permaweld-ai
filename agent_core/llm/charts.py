"""Chart specs for PermaBot answers — 2026-12-13.

Owner goal: "Add a safe chart tool: PermaBot returns a chart spec (type
bar/line/pie, title, labels, values, units) built ONLY from query results;
the frontend renders it with recharts inside the chat bubble."

A chart spec is DATA, never code and never markup. It is a closed,
validated shape — chart type from a fixed set, a title, and a list of
(label, value) points — and this module is the single place that decides
whether a candidate spec is one. The same three-independent-gates
structure agent_core/llm/actions.py already established for ui_action
applies here for exactly the same reason:

  1. validate_chart_spec() below is the ONLY place a chart spec is ever
     accepted. It is strict by construction: an unknown chart type, a
     non-numeric value, a label that is not a string, a mismatched
     label/value count, or more points than a phone screen can show are
     all rejected outright rather than repaired.
  2. agent_core/llm/client.py's run_chat() re-validates every spec a tool
     payload carries before attaching it to a ChatResult — a malformed
     spec is silently dropped, never passed through.
  3. next-app/lib/charts/chart-spec.ts is the frontend's own independent
     re-validation before anything reaches recharts.

WHY THIS IS SAFE EVEN THOUGH CLAUDE COMPOSES IT. Unlike a ui_action —
which a trusted executor builds from data it already verified — the
numbers in a chart necessarily come from the model, because only the
model knows which rows of which query result it wants plotted. That is a
real difference, and it is handled by being honest about what the chart
is: a RESTATEMENT of figures the answer text already gives, drawn from
rows run_analytics_sql/query_metric actually returned in this same turn.
The chart is never the source of a number and never introduces one the
answer does not also state in words. Three things follow, all enforced
here or in the prompt:

  * No computation happens in this module. Values are plotted exactly as
    given; nothing is summed, scaled, interpolated, or extrapolated.
  * The spec carries a `source` string naming the tool result the figures
    came from, so an answer's chart can be traced back to a logged query.
  * The prompt (system_prompt.py's CHART_NOTE) states plainly that a
    chart may only restate figures already obtained from a tool in this
    turn, and that inventing or adjusting a value for a nicer-looking
    chart is the same violation as inventing one in the text.

MASKING. A chart spec's labels are customer/product/supplier names, so
the spec Claude writes carries MASKED tokens (CUST_xxx) exactly like the
rest of its output — it is composing from an already-masked tool result.
unmask_chart_spec() below puts the real names back on the way out to the
browser, the same one-way boundary agent_core/llm/client.py already
applies to the answer text itself. Claude never sees a real name here,
and the user never sees a token.
"""
from __future__ import annotations

from typing import Any

# The closed set of chart types. Each must have a renderer in the
# frontend's own registry (next-app/components/chat/answer-chart.tsx) —
# a type listed here with no renderer there would render nothing, so the
# two lists are kept deliberately short and are covered by a test on
# each side.
CHART_TYPES = frozenset({"bar", "line", "pie"})

# A chat bubble on a phone is about 320 CSS pixels wide. Beyond roughly
# this many categories a bar chart's labels overlap into illegibility and
# a pie becomes a colour wheel — so a spec asking for more is a mistake
# worth refusing rather than rendering badly.
MAX_POINTS = 24

# A pie chart of more than 8 slices is unreadable at chat-bubble size
# whatever the label length. Stricter than MAX_POINTS on purpose.
MAX_PIE_POINTS = 8

MAX_TITLE_CHARS = 120
MAX_LABEL_CHARS = 60
MAX_UNIT_CHARS = 24
MAX_SOURCE_CHARS = 200

# The units a figure in this business is ever expressed in. "rupees" is
# by far the common case; the others exist so a quantity or count chart
# is not forced to claim it is money. A free-form unit string is NOT
# accepted — it is the one field most likely to be used to smuggle
# explanatory text into a place the UI renders verbatim.
CHART_UNITS = frozenset({"rupees", "quantity", "count", "percent", "days"})


class ChartSpecError(ValueError):
    """Raised by validate_chart_spec() with a message written for the
    MODEL to read and correct, the same convention
    agent_core/analytics_store/sql_tool.py's SqlNotAllowedError follows —
    the expected next move is a fixed spec, not a failed answer."""


def _clean_text(value: Any, *, field: str, max_chars: int) -> str:
    if not isinstance(value, str):
        raise ChartSpecError(f"{field} must be a string.")
    # Newlines and control characters would break out of the single-line
    # text node the UI renders this into.
    text = " ".join(value.split()).strip()
    if not text:
        raise ChartSpecError(f"{field} must not be empty.")
    if len(text) > max_chars:
        raise ChartSpecError(f"{field} must be at most {max_chars} characters (got {len(text)}).")
    return text


def _clean_number(value: Any, *, index: int) -> float:
    # bool is an int subclass in Python; a True in a values list is a
    # mistake, never a real figure.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ChartSpecError(f"values[{index}] must be a number (got {type(value).__name__}).")
    number = float(value)
    # NaN/inf survive json.loads of a Python-side payload and would render
    # as a blank or infinite bar.
    if number != number or number in (float("inf"), float("-inf")):
        raise ChartSpecError(f"values[{index}] must be a finite number.")
    return number


def validate_chart_spec(candidate: Any) -> dict[str, Any]:
    """Returns the cleaned, canonical spec, or raises ChartSpecError.

    Deliberately returns a NEW dict containing only known keys — an
    unexpected extra field a caller attached is dropped rather than
    passed through to the browser, the same frozenset-equality strictness
    agent_core/llm/actions.py's ACTION_PARAM_SCHEMA applies.
    """
    if not isinstance(candidate, dict):
        raise ChartSpecError("A chart spec must be an object.")

    chart_type = candidate.get("chart_type")
    if chart_type not in CHART_TYPES:
        raise ChartSpecError(f"chart_type must be one of {sorted(CHART_TYPES)}.")

    title = _clean_text(candidate.get("title"), field="title", max_chars=MAX_TITLE_CHARS)

    unit = candidate.get("unit")
    if unit not in CHART_UNITS:
        raise ChartSpecError(f"unit must be one of {sorted(CHART_UNITS)}.")

    labels = candidate.get("labels")
    values = candidate.get("values")
    if not isinstance(labels, list) or not isinstance(values, list):
        raise ChartSpecError("labels and values must both be lists.")
    if len(labels) != len(values):
        raise ChartSpecError(f"labels and values must be the same length (got {len(labels)} and {len(values)}).")
    if not labels:
        raise ChartSpecError("A chart needs at least one point.")
    limit = MAX_PIE_POINTS if chart_type == "pie" else MAX_POINTS
    if len(labels) > limit:
        raise ChartSpecError(
            f"A {chart_type} chart may have at most {limit} points (got {len(labels)}). "
            "Show the top rows and say in the text that the rest are not plotted."
        )

    clean_labels = [_clean_text(label, field=f"labels[{i}]", max_chars=MAX_LABEL_CHARS) for i, label in enumerate(labels)]
    clean_values = [_clean_number(value, index=i) for i, value in enumerate(values)]

    # A pie of negative or zero-summing values has no meaningful geometry.
    if chart_type == "pie":
        if any(value < 0 for value in clean_values):
            raise ChartSpecError("A pie chart cannot show negative values — use a bar chart for a change or variance.")
        if sum(clean_values) <= 0:
            raise ChartSpecError("A pie chart needs values that sum to more than zero.")

    spec: dict[str, Any] = {
        "chart_type": chart_type,
        "title": title,
        "unit": unit,
        "labels": clean_labels,
        "values": clean_values,
    }

    # Optional, both free-ish text but length-capped and whitespace-
    # collapsed like every other string here.
    series_label = candidate.get("series_label")
    if series_label is not None:
        spec["series_label"] = _clean_text(series_label, field="series_label", max_chars=MAX_LABEL_CHARS)
    source = candidate.get("source")
    if source is not None:
        spec["source"] = _clean_text(source, field="source", max_chars=MAX_SOURCE_CHARS)

    return spec


def is_valid_chart_spec(candidate: Any) -> bool:
    """The non-raising form agent_core/llm/client.py's loop uses as its
    second, independent gate."""
    try:
        validate_chart_spec(candidate)
        return True
    except ChartSpecError:
        return False


def unmask_chart_spec(spec: dict[str, Any], masking_session: Any) -> dict[str, Any]:
    """Replaces masking tokens in the spec's user-visible text with the
    real names, for display only.

    Applied at the same boundary client.py already unmasks the answer
    text at, and for the same reason: the browser shows real names to an
    authenticated user who is already authorized to see them; Claude saw
    only tokens. Values are untouched — a figure is never masked in the
    first place.

    A masking session that cannot resolve a token leaves it as-is rather
    than failing the whole chart; the frontend's own spec check then
    still renders it, which is the honest degradation (a visible
    unresolved label) rather than a silently dropped chart.
    """
    if masking_session is None:
        return spec
    unmasked = dict(spec)
    for field in ("title", "series_label", "source"):
        if isinstance(unmasked.get(field), str):
            unmasked[field] = masking_session.unmask_text(unmasked[field]) or unmasked[field]
    unmasked["labels"] = [
        (masking_session.unmask_text(label) or label) if isinstance(label, str) else label
        for label in unmasked.get("labels", [])
    ]
    return unmasked
