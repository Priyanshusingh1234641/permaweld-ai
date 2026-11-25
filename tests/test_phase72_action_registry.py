"""Phase 72 — PHASE72_ACTION_REGISTRY_TESTS.

Tests agent_core/llm/actions.py (the typed, allowlisted UI action
catalog) directly, and agent_core/llm/client.py's run_chat() loop's own
extraction/validation of a tool's "ui_action" hint — the FIRST and SECOND
of the three independent gates described in actions.py's own docstring
(the third is the frontend's lib/actions/action-registry.ts, covered by
next-app/tests/business-ai-chat-panel.test.tsx).

No real Anthropic API call anywhere in this file — see
tests/_phase72_fakes.py's own docstring.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_core.llm import actions as llm_actions
from agent_core.llm import client as llm_client

from _phase72_fakes import ScriptedFakeClient, config, text_response, tool_use_response


class TestBuildUiAction(unittest.TestCase):
    def test_every_allowed_action_type_builds_successfully_with_its_exact_required_parameters(self):
        for action_type, required_keys in llm_actions.ACTION_PARAM_SCHEMA.items():
            params = {k: "x" for k in required_keys}
            with self.subTest(action_type=action_type):
                result = llm_actions.build_ui_action(action_type, params)
                self.assertIsNotNone(result)
                self.assertEqual(result["type"], action_type)
                self.assertEqual(result["parameters"], params)
                self.assertEqual(result["risk_level"], "READ_ONLY")

    def test_unknown_action_type_returns_none_never_raises(self):
        self.assertIsNone(llm_actions.build_ui_action("DELETE_EVERYTHING", {}))
        self.assertIsNone(llm_actions.build_ui_action("EXECUTE_CODE", {"code": "os.system('rm -rf /')"}))
        self.assertIsNone(llm_actions.build_ui_action("RUN_SQL", {"query": "DROP TABLE customers"}))

    def test_missing_required_parameter_returns_none(self):
        self.assertIsNone(llm_actions.build_ui_action("OPEN_CUSTOMER", {"canonical_customer_id": "x"}))

    def test_extra_unexpected_parameter_returns_none(self):
        self.assertIsNone(
            llm_actions.build_ui_action("OPEN_CUSTOMER", {"canonical_customer_id": "x", "display_name": "y", "file_path": "/etc/passwd"})
        )

    def test_non_dict_parameters_returns_none(self):
        self.assertIsNone(llm_actions.build_ui_action("OPEN_CUSTOMER", "canonical_customer_id=x"))  # type: ignore[arg-type]
        self.assertIsNone(llm_actions.build_ui_action("OPEN_CUSTOMER", None))  # type: ignore[arg-type]

    def test_every_action_type_is_read_only_this_phase_implements_no_write_action(self):
        self.assertEqual(set(llm_actions.ACTION_RISK_LEVELS.values()), {"READ_ONLY"})


class TestIsValidUiAction(unittest.TestCase):
    def test_accepts_every_well_formed_action_type(self):
        for action_type, required_keys in llm_actions.ACTION_PARAM_SCHEMA.items():
            action = {"type": action_type, "parameters": {k: "x" for k in required_keys}, "risk_level": "READ_ONLY"}
            with self.subTest(action_type=action_type):
                self.assertTrue(llm_actions.is_valid_ui_action(action))

    def test_rejects_a_hand_constructed_dict_claiming_an_unknown_type(self):
        self.assertFalse(llm_actions.is_valid_ui_action({"type": "RUN_SHELL_COMMAND", "parameters": {"cmd": "whoami"}}))

    def test_rejects_non_dict_input_of_any_kind(self):
        for bad in (None, "OPEN_CUSTOMER", 42, ["OPEN_CUSTOMER"], True):
            with self.subTest(bad=bad):
                self.assertFalse(llm_actions.is_valid_ui_action(bad))

    def test_rejects_tampered_parameters_extra_key(self):
        action = {"type": "OPEN_QUOTATION", "parameters": {"quote_no": "Q-22", "download_url": "/evil"}, "risk_level": "READ_ONLY"}
        self.assertFalse(llm_actions.is_valid_ui_action(action))

    def test_rejects_tampered_parameters_missing_key(self):
        action = {"type": "OPEN_INVOICE", "parameters": {}, "risk_level": "READ_ONLY"}
        self.assertFalse(llm_actions.is_valid_ui_action(action))


class TestRunChatUiActionExtraction(unittest.TestCase):
    """run_chat() (agent_core/llm/client.py) is the SECOND gate: it must
    (a) strip ui_action out of what Claude actually sees, (b) only forward
    an already-VALID one to the caller, (c) silently drop a malformed one
    without crashing the turn."""

    def test_a_valid_ui_action_is_collected_and_stripped_before_claude_sees_it(self):
        sent_payloads = []

        def executor(args, role, username):
            payload = {"status": "OBSERVED", "some_data": 42, "ui_action": {"type": "OPEN_QUOTATION", "parameters": {"quote_no": "Q-22"}, "risk_level": "READ_ONLY"}}
            sent_payloads.append(payload)
            return payload

        client = ScriptedFakeClient([tool_use_response("get_quotation_by_reference"), text_response("Here it is.")])
        result = llm_client.run_chat(
            message="Q-22?", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_quotation_by_reference": executor},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )

        self.assertEqual(len(result.ui_actions), 1)
        self.assertEqual(result.ui_actions[0]["type"], "OPEN_QUOTATION")

        # The SAME payload dict the executor built had "ui_action" popped
        # before being JSON-encoded into the tool_result Claude receives —
        # confirmed by inspecting the actual second messages.create() call.
        second_call_messages = client.calls[1]["messages"]
        tool_result_content = second_call_messages[-1]["content"][0]["content"]
        self.assertNotIn("ui_action", tool_result_content)
        self.assertIn("some_data", tool_result_content)

    def test_a_malformed_ui_action_is_silently_dropped_never_crashes_the_turn(self):
        def executor(args, role, username):
            return {"status": "OBSERVED", "ui_action": {"type": "RUN_SQL", "parameters": {"query": "DROP TABLE x"}}}

        client = ScriptedFakeClient([tool_use_response("get_quotation_by_reference"), text_response("Here it is.")])
        result = llm_client.run_chat(
            message="Q-22?", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_quotation_by_reference": executor},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )
        self.assertEqual(result.ui_actions, [])
        self.assertEqual(result.status, "ok")

    def test_a_tool_that_returns_no_ui_action_at_all_produces_an_empty_list_not_an_error(self):
        client = ScriptedFakeClient([tool_use_response("get_outstanding_intelligence"), text_response("ok")])
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_outstanding_intelligence": lambda a, r, u: {"status": "OBSERVED"}},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )
        self.assertEqual(result.ui_actions, [])

    def test_multiple_tool_calls_in_one_turn_each_contribute_their_own_ui_action(self):
        def customer_tool(args, role, username):
            return {"status": "OBSERVED", "ui_action": {"type": "OPEN_CUSTOMER", "parameters": {"canonical_customer_id": "c1", "display_name": "ABC"}, "risk_level": "READ_ONLY"}}

        def quote_tool(args, role, username):
            return {"status": "OBSERVED", "ui_action": {"type": "OPEN_QUOTATION", "parameters": {"quote_no": "Q-22"}, "risk_level": "READ_ONLY"}}

        client = ScriptedFakeClient([
            tool_use_response("get_customer_360", tool_id="t1"),
            tool_use_response("get_quotation_by_reference", tool_id="t2"),
            text_response("Both done."),
        ])
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"get_customer_360": customer_tool, "get_quotation_by_reference": quote_tool},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )
        types = sorted(a["type"] for a in result.ui_actions)
        self.assertEqual(types, ["OPEN_CUSTOMER", "OPEN_QUOTATION"])

    def test_ui_actions_is_always_present_even_on_the_limited_status_path(self):
        # Distinct args per call (Phase 91 dedup — see client.py's run_chat()).
        responses = [tool_use_response("t", tool_id=f"id{i}", args={"i": i}) for i in range(10)]
        client = ScriptedFakeClient(responses)
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[],
            tool_executors={"t": lambda a, r, u: {"status": "OBSERVED"}},
            is_tool_allowed=lambda n, r: True, config=config(max_tool_calls=2), anthropic_client=client,
        )
        self.assertEqual(result.status, "limited")
        self.assertEqual(result.ui_actions, [])  # list, never missing/None

    def test_to_dict_always_includes_ui_actions_key(self):
        client = ScriptedFakeClient([text_response("plain answer, no tools")])
        result = llm_client.run_chat(
            message="x", system_prompt="sys", role="md", tool_schemas=[], tool_executors={},
            is_tool_allowed=lambda n, r: True, config=config(), anthropic_client=client,
        )
        self.assertIn("ui_actions", result.to_dict())
        self.assertEqual(result.to_dict()["ui_actions"], [])


if __name__ == "__main__":
    unittest.main()
