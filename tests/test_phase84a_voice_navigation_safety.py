"""Phase 84A — Voice-Driven Navigation, backend safety guard.

The frontend change (next-app/hooks/use-voice-commands.ts) auto-navigates
to the first valid, READ_ONLY ui_action Claude's fallback answer carries.
This is safe only because the two WRITE-capable tools
(control_automation, record_payment_received) structurally never attach a
"ui_action" to their payload at all — confirmed here by static source
inspection, the same convention
tests/test_phase42_claude_reasoning_layer.py's own
test_tools_module_never_imports_raw_data_access_libraries guard already
uses (read the real source, not a behavioral mock), so this guard can
never be fooled by a return-value edge case this test didn't happen to
hit.

Defense in depth, already in place and unchanged by this phase:
agent_core/llm/actions.py's ACTION_RISK_LEVELS marks every one of the 17
action types READ_ONLY; is_valid_ui_action()/isValidUiAction() both
reject any candidate whose risk_level isn't exactly "READ_ONLY". Even if
a future bug attached a WRITE-looking action to one of these two tools'
payload, both the backend and frontend gates would still drop it before
it ever reached the browser's auto-navigation code.
"""
from __future__ import annotations

import inspect
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.llm import tools as llm_tools  # noqa: E402
from agent_core.llm.actions import ACTION_RISK_LEVELS  # noqa: E402


class TestWriteToolsNeverProduceAUiAction(unittest.TestCase):
    def test_control_automation_source_never_mentions_ui_action(self):
        source = inspect.getsource(llm_tools.tool_control_automation)
        self.assertNotIn("ui_action", source)

    def test_record_payment_received_source_never_mentions_ui_action(self):
        from routers.ai_chat import _tool_record_payment_received

        source = inspect.getsource(_tool_record_payment_received)
        self.assertNotIn("ui_action", source)

    def test_record_task_progress_source_never_mentions_ui_action(self):
        # Phase 92 — pure bookkeeping (agent_core/llm/conversation_context.py's
        # TaskProgress), never a navigable page, so it must never attach a
        # ui_action either — same defense-in-depth check as the two real
        # write tools above, even though this one touches no business data.
        source = inspect.getsource(llm_tools.tool_record_task_progress)
        self.assertNotIn("ui_action", source)

    def test_every_known_action_type_is_read_only_defense_in_depth(self):
        # Even if a future tool mistakenly attached a ui_action to a write
        # path, it could only ever be one of these 17 types, and every one
        # is READ_ONLY — the auto-navigation gate (isValidUiAction on the
        # frontend, is_valid_ui_action on the backend) would still reject
        # anything claiming otherwise.
        self.assertTrue(ACTION_RISK_LEVELS)
        for action_type, risk in ACTION_RISK_LEVELS.items():
            with self.subTest(action_type=action_type):
                self.assertEqual(risk, "READ_ONLY")

    def test_the_two_write_tools_are_exactly_the_two_this_codebase_documents(self):
        # Regression guard on the guard itself: if a THIRD write-capable
        # tool is ever added, this test's own coverage above must be
        # extended to it too — this fails loudly instead of silently
        # missing a new write tool.
        write_tools = {name for name, roles in llm_tools.TOOL_ROLE_REQUIREMENTS.items() if name in ("control_automation", "record_payment_received")}
        self.assertEqual(write_tools, {"control_automation", "record_payment_received"})
        all_tools = set(llm_tools.TOOL_ROLE_REQUIREMENTS.keys())
        get_prefixed_or_generate = {n for n in all_tools if n.startswith("get_") or n.startswith("generate_")}
        # Phase 92 — record_task_progress is neither a getter, a PDF
        # generator, nor a business-data write tool: it is pure, self-
        # scoped bookkeeping (agent_core/llm/conversation_context.py's
        # TaskProgress) that never touches business data and, per the new
        # test above, never attaches a ui_action either. Intentionally
        # carved out here rather than silently widening the get_/generate_
        # check — this guard still fails loudly on any OTHER unexplained
        # tool name.
        # MASTER v3 / PermaBot ask-anything (2026-12-06) — three more
        # tools that are neither a getter, a PDF generator, nor a write
        # tool, carved out here the same deliberate way record_task_
        # progress was rather than widening the name check:
        #   query_metric            reads the analytics store (DuckDB,
        #                           opened read_only) and computes a
        #                           metric in code.
        #   run_analytics_sql       runs a model-authored SELECT through
        #                           agent_core/analytics_store/sql_tool.py,
        #                           which refuses every non-SELECT
        #                           statement at DuckDB's own parser and
        #                           opens the database read-only — see
        #                           tests/test_permabot_ask_anything.py::
        #                           TestSqlToolOnlyRunsSelect, which
        #                           proves it for each write statement.
        #   describe_analytics_tables  returns only this app's own data
        #                           dictionary; it reads no business row
        #                           at all.
        #   render_chart            (PermaBot analyst mode, 2026-12-13)
        #                           reads nothing whatsoever. It
        #                           validates a chart spec built from
        #                           figures a data tool already returned
        #                           in this same turn, does no arithmetic
        #                           on them, and touches no store, file
        #                           or business record. It also never
        #                           attaches a ui_action, which is what
        #                           THIS test class is guarding.
        # This guard still fails loudly on any OTHER unexplained name.
        other_documented_non_business_tools = {
            "record_task_progress",
            "query_metric",
            "run_analytics_sql",
            "describe_analytics_tables",
            "render_chart",
        }
        non_read_only_looking = all_tools - get_prefixed_or_generate - write_tools - other_documented_non_business_tools
        self.assertEqual(non_read_only_looking, set(), f"Unexpected tool name(s) that are neither get_/generate_/a documented write tool: {non_read_only_looking} — update this guard if intentional.")


if __name__ == "__main__":
    unittest.main()
