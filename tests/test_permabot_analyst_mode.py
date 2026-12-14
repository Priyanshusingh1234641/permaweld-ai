"""PermaBot analyst mode — analysis classification, tool budget, charts,
and the voice answer split. 2026-12-13.

HERMETIC: no network, no Claude call, no live service, no Tally
connection, no write. Every test here is pure in-process logic over the
modules it imports. The one test that exercises the tool-calling loop
uses a fake Anthropic client built in the test itself.
"""
from __future__ import annotations

import pytest

from agent_core.llm.analysis_mode import classify_analysis_question, is_analysis_question
from agent_core.llm.charts import (
    CHART_TYPES,
    CHART_UNITS,
    MAX_PIE_POINTS,
    MAX_POINTS,
    ChartSpecError,
    is_valid_chart_spec,
    unmask_chart_spec,
    validate_chart_spec,
)
from agent_core.llm.config import ANALYSIS_MAX_TOKENS, LlmConfig
from agent_core.llm.system_prompt import (
    ANALYSIS_MODE_NOTE,
    CHART_NOTE,
    VOICE_CHANNEL_NOTE,
    build_system_prompt,
    parse_voice_response,
)
from agent_core.llm.tools import ALLOWED_TOOL_NAMES, TOOL_SCHEMAS, tool_render_chart


# ---------------------------------------------------------------------------
# Part 2 — the analysis classifier
# ---------------------------------------------------------------------------

# Every one of these must be treated as analysis. The Hindi and Hinglish
# cases matter as much as the English ones: the owner asks in all three,
# and a classifier that only fires in English would silently downgrade
# two thirds of real analysis questions to a plain lookup.
ANALYSIS_QUESTIONS = [
    # English — why
    "Why did sales drop compared to last year and how can we increase it?",
    "What caused the fall in collections this quarter?",
    "Explain the drop in OMEGA sales.",
    # English — improve
    "How can we increase sales next quarter?",
    "What should we do about the overdue customers?",
    "Suggest ways to improve collections.",
    # English — compare / trend
    "Compare this month's sales with the same days last month.",
    "Show me the month-on-month sales trend for this FY.",
    "How do FY 2026-27 sales compare against FY 2025-26?",
    # English — breakdown
    "Which customers did we lose this year?",
    "Break down the sales change by product group.",
    # Hindi (Devanagari)
    "पिछले साल के मुकाबले सेल्स क्यों कम हुई?",
    "कलेक्शन कैसे बढ़ाएं?",
    "किन ग्राहकों का कारोबार घट गया?",
    # Hinglish (Roman)
    "Sales kam kyun hui aur kaise badhayen?",
    "Pichle saal ke muqable is saal ka business kaisa raha?",
    "Collection improve karne ke liye kya karna chahiye?",
    "Kaun se customer chhut gaye is saal?",
]

# Plain lookups. These must NOT get the analysis budget or the method
# note — a single-figure question answered through a four-step analysis
# method is slower, more expensive, and more verbose than the owner asked
# for.
LOOKUP_QUESTIONS = [
    "What were our total sales in FY 2025-26?",
    "How many sales invoices did we raise in November 2026?",
    "FY 2025-26 mein hamari total sales kitni thi?",
    "Show me sales year-wise.",
    "Open the outstanding page.",
    "Hamara sabse bada single invoice kitne ka tha?",
    "What is our total outstanding right now?",
    "GST kitna bhara hai is saal?",
]


@pytest.mark.parametrize("question", ANALYSIS_QUESTIONS)
def test_analysis_questions_are_classified_as_analysis(question: str) -> None:
    is_analysis, signals = classify_analysis_question(question)
    assert is_analysis, f"not classified as analysis: {question!r}"
    assert signals, "an analysis classification must name at least one signal"


@pytest.mark.parametrize("question", LOOKUP_QUESTIONS)
def test_plain_lookups_are_not_classified_as_analysis(question: str) -> None:
    assert not is_analysis_question(question), f"wrongly classified as analysis: {question!r}"


def test_classifier_is_deterministic() -> None:
    """The same question must always classify the same way — the property
    that makes the budget decision testable and the cost predictable."""
    question = "Why did sales drop and how can we fix it?"
    first = classify_analysis_question(question)
    for _ in range(5):
        assert classify_analysis_question(question) == first


def test_classifier_does_not_fire_on_substrings() -> None:
    """Whole-word matching, not substring. 'however' contains 'how' and
    'shown' contains 'how'; neither makes a question an analysis."""
    assert not is_analysis_question("However the total sales figure is what I want.")
    assert not is_analysis_question("Total sales shown for FY 2025-26.")


def test_empty_message_is_not_analysis() -> None:
    assert not is_analysis_question("")
    assert not is_analysis_question("   ")


# ---------------------------------------------------------------------------
# Part 2 — the tool-call budget, and that it applies ONLY to analysis
# ---------------------------------------------------------------------------

def _config(**overrides) -> LlmConfig:
    base = {
        "api_key": "test-key",
        "model": "claude-sonnet-5",
        "max_tokens": 2500,
        "max_tool_calls": 12,
        "timeout_seconds": 30.0,
        "max_retries": 2,
    }
    base.update(overrides)
    return LlmConfig(**base)


def test_for_analysis_widens_the_budget_and_leaves_the_original_alone() -> None:
    config = _config()
    widened = config.for_analysis()
    assert widened.max_tool_calls == config.analysis_max_tool_calls
    assert widened.max_tool_calls > config.max_tool_calls
    assert widened.max_tokens == ANALYSIS_MAX_TOKENS
    # The frozen original must be untouched — one analysis turn must never
    # widen a later lookup turn's budget.
    assert config.max_tool_calls == 12
    assert config.max_tokens == 2500


def test_for_analysis_never_narrows_an_already_larger_budget() -> None:
    """An operator who raised AI_CHAT_MAX_TOOL_CALLS above the analysis
    default must not have it silently reduced on an analysis turn."""
    config = _config(max_tool_calls=40, max_tokens=8000)
    widened = config.for_analysis()
    assert widened.max_tool_calls == 40
    assert widened.max_tokens == 8000


def test_analysis_deadline_has_a_real_value() -> None:
    config = _config()
    assert config.analysis_deadline_seconds > 0


# ---------------------------------------------------------------------------
# Part 2 — the wall-clock deadline actually stops the loop
# ---------------------------------------------------------------------------

class _FakeBlock:
    def __init__(self, **kwargs):
        for key, value in kwargs.items():
            setattr(self, key, value)


class _FakeResponse:
    """Shaped like the Anthropic SDK's Message for the fields run_chat
    reads, and nothing else."""

    def __init__(self, content, stop_reason):
        self.content = content
        self.stop_reason = stop_reason
        self.usage = _FakeBlock(input_tokens=10, output_tokens=5)


class _AlwaysToolCallingClient:
    """Asks for a tool on every single turn, forever. Without a stop
    condition run_chat would only ever end at the tool-call budget — so
    this is what proves the deadline, rather than the budget, is what
    ended a turn."""

    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        return _FakeResponse(
            [_FakeBlock(type="tool_use", name="slow_tool", input={"n": self.calls}, id=f"tu_{self.calls}")],
            stop_reason="tool_use",
        )


def test_analysis_deadline_ends_the_loop_before_the_tool_budget_does() -> None:
    import time

    from agent_core.llm.client import run_chat

    def slow_tool(args, role, username=""):
        # Each call costs real wall-clock time but no API call.
        time.sleep(0.05)
        return {"status": "success", "n": args.get("n")}

    client = _AlwaysToolCallingClient()
    # A budget far larger than the number of 50ms tool calls that fit in
    # the 0.3s deadline, so only the deadline can be what stops it.
    config = _config(max_tool_calls=500)
    result = run_chat(
        message="why did sales drop",
        system_prompt="test",
        role="md",
        tool_schemas=[{"name": "slow_tool", "description": "", "input_schema": {"type": "object", "properties": {}}}],
        tool_executors={"slow_tool": slow_tool},
        is_tool_allowed=lambda name, role: True,
        config=config,
        anthropic_client=client,
        deadline_seconds=0.3,
    )

    assert result.status == "limited"
    assert "longer than the time allowed" in result.answer
    # It stopped well short of the tool budget, i.e. on time not on calls.
    assert len(result.tool_calls) < 500
    assert result.duration_ms >= 300


def test_no_deadline_means_no_deadline_check_at_all() -> None:
    """A lookup turn passes deadline_seconds=None and must behave exactly
    as it did before this existed — stopped by the tool budget alone."""
    from agent_core.llm.client import run_chat

    client = _AlwaysToolCallingClient()
    result = run_chat(
        message="what were our sales",
        system_prompt="test",
        role="md",
        tool_schemas=[{"name": "fast_tool", "description": "", "input_schema": {"type": "object", "properties": {}}}],
        tool_executors={"fast_tool": lambda args, role, username="": {"status": "success", "n": args.get("n")}},
        is_tool_allowed=lambda name, role: True,
        config=_config(max_tool_calls=3),
        anthropic_client=client,
        deadline_seconds=None,
    )
    assert result.status == "limited"
    assert "maximum number of lookups" in result.answer


# ---------------------------------------------------------------------------
# Part 2 — the prompt section is added for analysis and only for analysis
# ---------------------------------------------------------------------------

def test_analysis_note_is_appended_only_for_an_analysis_turn() -> None:
    lookup = build_system_prompt("md", is_analysis=False)
    analysis = build_system_prompt("md", is_analysis=True)
    assert ANALYSIS_MODE_NOTE not in lookup
    assert ANALYSIS_MODE_NOTE in analysis
    # The analysis note is strictly ADDITIVE: every section the lookup
    # prompt carried must still be in the analysis prompt. Checked by
    # removing the inserted note and comparing the remainder, rather than
    # by a length comparison (which a note that REPLACED a section would
    # also pass).
    assert analysis.replace(ANALYSIS_MODE_NOTE, "") == lookup


def test_analysis_note_is_withheld_from_a_role_without_the_sql_tool() -> None:
    """The method is written in terms of queries. A role that cannot run
    one must not be handed it."""
    assert "run_analytics_sql" not in _tools_for("desk1")
    assert ANALYSIS_MODE_NOTE not in build_system_prompt("desk1", is_analysis=True)


def test_analysis_note_states_the_cohort_traps() -> None:
    """The two SQL traps that silently produce a WRONG lost-customer
    answer on this exact data. Pinned because a prompt edit that dropped
    them would reintroduce a confidently wrong answer, not an error."""
    assert "NOT EXISTS" in ANALYSIS_MODE_NOTE
    assert "NOT IN" in ANALYSIS_MODE_NOTE
    assert "canonical_customer_id" in ANALYSIS_MODE_NOTE
    assert "customer_name" in ANALYSIS_MODE_NOTE


def test_analysis_note_requires_like_for_like_periods_and_suggestion_labelling() -> None:
    lowered = ANALYSIS_MODE_NOTE.lower()
    assert "like-for-like" in lowered
    assert "incomplete" in lowered  # the part-year-vs-full-year warning
    assert "suggestion" in lowered


def _tools_for(role: str) -> set[str]:
    from agent_core.llm.tools import is_tool_allowed

    return {name for name in ALLOWED_TOOL_NAMES if is_tool_allowed(name, role)}


# ---------------------------------------------------------------------------
# Part 3 — chart spec validation
# ---------------------------------------------------------------------------

def _spec(**overrides):
    base = {
        "chart_type": "bar",
        "title": "Sales by month, FY 2026-27",
        "unit": "rupees",
        "labels": ["2026-04", "2026-05", "2026-06"],
        "values": [1000000.0, 1250000.5, 980000.0],
    }
    base.update(overrides)
    return base


def test_a_well_formed_spec_validates_and_is_returned_canonically() -> None:
    spec = validate_chart_spec(_spec(source="v_sales_vouchers, FY 2026-27, by month"))
    assert spec["chart_type"] == "bar"
    assert spec["values"] == [1000000.0, 1250000.5, 980000.0]
    assert spec["source"] == "v_sales_vouchers, FY 2026-27, by month"


def test_unknown_keys_are_dropped_not_passed_through() -> None:
    """Strict by construction: a field nobody validated must never reach
    the browser, the same frozenset-equality rule ui_action follows."""
    spec = validate_chart_spec(_spec(file_path="/etc/passwd", onclick="alert(1)"))
    assert set(spec) == {"chart_type", "title", "unit", "labels", "values"}


@pytest.mark.parametrize(
    "overrides",
    [
        {"chart_type": "scatter"},            # not in the closed set
        {"chart_type": "<script>"},
        {"unit": "rupees per kg"},            # not in the closed set
        {"title": ""},
        {"title": "   "},
        {"title": "x" * 200},
        {"labels": ["a", "b"], "values": [1]},  # length mismatch
        {"labels": [], "values": []},
        {"values": ["1000000"]},              # a string, not a number
        {"values": [True, 2.0, 3.0]},         # bool is not a figure
        {"values": [float("nan"), 2.0, 3.0]},
        {"values": [float("inf"), 2.0, 3.0]},
        {"labels": [None, "b", "c"]},
        {"labels": ["x" * 100, "b", "c"]},
    ],
)
def test_malformed_specs_are_refused(overrides) -> None:
    with pytest.raises(ChartSpecError):
        validate_chart_spec(_spec(**overrides))


def test_non_dict_candidates_are_refused() -> None:
    for candidate in (None, "bar", 42, ["bar"]):
        with pytest.raises(ChartSpecError):
            validate_chart_spec(candidate)
        assert not is_valid_chart_spec(candidate)


def test_point_limits_are_enforced_per_chart_type() -> None:
    too_many = _spec(labels=[f"L{i}" for i in range(MAX_POINTS + 1)], values=[float(i) for i in range(MAX_POINTS + 1)])
    with pytest.raises(ChartSpecError):
        validate_chart_spec(too_many)

    at_limit = _spec(labels=[f"L{i}" for i in range(MAX_POINTS)], values=[float(i) for i in range(MAX_POINTS)])
    assert len(validate_chart_spec(at_limit)["labels"]) == MAX_POINTS

    # A pie is held to a tighter limit than a bar at the same count.
    pie_over = _spec(
        chart_type="pie",
        labels=[f"L{i}" for i in range(MAX_PIE_POINTS + 1)],
        values=[float(i + 1) for i in range(MAX_PIE_POINTS + 1)],
    )
    with pytest.raises(ChartSpecError):
        validate_chart_spec(pie_over)


def test_pie_geometry_rules() -> None:
    with pytest.raises(ChartSpecError):
        validate_chart_spec(_spec(chart_type="pie", labels=["a", "b"], values=[-1.0, 5.0]))
    with pytest.raises(ChartSpecError):
        validate_chart_spec(_spec(chart_type="pie", labels=["a", "b"], values=[0.0, 0.0]))
    assert validate_chart_spec(_spec(chart_type="pie", labels=["a", "b"], values=[1.0, 2.0]))


def test_newlines_in_text_fields_are_collapsed() -> None:
    """A title is rendered into a single-line text node; a newline there
    is a layout break, not content."""
    spec = validate_chart_spec(_spec(title="Sales\n\nby   month"))
    assert spec["title"] == "Sales by month"


def test_chart_values_are_never_recomputed() -> None:
    """The whole safety argument for letting the model compose a chart is
    that this module does no arithmetic. A value in is the value out,
    to the paisa."""
    exact = [1234567.89, 0.01, 99999999.99]
    spec = validate_chart_spec(_spec(labels=["a", "b", "c"], values=exact))
    assert spec["values"] == exact


# ---------------------------------------------------------------------------
# Part 3 — the render_chart tool
# ---------------------------------------------------------------------------

def test_render_chart_tool_is_registered_in_all_three_places() -> None:
    from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS

    assert "render_chart" in ALLOWED_TOOL_NAMES
    assert "render_chart" in AGENT_CORE_TOOL_EXECUTORS
    assert any(schema["name"] == "render_chart" for schema in TOOL_SCHEMAS)


def test_render_chart_schema_enums_match_the_validator() -> None:
    """The schema tells the model what to send; charts.py decides what is
    accepted. A drift between them means the model is told to send
    something that is then refused."""
    schema = next(s for s in TOOL_SCHEMAS if s["name"] == "render_chart")
    properties = schema["input_schema"]["properties"]
    assert set(properties["chart_type"]["enum"]) == set(CHART_TYPES)
    assert set(properties["unit"]["enum"]) == set(CHART_UNITS)
    assert set(schema["input_schema"]["required"]) == {"chart_type", "title", "unit", "labels", "values"}


def test_render_chart_attaches_the_spec_and_tells_claude_nothing_numeric() -> None:
    result = tool_render_chart(_spec(), role="md")
    assert result["status"] == "success"
    assert result["_chart_spec"]["chart_type"] == "bar"
    # The model must not re-read its own figures out of the tool result —
    # that is how a number gets "remembered" instead of sourced.
    for value in ("1000000", "1250000", "980000"):
        assert value not in result["message"]


def test_render_chart_refuses_a_bad_spec_with_a_fixable_message() -> None:
    result = tool_render_chart(_spec(chart_type="scatter"), role="md")
    assert result["status"] == "error"
    assert "_chart_spec" not in result
    assert "call again" in result["message"].lower()


def test_render_chart_is_read_only_and_not_write_capable() -> None:
    from agent_core.llm.tools import WRITE_CAPABLE_TOOL_NAMES, tool_schemas_for_channel

    assert "render_chart" not in WRITE_CAPABLE_TOOL_NAMES
    # So it is available on a voice turn too — a spoken question's answer
    # shows the same chart on screen as a typed one.
    assert any(s["name"] == "render_chart" for s in tool_schemas_for_channel("voice"))


# ---------------------------------------------------------------------------
# Part 3 — the chart's whole path through run_chat()
# ---------------------------------------------------------------------------

class _ChartThenAnswerClient:
    """Turn 1: call render_chart. Turn 2: give the final text answer."""

    def __init__(self, chart_args):
        self._chart_args = chart_args
        self.turn = 0
        self.messages = self
        self.sent_tool_results: list = []

    def create(self, **kwargs):
        self.turn += 1
        if self.turn == 1:
            return _FakeResponse(
                [_FakeBlock(type="tool_use", name="render_chart", input=self._chart_args, id="tu_1")],
                stop_reason="tool_use",
            )
        # Capture what was actually sent back to the model on turn 2, so
        # the test can assert the spec was POPPED and never echoed.
        self.sent_tool_results = list(kwargs.get("messages") or [])
        return _FakeResponse([_FakeBlock(type="text", text="Sales rose 8.3% like-for-like.")], stop_reason="end_turn")


def _run_chart_turn(chart_args, masking_session=None):
    from agent_core.llm.client import run_chat
    from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_SCHEMAS

    client = _ChartThenAnswerClient(chart_args)
    result = run_chat(
        message="show me the monthly sales trend",
        system_prompt="test",
        role="md",
        tool_schemas=TOOL_SCHEMAS,
        tool_executors=dict(AGENT_CORE_TOOL_EXECUTORS),
        is_tool_allowed=lambda name, role: True,
        config=_config(),
        anthropic_client=client,
        masking_session=masking_session,
    )
    return result, client


def test_a_valid_chart_reaches_the_chat_result_and_the_response_dict() -> None:
    result, _ = _run_chart_turn(_spec(source="v_sales_vouchers, by month"))
    assert len(result.charts) == 1
    assert result.charts[0]["chart_type"] == "bar"
    assert result.charts[0]["values"] == [1000000.0, 1250000.5, 980000.0]
    # And it is carried on the dict the API actually returns.
    assert result.to_dict()["charts"] == result.charts


def test_the_chart_spec_is_never_sent_back_to_claude() -> None:
    """Popped before the tool_result is built, exactly like ui_action —
    so the model cannot re-read its own figures out of its own chart."""
    _, client = _run_chart_turn(_spec())
    serialized = repr(client.sent_tool_results)
    assert "_chart_spec" not in serialized
    assert "1250000.5" not in serialized


def test_an_invalid_chart_is_dropped_and_the_turn_still_answers() -> None:
    """The second gate in client.py. A malformed spec must cost the chart,
    never the answer."""
    result, _ = _run_chart_turn(_spec(chart_type="scatter"))
    assert result.charts == []
    assert result.status == "ok"
    assert "Sales rose 8.3%" in result.answer


# ---------------------------------------------------------------------------
# Part 3 — masking: Claude sees tokens, the user sees real names
# ---------------------------------------------------------------------------

class _FakeMaskingSession:
    """Only the one method unmask_chart_spec() uses. Deliberately not the
    real MaskingSession: this test is about the chart boundary, not about
    masking's own (separately tested) detection logic."""

    def __init__(self, mapping: dict[str, str]):
        self._mapping = mapping

    def unmask_text(self, text: str | None) -> str | None:
        if text is None:
            return None
        for token, real in self._mapping.items():
            text = text.replace(token, real)
        return text


def test_chart_labels_are_unmasked_for_display() -> None:
    session = _FakeMaskingSession({"CUST_4F2A1B": "HINDALCO INDUSTRIES LTD.", "CUST_99": "BEML LTD - KGF"})
    spec = validate_chart_spec(
        _spec(
            chart_type="bar",
            title="Top customers",
            labels=["CUST_4F2A1B", "CUST_99", "Other"],
            values=[5124626.0, 546159.0, 100.0],
            source="v_sales_vouchers for CUST_4F2A1B and others",
        )
    )
    unmasked = unmask_chart_spec(spec, session)
    assert unmasked["labels"] == ["HINDALCO INDUSTRIES LTD.", "BEML LTD - KGF", "Other"]
    assert "CUST_" not in unmasked["source"]
    # Figures are never masked and so are never touched on the way back.
    assert unmasked["values"] == spec["values"]


def test_unmasking_with_no_session_is_a_no_op() -> None:
    spec = validate_chart_spec(_spec())
    assert unmask_chart_spec(spec, None) == spec


# ---------------------------------------------------------------------------
# Part 1 — the voice answer split (full DISPLAY, short SPEECH)
# ---------------------------------------------------------------------------

def test_voice_note_no_longer_truncates_the_displayed_answer() -> None:
    """THE VOICE BUG, second half. The original note told Claude to keep
    THE WHOLE ANSWER to 2-3 sentences with no tables — which shortened
    the half the user is looking at, not just the half being read aloud.
    These assertions pin the corrected contract."""
    note = VOICE_CHANNEL_NOTE
    assert "Do not shorten the answer itself" in note
    assert "Only the SPOKEN half is short" in note
    # The DISPLAY half must be explicitly allowed the things a full
    # analyst answer needs.
    assert "Markdown tables and bullet lists are fine here" in note


def test_voice_note_asks_for_a_short_spoken_summary_in_indian_number_words() -> None:
    note = VOICE_CHANNEL_NOTE
    assert "2 to 4 sentences" in note
    assert "INDIAN NUMBER WORDS" in note
    assert "crore" in note and "lakh" in note
    assert "Never read a table aloud" in note


def test_voice_display_speech_parsing_survives_a_multi_line_display() -> None:
    """DISPLAY now legitimately contains newlines, a markdown table, and
    pipes. parse_voice_response() must still split on the SPEECH marker
    and must never leak the markers into either half."""
    raw = (
        "DISPLAY: Sales are up 8.3% like-for-like.\n\n"
        "| Period | Sales |\n"
        "|---|---|\n"
        "| Apr-9 Dec 2025 | Rs 7,97,81,222 |\n"
        "| Apr-9 Dec 2026 | Rs 8,63,91,585 |\n\n"
        "How calculated: v_sales_vouchers, Tally data up to 9 Dec 2026\n"
        "SPEECH: Sales actually went up, not down. Lagbhag 8.64 crore versus 7.98 crore. Baaki detail screen par hai."
    )
    display, speech = parse_voice_response(raw)
    assert display.startswith("Sales are up 8.3%")
    assert "| Period | Sales |" in display
    assert "How calculated:" in display
    assert "DISPLAY:" not in display and "SPEECH:" not in display
    assert speech is not None
    assert "crore" in speech
    assert "|" not in speech
    # The spoken half must genuinely be the shorter one.
    assert len(speech) < len(display)


def test_english_voice_turn_keeps_claudes_speech_half() -> None:
    """Regression guard for the change in _finalize_voice_speech(). The
    old behaviour discarded SPEECH on an English turn and spoke
    display_text, which — now that DISPLAY carries the whole answer —
    would read a markdown table and a 'How calculated' line out loud."""
    from agent_core.llm.service import _finalize_voice_speech

    raw = (
        "DISPLAY: Sales are up 8.3%.\n\n| Period | Sales |\n|---|---|\n| 2026 | Rs 8,63,91,585 |\n"
        "How calculated: v_sales_vouchers\n"
        "SPEECH: Sales actually went up by about 8 percent. The full breakdown is on screen."
    )
    display, speech = _finalize_voice_speech(raw, "english", _config())
    assert "| Period | Sales |" in display
    assert speech is not None
    assert "|" not in speech, "the spoken text must not contain the markdown table"
    assert "How calculated" not in speech
    assert "went up by about 8 percent" in speech


# --- Two bugs found in LIVE verification on 2026-12-13, not by a test.
#     Both are pinned here so they cannot come back silently.

def test_markdown_bolded_display_speech_markers_still_parse() -> None:
    """BUG 1. Once DISPLAY carried a long structured answer, Claude began
    writing the marker as part of that formatting — `**DISPLAY:**`. The
    old pattern required a bare `DISPLAY:`, so the whole answer fell
    through the "didn't follow the format" path: the literal text
    `**DISPLAY:**` appeared at the top of the answer the user reads, and
    speech_text became the ENTIRE display answer, table and all.

    Observed verbatim in a real Hinglish turn before the fix."""
    raw = (
        "**DISPLAY:**\n\n**Summary**\nSales is FY badhi hain, ghati nahi.\n\n"
        "| Period | Sales |\n|---|---|\n| 2026 | Rs 8,63,91,585 |\n\n"
        "**SPEECH:**\nसेल्स बढ़ी हैं। लगभग 8.64 करोड़।"
    )
    display, speech = parse_voice_response(raw)
    assert not display.startswith("**DISPLAY:")
    assert "DISPLAY:" not in display and "SPEECH:" not in display
    assert display.startswith("**Summary**")
    assert speech == "सेल्स बढ़ी हैं। लगभग 8.64 करोड़।"


@pytest.mark.parametrize(
    "marker_style",
    ["DISPLAY: {d}\nSPEECH: {s}", "**DISPLAY:** {d}\n**SPEECH:** {s}", "## DISPLAY: {d}\n## SPEECH: {s}"],
)
def test_marker_styles_all_parse_the_same(marker_style: str) -> None:
    raw = marker_style.format(d="The full answer.", s="The short one.")
    display, speech = parse_voice_response(raw)
    assert display == "The full answer."
    assert speech == "The short one."


def test_an_answer_with_no_markers_still_degrades_tolerantly() -> None:
    """The looser pattern must not start claiming prose that merely
    mentions the word."""
    display, speech = parse_voice_response("I will DISPLAY the figures for you.")
    assert display == "I will DISPLAY the figures for you."
    assert speech is None


def test_markdown_is_stripped_from_what_is_spoken() -> None:
    """BUG 2. Even with VOICE_CHANNEL_NOTE saying "Never read a table
    aloud", a real Hinglish turn put the whole month-wise markdown table
    in its SPEECH half — a TTS engine reads that as a stream of pipes and
    digits. The prompt instruction stays; the GUARANTEE is now in code."""
    from agent_core.llm.system_prompt import strip_unspeakable_markup

    spoken = strip_unspeakable_markup(
        "**Month-wise Sales**\n\n| Month | Sales |\n|---|---|\n| Apr | 1,21,29,155 |\n\n"
        "## Summary\nSales **rose** by `8.3%`.\n- First point\n- Second point"
    )
    assert spoken is not None
    assert "|" not in spoken
    assert "**" not in spoken and "`" not in spoken
    assert "#" not in spoken
    # Content is kept — only markup is removed.
    assert "Month-wise Sales" in spoken
    assert "Sales rose by 8.3%." in spoken
    assert "First point" in spoken


def test_stripping_never_returns_nothing() -> None:
    """An answer that was ONLY a table must still speak something —
    silence is worse than an imperfect reading."""
    from agent_core.llm.system_prompt import strip_unspeakable_markup

    table_only = "| Month | Sales |\n|---|---|\n| Apr | 100 |"
    assert strip_unspeakable_markup(table_only) == table_only
    assert strip_unspeakable_markup("") == ""
    assert strip_unspeakable_markup(None) is None


def test_the_spoken_half_of_a_real_turn_carries_no_table() -> None:
    """End to end through _finalize_voice_speech(), the shape the live
    run actually produced."""
    from agent_core.llm.service import _finalize_voice_speech

    raw = (
        "**DISPLAY:**\nSales trend neeche hai.\n\n| Month | Sales |\n|---|---|\n| Apr | 12129155 |\n\n"
        "How calculated: v_sales_vouchers\n"
        "**SPEECH:**\nइस साल का trend ये रहा।\n\n| Month | Sales |\n|---|---|\n| अप्रैल | 1,21,29,155 |"
    )
    display, speech = _finalize_voice_speech(raw, "hinglish", _config())
    assert "| Month | Sales |" in display, "the DISPLAY half keeps its table — that is the point of it"
    assert speech is not None
    assert "|" not in speech, "the SPOKEN half must never carry a markdown table"
    assert "इस साल का trend ये रहा।" in speech


def test_analysis_config_also_widens_the_per_call_timeout() -> None:
    """BUG 2b, same live run: an analysis turn failed with the honest
    ai_timeout result after 141s because the 30s per-call default cannot
    generate a ~4,000-token structured answer. A lookup turn's timeout is
    untouched."""
    from agent_core.llm.config import ANALYSIS_TIMEOUT_SECONDS

    config = _config(timeout_seconds=30.0)
    assert config.for_analysis().timeout_seconds == ANALYSIS_TIMEOUT_SECONDS
    assert config.timeout_seconds == 30.0
    # An operator who already set a longer timeout keeps it.
    assert _config(timeout_seconds=300.0).for_analysis().timeout_seconds == 300.0
    # The whole-turn deadline must leave room for more than one such call.
    assert config.analysis_deadline_seconds > ANALYSIS_TIMEOUT_SECONDS


def test_english_voice_turn_still_rejects_a_devanagari_speech_half() -> None:
    """The safety property the OLD code got by discarding SPEECH outright
    on an English turn ("zero risk of Claude drifting into Devanagari").
    Keeping SPEECH for English would have dropped it, so the script check
    now runs for English too — it just never regenerates, because an
    English turn has never made a second Claude call here.

    Pinned alongside test_english_voice_turn_keeps_claudes_speech_half:
    together they say "use the SPEECH half, unless it drifted script, in
    which case fall back" — and the fallback is the pre-existing one.
    See also tests/test_phase52_voice_2.py's own English-mode test, which
    covers the same branch from the ask_business_question() side."""
    from agent_core.llm.service import _finalize_voice_speech

    raw = "DISPLAY: Outstanding is 175000 rupees.\nSPEECH: आउटस्टैंडिंग है 175000"
    display, speech = _finalize_voice_speech(raw, "english", _config())
    assert display == "Outstanding is 175000 rupees."
    # Fell back to the display text, Indian-grouped — never the drifted
    # Devanagari half.
    assert speech == "Outstanding is 1,75,000 rupees."


def test_voice_turn_without_a_speech_block_still_degrades_safely() -> None:
    """A malformed answer must never crash the turn — the pre-existing
    tolerant fallback (speak the display text) has to stay intact."""
    from agent_core.llm.service import _finalize_voice_speech

    display, speech = _finalize_voice_speech("Just a plain answer with no markers.", "english", _config())
    assert display == "Just a plain answer with no markers."
    assert speech == "Just a plain answer with no markers."


# ---------------------------------------------------------------------------
# Part 3 — the chart note reaches the prompt, with its hard rule intact
# ---------------------------------------------------------------------------

def test_chart_note_is_appended_for_a_role_with_the_tool() -> None:
    assert CHART_NOTE in build_system_prompt("md")
    assert CHART_NOTE not in build_system_prompt("desk1")


def test_chart_note_forbids_inventing_or_adjusting_a_value() -> None:
    lowered = CHART_NOTE.lower()
    assert "must be a figure a tool returned to you in this turn" in lowered
    assert "never compute a value for a chart" in lowered
    assert "never chart a figure your answer text does not also state" in lowered


# ---------------------------------------------------------------------------
# The answer body must survive a chart call (2026-12-14)
# ---------------------------------------------------------------------------
# Found by running the MD's own twenty questions against the real
# pipeline. The only two that produced a chart came back as a correct
# chart plus a bare "How calculated:" line — the entire table and
# explanation were gone.
#
# Cause: run_chat built the answer from the FINAL response's text blocks
# only. That is right for a data tool (text before one is narration,
# written before the figures exist). render_chart is different: it reads
# no data source, so by the time Claude calls it the answer is already
# written, and the real shape is [whole answer + render_chart] then a
# trailer.
#
# _ChartThenAnswerClient above emits NO text on the chart turn, which is
# why it never caught this. These use the shape the real model produces.

class _AnswerWithChartThenTrailerClient:
    """The real-world shape: the full answer and the chart call arrive
    together, then a trailer-only final turn."""

    BODY = (
        "Contribution by month, Jul-Sep 2026:\n\n"
        "| Month | Contribution |\n|---|---|\n"
        "| July | Rs 22,38,068 |\n| August | Rs 17,05,323 |\n| September | Rs 20,89,193 |\n\n"
        "August was the weakest month."
    )
    TRAILER = "How calculated: get_contribution (summary view), Tally data up to 9 December 2026."

    def __init__(self, chart_args):
        self._chart_args = chart_args
        self.turn = 0
        self.messages = self

    def create(self, **kwargs):
        self.turn += 1
        if self.turn == 1:
            return _FakeResponse(
                [
                    _FakeBlock(type="text", text=self.BODY),
                    _FakeBlock(type="tool_use", name="render_chart", input=self._chart_args, id="tu_1"),
                ],
                stop_reason="tool_use",
            )
        return _FakeResponse([_FakeBlock(type="text", text=self.TRAILER)], stop_reason="end_turn")


def _run_with(client):
    from agent_core.llm.client import run_chat
    from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_SCHEMAS

    return run_chat(
        message="compare contribution of July, August and September",
        system_prompt="test",
        role="md",
        tool_schemas=TOOL_SCHEMAS,
        tool_executors=dict(AGENT_CORE_TOOL_EXECUTORS),
        is_tool_allowed=lambda name, role: True,
        config=_config(),
        anthropic_client=client,
    )


def test_the_answer_body_survives_a_chart_call() -> None:
    client = _AnswerWithChartThenTrailerClient(_spec())
    result = _run_with(client)
    assert "August was the weakest month." in result.answer, (
        "the prose written alongside render_chart was dropped — the MD would "
        "see a chart with no explanation"
    )
    assert "| July | Rs 22,38,068 |" in result.answer, "the table was dropped"


def test_the_trailer_is_kept_too_and_comes_last() -> None:
    client = _AnswerWithChartThenTrailerClient(_spec())
    result = _run_with(client)
    assert "How calculated" in result.answer
    assert result.answer.index("August was the weakest month.") < result.answer.index("How calculated"), (
        "the carried body must precede the trailer that followed it"
    )


def test_the_chart_still_reaches_the_result() -> None:
    """The fix must not cost the chart it exists to accompany."""
    result = _run_with(_AnswerWithChartThenTrailerClient(_spec()))
    assert len(result.charts) == 1


class _NarrationThenDataToolClient:
    """A DATA tool call with narration alongside it. That narration must
    NOT be carried: it is written before the figures arrive, so anything
    numeric in it is ungrounded."""

    def __init__(self):
        self.turn = 0
        self.messages = self

    def create(self, **kwargs):
        self.turn += 1
        if self.turn == 1:
            return _FakeResponse(
                [
                    _FakeBlock(type="text", text="Let me check — I think sales were around Rs 90 lakh."),
                    _FakeBlock(type="tool_use", name="run_analytics_sql",
                               input={"sql": "SELECT 1 AS n", "purpose": "t"}, id="tu_1"),
                ],
                stop_reason="tool_use",
            )
        return _FakeResponse([_FakeBlock(type="text", text="Sales were Rs 86,39,158.")], stop_reason="end_turn")


def test_narration_before_a_data_tool_is_still_discarded() -> None:
    result = _run_with(_NarrationThenDataToolClient())
    assert "Rs 86,39,158" in result.answer
    assert "I think sales were around" not in result.answer, (
        "a guess written before the data arrived must never reach the user"
    )
