"""Phase 72 — shared test doubles for the Action & Orchestration Layer test
suite (test_phase72_action_registry.py / _orchestration.py / _pdf_voice.py /
_security.py / _context.py).

Mirrors tests/test_phase42_claude_reasoning_layer.py's own FakeBlock/
FakeResponse/ScriptedFakeClient exactly (same shapes, same contract) —
factored into one shared module across these 5 files specifically to avoid
duplicating ~60 lines of identical fake-Anthropic-client boilerplate five
times; every other Phase 4x test file keeps its own local copy by
established convention, which remains the right call for a single file,
but not for five files added in the same phase. The REAL Claude API is
never called from anything that imports this module — every response is
scripted locally in the test's own file.

Does not start with `test_` — pytest will never collect this as a test
module on its own.
"""
from __future__ import annotations

from agent_core.llm.config import LlmConfig


class FakeUsage:
    def __init__(self, input_tokens=10, output_tokens=5):
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class FakeBlock:
    def __init__(self, type_, **kw):
        self.type = type_
        for k, v in kw.items():
            setattr(self, k, v)


class FakeResponse:
    def __init__(self, stop_reason, content, usage=(10, 5)):
        self.stop_reason = stop_reason
        self.content = content
        self.usage = FakeUsage(*usage)


def text_response(text: str) -> FakeResponse:
    return FakeResponse("end_turn", [FakeBlock("text", text=text)])


def tool_use_response(tool_name: str, tool_id: str = "t1", args: dict | None = None) -> FakeResponse:
    return FakeResponse("tool_use", [FakeBlock("tool_use", id=tool_id, name=tool_name, input=args or {})])


def multi_tool_use_response(calls: list[tuple[str, str, dict]]) -> FakeResponse:
    """calls: list of (tool_name, tool_id, args) — multiple tool_use blocks
    in a single turn, for testing that one Claude turn can request more
    than one tool call at once (still bounded by the same tool_call_budget)."""
    return FakeResponse("tool_use", [FakeBlock("tool_use", id=tid, name=name, input=args) for name, tid, args in calls])


class ScriptedFakeClient:
    """Returns each response in `responses` in order, one per
    messages.create() call; raises if the script runs out. Identical
    contract to test_phase42_claude_reasoning_layer.py's own version."""

    def __init__(self, responses: list):
        self._responses = list(responses)
        self.calls: list[dict] = []

    class _Messages:
        def __init__(self, outer):
            self._outer = outer

        def create(self, **kwargs):
            self._outer.calls.append(kwargs)
            if not self._outer._responses:
                raise AssertionError("ScriptedFakeClient ran out of scripted responses")
            item = self._outer._responses.pop(0)
            if isinstance(item, Exception):
                raise item
            return item

    @property
    def messages(self):
        return self._Messages(self)


def config(**overrides) -> LlmConfig:
    base = dict(api_key="fake-key", model="claude-sonnet-5", max_tokens=1000, max_tool_calls=6, timeout_seconds=5.0, max_retries=1)
    base.update(overrides)
    return LlmConfig(**base)
