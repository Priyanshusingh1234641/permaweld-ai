"""PermaBot upgrade, Phase 1 — hermetic tests (2026-12-14).

Covers the three things Phase 1 asks for:
  1. every answer shows source + "data up to <date>"  (provenance.py)
  2. 👍/👎 stored, wrong answers become eval candidates (eval_candidates.py)
  3. Customer 360                                      (customer_overview.py)

Plus the permissions contract for the new tool.

HERMETIC: no network, no Claude call, no live service, no analytics-store
read, and no write outside a per-test temporary directory. The Customer
360 tests drive `build_customer_overview` with a fake query runner, so
they assert the SHAPE and the SAFETY properties without depending on
today's real figures — a test that asserted "HINDALCO's lifetime sales
are ₹1.59 crore" would go stale on the next Tally sync, which is exactly
the problem reference/eval/questions.yaml was built to avoid.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_core.llm import provenance as prov
from agent_core.llm.eval_candidates import (
    ACCEPTED,
    DISMISSED,
    PENDING_REVIEW,
    EvalCandidateStore,
    make_candidate_id,
    should_become_candidate,
)


# ---------------------------------------------------------------------------
# 1. Provenance — source + "data up to <date>"
# ---------------------------------------------------------------------------
class TestProvenanceDateHandling(unittest.TestCase):
    def test_a_real_iso_date_is_accepted(self):
        self.assertEqual(prov.extract_as_of({"tally_data_as_of": "2026-11-25"}), "2026-11-25")

    def test_a_date_on_data_freshness_is_found(self):
        self.assertEqual(prov.extract_as_of({"data_freshness": {"data_as_of": "2025-07-23"}}), "2025-07-23")

    def test_a_non_iso_date_is_refused_rather_than_reformatted(self):
        """"03/04/2026" could be 3 April or 4 March. This module refuses
        to decide, which means reporting no date — never guessing one."""
        for value in ("03/04/2026", "23 July 2025", "2026-7-3", "", None, 20261125):
            self.assertIsNone(prov.extract_as_of({"tally_data_as_of": value}), value)

    def test_an_impossible_calendar_date_is_refused(self):
        """A well-formed string is not necessarily a real date."""
        self.assertIsNone(prov.extract_as_of({"data_as_of": "2026-02-31"}))

    def test_an_unrelated_business_date_is_never_picked_up(self):
        """A bill's due_date or a voucher's own date must never be
        reported as "data up to" — the search is deliberately not a deep
        recursive scan for anything date-shaped."""
        payload = {"rows": [{"due_date": "2026-01-01", "date": "2026-02-02"}], "voucher_date": "2026-03-03"}
        self.assertIsNone(prov.extract_as_of(payload))


class TestProvenanceBlock(unittest.TestCase):
    def test_no_tool_call_means_no_provenance_claim(self):
        """A greeting has no data behind it, so it carries no source."""
        self.assertIsNone(prov.build_provenance([]))

    def test_one_tally_tool_reports_its_source_and_date(self):
        block = prov.build_provenance([
            {"tool_name": "get_sales_intelligence", "source": prov.TALLY_STORE, "data_as_of": "2026-11-25"},
        ])
        self.assertEqual(block["data_as_of"], "2026-11-25")
        self.assertFalse(block["as_of_conflict"])
        self.assertEqual(block["tool_count"], 1)
        self.assertEqual([s["source"] for s in block["sources"]], [prov.TALLY_STORE])
        self.assertEqual(block["sources"][0]["label"], prov.SOURCE_LABELS[prov.TALLY_STORE])

    def test_two_calls_to_the_same_source_are_grouped_once(self):
        block = prov.build_provenance([
            {"tool_name": "query_metric", "source": prov.ANALYTICS_STORE, "data_as_of": "2026-11-25"},
            {"tool_name": "run_sql", "source": prov.ANALYTICS_STORE, "data_as_of": "2026-11-25"},
        ])
        self.assertEqual(len(block["sources"]), 1)
        self.assertEqual(sorted(block["sources"][0]["tools"]), ["query_metric", "run_sql"])
        self.assertEqual(block["tool_count"], 2)

    def test_disagreeing_sources_report_the_EARLIEST_date_and_flag_it(self):
        """The whole reason data_as_of is not just max(). An answer is only
        as current as its oldest input; taking the newest date would
        overstate how current the older half is."""
        block = prov.build_provenance([
            {"tool_name": "get_sales_intelligence", "source": prov.TALLY_STORE, "data_as_of": "2025-07-23"},
            {"tool_name": "get_inventory_intelligence", "source": prov.LIVE_EXCEL, "data_as_of": "2026-12-14"},
        ])
        self.assertEqual(block["data_as_of"], "2025-07-23")
        self.assertTrue(block["as_of_conflict"])
        # Both sources keep their OWN date so the UI can show the breakdown.
        dates = {s["source"]: s["data_as_of"] for s in block["sources"]}
        self.assertEqual(dates[prov.TALLY_STORE], "2025-07-23")
        self.assertEqual(dates[prov.LIVE_EXCEL], "2026-12-14")

    def test_a_turn_with_no_date_anywhere_reports_none_not_today(self):
        with patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value=None):
            block = prov.build_provenance([
                {"tool_name": "get_preferences", "source": prov.APP_STORE, "data_as_of": None},
            ])
        self.assertIsNone(block["data_as_of"])
        self.assertFalse(block["as_of_conflict"])

    def test_a_tally_tool_with_no_date_falls_back_to_the_real_latest_voucher(self):
        with patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value="2026-11-25"):
            block = prov.build_provenance([
                {"tool_name": "get_tally_intelligence", "source": prov.TALLY_STORE, "data_as_of": None},
            ])
        self.assertEqual(block["data_as_of"], "2026-11-25")

    def test_the_fallback_is_never_applied_to_a_non_tally_source(self):
        """An app-store or Excel source's currency is not knowable from
        the Tally voucher date, so it is left unstated rather than
        borrowed."""
        with patch("agent_core.tally_history.data_as_of.get_tally_data_as_of_date", return_value="2026-11-25"):
            block = prov.build_provenance([
                {"tool_name": "get_quotation_by_reference", "source": prov.APP_STORE, "data_as_of": None},
            ])
        self.assertIsNone(block["sources"][0]["data_as_of"])
        self.assertIsNone(block["data_as_of"])

    def test_an_unmapped_tool_is_honest_rather_than_assumed_to_be_tally(self):
        self.assertEqual(prov.source_for_tool("some_future_tool"), prov.UNKNOWN_SOURCE)
        block = prov.build_provenance([prov.collect_signal("some_future_tool", {})])
        self.assertEqual(block["sources"][0]["source"], prov.UNKNOWN_SOURCE)

    def test_collect_signal_does_not_mutate_the_payload(self):
        """Unlike ui_action/_chart_spec, provenance POPS NOTHING — adding
        it must not change what the model is then sent."""
        payload = {"tally_data_as_of": "2026-11-25", "rows": [1, 2, 3]}
        before = dict(payload)
        prov.collect_signal("get_sales_intelligence", payload)
        self.assertEqual(payload, before)

    def test_every_mapped_tool_source_is_a_known_source(self):
        for tool_name, source in prov.TOOL_SOURCES.items():
            self.assertIn(source, prov.VALID_SOURCES, tool_name)
            self.assertIn(source, prov.SOURCE_LABELS, tool_name)

    def test_every_mapped_tool_is_a_real_allowlisted_tool(self):
        """A provenance entry for a tool that does not exist is dead
        weight that will quietly rot."""
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS

        unknown = sorted(set(prov.TOOL_SOURCES) - set(TOOL_ROLE_REQUIREMENTS))
        self.assertEqual(unknown, [], f"provenance names tools that are not in the allowlist: {unknown}")

    def test_a_tool_that_reads_no_data_contributes_no_source(self):
        """render_chart only restates figures another tool returned, so
        listing it would add a meaningless "source not declared" row."""
        self.assertEqual(prov.collect_signal("render_chart", {}), {})
        self.assertIsNone(prov.build_provenance([prov.collect_signal("render_chart", {})]))


class TestCostBasisFooter(unittest.TestCase):
    """Owner requirement, 2026-12-15: the SAME footer on every answer —
    "estimate — cost from Tally average cost as of <date>" whenever a cost
    was used, next to "data up to <last voucher date>".

    Computed, not prompted, for the same reason the date is: "every
    answer" is a guarantee and a model complies most of the time. These
    tests hold the computed half.
    """

    def _contribution_payload(self, label="estimate — cost from Tally average cost as of 13 Dec 2026", as_of="2026-12-13"):
        return {"coverage": {"cost_basis_label": label, "cost_as_of": as_of}}

    def test_the_sentence_is_read_verbatim_from_the_payload(self):
        found = prov.extract_cost_basis(self._contribution_payload())
        self.assertEqual(found["label"], "estimate — cost from Tally average cost as of 13 Dec 2026")
        self.assertEqual(found["as_of"], "2026-12-13")

    def test_a_payload_with_no_cost_basis_contributes_no_footer(self):
        self.assertIsNone(prov.extract_cost_basis({"coverage": {}}))
        self.assertIsNone(prov.extract_cost_basis({"rows": [1, 2, 3]}))
        self.assertIsNone(prov.extract_cost_basis(None))

    def test_an_empty_label_is_treated_as_absent_not_shown_blank(self):
        self.assertIsNone(prov.extract_cost_basis(self._contribution_payload(label="   ")))
        self.assertIsNone(prov.extract_cost_basis(self._contribution_payload(label=None)))

    def test_a_bad_sync_date_still_carries_the_sentence_without_a_date(self):
        """config.tally_cost_as_of_note() already says "(sync date
        unavailable)" in its own words for this case. The sentence is what
        must survive; the ISO field is dropped rather than guessed."""
        found = prov.extract_cost_basis(self._contribution_payload(as_of="last Tuesday"))
        self.assertIn("estimate", found["label"])
        self.assertIsNone(found["as_of"])

    def test_the_turn_block_carries_it_when_a_cost_was_used(self):
        block = prov.build_provenance([
            prov.collect_signal("get_contribution", {
                "tally_data_as_of": "2026-12-09",
                "coverage": {"cost_basis_label": "estimate — cost from Tally average cost as of 13 Dec 2026",
                             "cost_as_of": "2026-12-13"},
            }),
        ])
        self.assertEqual(block["data_as_of"], "2026-12-09")
        self.assertEqual(block["cost_basis"]["as_of"], "2026-12-13")
        self.assertIn("Tally average cost", block["cost_basis"]["label"])

    def test_a_turn_that_used_no_cost_carries_no_cost_footer(self):
        block = prov.build_provenance([
            prov.collect_signal("query_metric", {"tally_data_as_of": "2026-12-09"}),
        ])
        self.assertIsNone(block["cost_basis"])

    def test_the_sync_date_is_never_collapsed_into_the_voucher_date(self):
        """Two different dates that must stay separate: the stock
        valuation is current to one date, the vouchers to another."""
        block = prov.build_provenance([
            prov.collect_signal("get_contribution", {
                "tally_data_as_of": "2026-12-09",
                "coverage": {"cost_basis_label": "estimate — cost from Tally average cost as of 13 Dec 2026",
                             "cost_as_of": "2026-12-13"},
            }),
        ])
        self.assertNotEqual(block["cost_basis"]["as_of"], block["data_as_of"])

    def test_two_tools_declaring_the_same_basis_show_it_once(self):
        signal = prov.collect_signal("get_contribution", self._contribution_payload())
        block = prov.build_provenance([signal, dict(signal)])
        self.assertIsInstance(block["cost_basis"], dict)

    def test_the_footer_sentence_has_exactly_one_author(self):
        """The label must be the string config.py composes — if these two
        ever drift, the screen and the answer say different things about
        the same figure."""
        from agent_core.contribution.config import tally_cost_as_of_note

        self.assertTrue(tally_cost_as_of_note("2026-12-13").startswith("estimate — cost from Tally average cost as of "))
        self.assertIn("13 Dec 2026", tally_cost_as_of_note("2026-12-13"))

    def test_collect_signal_still_does_not_mutate_the_payload(self):
        payload = self._contribution_payload()
        prov.collect_signal("get_contribution", payload)
        self.assertEqual(payload, self._contribution_payload())


class TestProvenanceValidationGate(unittest.TestCase):
    def _good(self):
        return {
            "sources": [{"source": prov.TALLY_STORE, "label": prov.SOURCE_LABELS[prov.TALLY_STORE], "tools": ["get_sales_intelligence"], "data_as_of": "2026-11-25"}],
            "data_as_of": "2026-11-25",
            "as_of_conflict": False,
            "tool_count": 1,
        }

    def test_a_well_formed_block_passes(self):
        self.assertTrue(prov.is_valid_provenance(self._good()))

    def test_a_forged_label_is_refused(self):
        """The label must be the one this module assigns for that source
        — a payload cannot put arbitrary text in the provenance line."""
        block = self._good()
        block["sources"][0]["label"] = "Audited by a chartered accountant"
        self.assertFalse(prov.is_valid_provenance(block))

    def test_an_unknown_source_value_is_refused(self):
        block = self._good()
        block["sources"][0]["source"] = "definitely_real_source"
        self.assertFalse(prov.is_valid_provenance(block))

    def test_a_malformed_date_is_refused(self):
        block = self._good()
        block["data_as_of"] = "sometime last week"
        self.assertFalse(prov.is_valid_provenance(block))

    def test_an_empty_source_list_is_refused(self):
        block = self._good()
        block["sources"] = []
        self.assertFalse(prov.is_valid_provenance(block))

    def test_non_dict_input_is_refused(self):
        for value in (None, "", [], 7):
            self.assertFalse(prov.is_valid_provenance(value))

    def test_a_block_with_a_well_formed_cost_basis_passes(self):
        block = self._good()
        block["cost_basis"] = {"label": "estimate — cost from Tally average cost as of 13 Dec 2026",
                               "as_of": "2026-12-13"}
        self.assertTrue(prov.is_valid_provenance(block))

    def test_a_blank_or_malformed_cost_basis_is_refused_rather_than_shown(self):
        for bad in ({"label": "", "as_of": None},
                    {"label": "ok", "as_of": "sometime"},
                    {"as_of": "2026-12-13"},
                    "estimate"):
            block = self._good()
            block["cost_basis"] = bad
            self.assertFalse(prov.is_valid_provenance(block), bad)

    def test_no_cost_basis_at_all_is_still_a_valid_block(self):
        block = self._good()
        block["cost_basis"] = None
        self.assertTrue(prov.is_valid_provenance(block))


class TestProvenanceReachesTheResult(unittest.TestCase):
    def test_chat_result_carries_provenance_to_the_frontend(self):
        from agent_core.llm.client import ChatResult

        block = {
            "sources": [{"source": prov.TALLY_STORE, "label": prov.SOURCE_LABELS[prov.TALLY_STORE], "tools": ["query_metric"], "data_as_of": "2026-11-25"}],
            "data_as_of": "2026-11-25",
            "as_of_conflict": False,
            "tool_count": 1,
        }
        result = ChatResult(answer="x", status="ok", provenance=block)
        self.assertEqual(result.to_dict()["provenance"], block)

    def test_a_turn_with_no_provenance_serializes_as_none_not_missing(self):
        from agent_core.llm.client import ChatResult

        self.assertIn("provenance", ChatResult(answer="hello", status="ok").to_dict())

    def test_a_malformed_block_is_dropped_rather_than_shown(self):
        from agent_core.llm.client import _finalize_provenance

        with patch("agent_core.llm.client.build_provenance", return_value={"sources": "not a list"}):
            self.assertIsNone(_finalize_provenance([{"tool_name": "x"}]))

    def test_provenance_never_fails_a_chat_turn(self):
        from agent_core.llm.client import _finalize_provenance

        with patch("agent_core.llm.client.build_provenance", side_effect=RuntimeError("boom")):
            self.assertIsNone(_finalize_provenance([{"tool_name": "x"}]))


# ---------------------------------------------------------------------------
# 2. Eval candidates from thumbs-down
# ---------------------------------------------------------------------------
class _CandidateStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = EvalCandidateStore(store_dir=Path(self._tmp.name))

    def _register(self, question="What were sales last month?", **kw):
        kwargs = {
            "question": question,
            "answer": "₹12,34,567",
            "issue_category": "INCORRECT_FACT",
            "explanation": "That is last year's figure.",
            "tools_used": ["query_metric"],
            "reported_by": "md",
            "reported_by_role": "md",
            "request_id": "req-1",
        }
        kwargs.update(kw)
        return self.store.register_from_feedback(**kwargs)


class TestWhichFeedbackBecomesACandidate(unittest.TestCase):
    def test_a_thumbs_down_about_a_wrong_answer_becomes_one(self):
        self.assertTrue(should_become_candidate(False, "INCORRECT_FACT"))
        self.assertTrue(should_become_candidate(False, "WRONG_CUSTOMER"))
        self.assertTrue(should_become_candidate(False, "MISSING_DATA"))

    def test_a_thumbs_up_never_becomes_one(self):
        self.assertFalse(should_become_candidate(True, "CORRECT"))
        self.assertFalse(should_become_candidate(True, None))

    def test_a_system_error_or_clarification_request_is_not_an_accuracy_case(self):
        """The eval suite can only pin "this question gives this number".
        Neither of these is that."""
        self.assertFalse(should_become_candidate(False, "SYSTEM_ERROR"))
        self.assertFalse(should_become_candidate(False, "NEEDS_CLARIFICATION"))


class TestCandidateRegistration(_CandidateStoreTest):
    def test_a_candidate_keeps_the_real_question_and_answer_verbatim(self):
        candidate = self._register()
        self.assertEqual(candidate.status, PENDING_REVIEW)
        self.assertEqual(candidate.question, "What were sales last month?")
        self.assertEqual(candidate.answer, "₹12,34,567")
        self.assertEqual(candidate.explanation, "That is last year's figure.")

    def test_registration_is_idempotent_for_the_same_turn(self):
        first = self._register()
        second = self._register(explanation="Actually it is the wrong customer too.")
        self.assertEqual(first.candidate_id, second.candidate_id)
        self.assertEqual(len(self.store.list_candidates()), 1)
        self.assertEqual(second.explanation, "Actually it is the wrong customer too.")

    def test_the_id_is_deterministic(self):
        self.assertEqual(make_candidate_id("Sales?", "r1"), make_candidate_id("Sales?", "r1"))
        self.assertNotEqual(make_candidate_id("Sales?", "r1"), make_candidate_id("Sales?", "r2"))

    def test_a_blank_question_registers_nothing(self):
        self.assertIsNone(self._register(question="   "))
        self.assertEqual(self.store.list_candidates(), [])

    def test_language_is_carried_not_inferred(self):
        self.assertEqual(self._register(language="hinglish").language, "hinglish")

    def test_an_unknown_language_falls_back_to_english_rather_than_being_stored(self):
        self.assertEqual(self._register(language="klingon").language, "en")

    def test_a_candidate_survives_a_reload_from_disk(self):
        candidate = self._register()
        reloaded = EvalCandidateStore(store_dir=Path(self._tmp.name)).list_candidates()
        self.assertEqual([c.candidate_id for c in reloaded], [candidate.candidate_id])


class TestCandidateResolution(_CandidateStoreTest):
    def test_md_can_accept(self):
        candidate = self._register()
        resolved = self.store.resolve(candidate.candidate_id, ACCEPTED, "priyanshu", "md", note="worth a case")
        self.assertEqual(resolved.status, ACCEPTED)
        self.assertEqual(resolved.resolved_by, "priyanshu")
        self.assertEqual(self.store.pending_count(), 0)

    def test_a_non_approver_role_is_refused_in_the_store_itself(self):
        """The gate is in the store, not only at the HTTP layer, so there
        is no unguarded path to a decision."""
        candidate = self._register()
        with self.assertRaises(PermissionError):
            self.store.resolve(candidate.candidate_id, ACCEPTED, "lijo", "desk1")
        self.assertEqual(self.store.list_candidates()[0].status, PENDING_REVIEW)

    def test_an_already_resolved_candidate_cannot_be_resolved_twice(self):
        candidate = self._register()
        self.store.resolve(candidate.candidate_id, DISMISSED, "priyanshu", "md")
        with self.assertRaises(ValueError):
            self.store.resolve(candidate.candidate_id, ACCEPTED, "priyanshu", "md")

    def test_a_resolved_candidate_is_not_reopened_by_a_later_rating(self):
        """Someone rating the same answer again must not silently undo a
        decision the owner already made."""
        candidate = self._register()
        self.store.resolve(candidate.candidate_id, DISMISSED, "priyanshu", "md")
        again = self._register(explanation="still wrong")
        self.assertEqual(again.status, DISMISSED)
        self.assertNotEqual(again.explanation, "still wrong")

    def test_an_invalid_status_is_refused(self):
        candidate = self._register()
        with self.assertRaises(ValueError):
            self.store.resolve(candidate.candidate_id, "PENDING_REVIEW", "priyanshu", "md")

    def test_an_unknown_candidate_raises(self):
        with self.assertRaises(KeyError):
            self.store.resolve("evalc_nope", ACCEPTED, "priyanshu", "md")


class TestYamlStubIsNotARunnableCase(_CandidateStoreTest):
    def test_the_stub_leaves_sql_and_check_as_explicit_todos(self):
        """A generated sql/check pair would agree with itself by
        construction and pin nothing — the exact tautology the identity
        eval cases were mutation-tested against. A human writes both."""
        stub = self._register().to_yaml_stub()
        self.assertIn("sql: TODO", stub)
        self.assertIn("check: TODO", stub)

    def test_the_stub_carries_the_real_question_and_language(self):
        stub = self._register(question="Pichle mahine ki sales kitni thi?", language="hinglish").to_yaml_stub()
        self.assertIn("Pichle mahine ki sales kitni thi?", stub)
        self.assertIn("language: hinglish", stub)

    def test_a_quote_in_the_question_cannot_break_the_yaml(self):
        stub = self._register(question='What were "OMEGA 85" sales?').to_yaml_stub()
        self.assertIn('\\"OMEGA 85\\"', stub)


# ---------------------------------------------------------------------------
# 3. Customer 360
# ---------------------------------------------------------------------------
class _FakeRunner:
    """Stands in for run_analytics_sql. Records every statement so the
    tests can assert on the SQL that was actually composed."""

    def __init__(self, rows_by_marker: dict[str, list[dict]] | None = None, fail: bool = False):
        self.sql_seen: list[str] = []
        self.rows_by_marker = rows_by_marker or {}
        self.fail = fail

    def __call__(self, sql, requested_by="", purpose=""):
        self.sql_seen.append(sql)
        if self.fail:
            return {"status": "query_error", "message": "the analytics store is not built"}
        for marker, rows in self.rows_by_marker.items():
            if marker in sql:
                return {"status": "success", "columns": list(rows[0]) if rows else [], "rows": rows}
        return {"status": "success", "columns": [], "rows": []}


class TestCustomerOverviewSafety(unittest.TestCase):
    def _build(self, runner, cid="cust_abc123", name="A Customer"):
        from agent_core.llm import customer_overview

        with patch("agent_core.analytics_store.sql_tool.run_analytics_sql", runner):
            return customer_overview.build_customer_overview(cid, name)

    def test_every_query_is_filtered_to_the_resolved_customer(self):
        """No section may ever return another customer's data."""
        runner = _FakeRunner()
        self._build(runner)
        self.assertGreater(len(runner.sql_seen), 5)
        for sql in runner.sql_seen:
            self.assertIn("canonical_customer_id = 'cust_abc123'", sql)

    def test_every_query_is_a_plain_select(self):
        runner = _FakeRunner()
        self._build(runner)
        for sql in runner.sql_seen:
            self.assertTrue(sql.strip().upper().startswith("SELECT"), sql[:60])

    def test_a_quote_in_the_id_cannot_terminate_the_literal(self):
        """The id always comes from the resolver, but this does not take
        that on trust."""
        runner = _FakeRunner()
        self._build(runner, cid="cust_x' OR '1'='1")
        for sql in runner.sql_seen:
            self.assertIn("'cust_x'' OR ''1''=''1'", sql)

    def test_a_failed_section_is_named_not_silently_empty(self):
        """An empty list reads as "this customer has none", which would be
        a lie when the real answer is "could not be read"."""
        payload = self._build(_FakeRunner(fail=True))
        self.assertIn("unavailable_sections", payload)
        self.assertIn("sales_trend", payload["unavailable_sections"])
        self.assertIn("outstanding_ageing", payload["unavailable_sections"])

    def test_a_customer_with_no_data_is_not_an_error(self):
        payload = self._build(_FakeRunner())
        self.assertEqual(payload["status"], "OK")
        self.assertNotIn("unavailable_sections", payload)
        self.assertEqual(payload["sales_trend_monthly"], [])
        self.assertIsNone(payload["last_order"])

    def test_the_payload_always_carries_its_caveats(self):
        payload = self._build(_FakeRunner())
        text = " ".join(payload["caveats"]).lower()
        self.assertIn("separate customer", text)
        self.assertIn("credit notes", text)
        self.assertIn("how_calculated", payload)


class TestCustomerOverviewSections(unittest.TestCase):
    def _runner(self):
        return _FakeRunner({
            # The real query is ORDER BY month DESC, so the fake returns
            # rows newest-first too — a fixture in the wrong order would
            # make the reversal below look broken when it is correct.
            "GROUP BY month": [
                {"month": "2026-11", "sales_value": 200.0, "invoice_count": 1},
                {"month": "2026-10", "sales_value": 300.0, "invoice_count": 2},
                {"month": "2026-09", "sales_value": 100.0, "invoice_count": 1},
            ],
            "GROUP BY fiscal_year": [
                {"fiscal_year": "2025-26", "sales_value": 1000.0, "invoice_count": 5, "first_invoice": "2025-04-01", "last_invoice": "2026-03-01"},
                {"fiscal_year": "2026-27", "sales_value": 600.0, "invoice_count": 4, "first_invoice": "2026-04-01", "last_invoice": "2026-11-25"},
            ],
            "GROUP BY ageing_bucket": [
                {"ageing_bucket": "0-30", "ageing_sort": 1, "amount_pending": 500.0, "bill_count": 2},
                {"ageing_bucket": "90-180", "ageing_sort": 4, "amount_pending": 900.0, "bill_count": 1},
            ],
            "ORDER BY sale_date DESC": [{"sale_date": "2026-11-25", "voucher_no": "PMB/1", "sales_value": 200.0}],
            "GROUP BY product_name": [{"product_name": "OMEGA 85 5KG", "product_group": "OMEGA", "line_value": 900.0, "qty": 9.0, "base_units": "KGS"}],
        })

    def _build(self, runner=None):
        from agent_core.llm import customer_overview

        runner = runner or self._runner()
        with patch("agent_core.analytics_store.sql_tool.run_analytics_sql", runner):
            return customer_overview.build_customer_overview("cust_abc123", "A Customer")

    def test_the_trend_is_returned_oldest_first_for_display(self):
        trend = self._build()["sales_trend_monthly"]
        self.assertEqual([r["month"] for r in trend], ["2026-09", "2026-10", "2026-11"])

    def test_the_ageing_buckets_keep_tallys_own_order(self):
        """A plain ORDER BY on the label puts '0-30' after '180-360'."""
        buckets = self._build()["outstanding_ageing"]
        self.assertEqual([b["ageing_bucket"] for b in buckets], ["0-30", "90-180"])
        self.assertEqual([b["ageing_sort"] for b in buckets], [1, 4])

    def test_the_last_order_is_a_real_invoice(self):
        last = self._build()["last_order"]
        self.assertEqual(last["voucher_no"], "PMB/1")
        self.assertEqual(last["sale_date"], "2026-11-25")

    def test_the_fiscal_year_change_is_checkable_from_the_figures_shown(self):
        change = self._build()["sales_change"]
        self.assertEqual(change["previous_sales"], 1000.0)
        self.assertEqual(change["latest_sales"], 600.0)
        self.assertEqual(change["change"], -400.0)
        self.assertEqual(change["change_pct"], -40.0)

    def test_the_change_warns_that_the_current_year_is_incomplete(self):
        """Comparing a part year to a whole one makes any business look
        like it fell."""
        self.assertIn("part year", self._build()["sales_change"]["basis"])

    def test_no_percentage_is_invented_when_the_earlier_year_is_zero(self):
        runner = _FakeRunner({
            "GROUP BY fiscal_year": [
                {"fiscal_year": "2025-26", "sales_value": 0.0, "invoice_count": 0, "first_invoice": None, "last_invoice": None},
                {"fiscal_year": "2026-27", "sales_value": 600.0, "invoice_count": 4, "first_invoice": None, "last_invoice": None},
            ],
        })
        change = self._build(runner)["sales_change"]
        self.assertIsNone(change["change_pct"])
        self.assertEqual(change["change"], 600.0)

    def test_a_single_fiscal_year_reports_no_change_rather_than_a_fake_one(self):
        runner = _FakeRunner({
            "GROUP BY fiscal_year": [{"fiscal_year": "2026-27", "sales_value": 600.0, "invoice_count": 4, "first_invoice": None, "last_invoice": None}],
        })
        self.assertIsNone(self._build(runner)["sales_change"])


class TestCustomerOverviewChart(unittest.TestCase):
    def _build(self, months):
        from agent_core.llm import customer_overview

        # `months` is written oldest-first for readability; the real
        # query returns newest-first (ORDER BY month DESC), so the fake
        # reverses it to match before the code under test reverses back.
        rows = [{"month": m, "sales_value": v, "invoice_count": 1} for m, v in reversed(months)]
        runner = _FakeRunner({"GROUP BY month": rows})
        with patch("agent_core.analytics_store.sql_tool.run_analytics_sql", runner):
            return customer_overview.build_customer_overview("cust_abc123", "A Customer")

    def test_the_chart_restates_the_trend_exactly_to_the_paisa(self):
        """A chart must never be the source of a figure — a value in is
        the value out."""
        payload = self._build([("2026-09", 100.5), ("2026-10", 300.25), ("2026-11", 200.0)])
        spec = payload["_chart_spec"]
        self.assertEqual(spec["values"], [100.5, 300.25, 200.0])
        self.assertEqual(spec["labels"], ["2026-09", "2026-10", "2026-11"])
        self.assertEqual(spec["values"], [r["sales_value"] for r in payload["sales_trend_monthly"]])

    def test_the_chart_passes_the_real_chart_validator(self):
        from agent_core.llm.charts import is_valid_chart_spec

        spec = self._build([("2026-10", 1.0), ("2026-11", 2.0)])["_chart_spec"]
        self.assertTrue(is_valid_chart_spec(spec))
        self.assertEqual(spec["chart_type"], "line")
        self.assertEqual(spec["unit"], "rupees")

    def test_a_single_month_draws_no_chart(self):
        """One point is not a trend."""
        self.assertNotIn("_chart_spec", self._build([("2026-11", 1.0)]))

    def test_the_chart_never_exceeds_the_validators_own_point_cap(self):
        from agent_core.llm.charts import MAX_POINTS

        months = [(f"2024-{m:02d}", float(m)) for m in range(1, 13)] + [(f"2025-{m:02d}", float(m)) for m in range(1, 13)] + [(f"2026-{m:02d}", float(m)) for m in range(1, 13)]
        spec = self._build(months)["_chart_spec"]
        self.assertLessEqual(len(spec["values"]), MAX_POINTS)
        # The NEWEST months are the ones kept.
        self.assertEqual(spec["labels"][-1], "2026-12")


class TestCustomerOverviewRoleFiltering(unittest.TestCase):
    def _payload(self):
        return {
            "status": "OK",
            "customer_name": "A Customer",
            "canonical_customer_id": "cust_abc123",
            "lifetime_sales": 100.0,
            "sales_trend_monthly": [{"month": "2026-11", "sales_value": 1.0}],
            "last_order": {"voucher_no": "PMB/1"},
            "top_products": [{"product_name": "OMEGA"}],
            "outstanding_ageing": [{"ageing_bucket": "0-30"}],
            "outstanding_total": {"amount_pending": 500.0},
            "recent_quotations": [{"quote_no": "Q-1"}],
            "quotation_summary": {"quotation_count": 1},
            "_chart_spec": {"chart_type": "line"},
        }

    def test_md_sees_everything(self):
        from agent_core.llm.tools import filter_overview_for_role

        filtered = filter_overview_for_role(self._payload(), "md")
        self.assertNotIn("withheld_sections", filtered)
        self.assertIn("outstanding_total", filtered)
        self.assertIn("_chart_spec", filtered)

    def test_desk1_sees_sales_and_quotations_but_not_outstanding(self):
        from agent_core.llm.tools import filter_overview_for_role

        filtered = filter_overview_for_role(self._payload(), "desk1")
        self.assertIn("lifetime_sales", filtered)
        self.assertIn("recent_quotations", filtered)
        self.assertNotIn("outstanding_total", filtered)
        self.assertNotIn("outstanding_ageing", filtered)

    def test_desk3_sees_outstanding_but_not_sales(self):
        from agent_core.llm.tools import filter_overview_for_role

        filtered = filter_overview_for_role(self._payload(), "desk3")
        self.assertIn("outstanding_total", filtered)
        self.assertNotIn("lifetime_sales", filtered)
        self.assertNotIn("top_products", filtered)

    def test_the_chart_is_withheld_with_the_trend_it_restates(self):
        """The chart carries the same figures as the sales trend, so
        leaving it attached would leak exactly what was withheld."""
        from agent_core.llm.tools import filter_overview_for_role

        self.assertNotIn("_chart_spec", filter_overview_for_role(self._payload(), "desk3"))

    def test_a_withheld_section_is_reported_by_name_never_silently_dropped(self):
        from agent_core.llm.tools import filter_overview_for_role

        filtered = filter_overview_for_role(self._payload(), "desk3")
        withheld = {w["section"] for w in filtered["withheld_sections"]}
        self.assertIn("lifetime_sales", withheld)
        self.assertIn("top_products", withheld)
        self.assertIn("never state or imply that the customer has none", filtered["withheld_note"])

    def test_the_customer_name_is_never_withheld_from_a_role_that_may_call_at_all(self):
        from agent_core.llm.tools import filter_overview_for_role

        for role in ("md", "desk1", "desk2", "desk3"):
            self.assertEqual(filter_overview_for_role(self._payload(), role)["customer_name"], "A Customer")


# ---------------------------------------------------------------------------
# 4. Permissions contract
# ---------------------------------------------------------------------------
class TestPermissionsContract(unittest.TestCase):
    """docs/permissions_matrix.json is a plain mirror; the Python side is
    what enforces. These fail if the two drift apart, rather than letting
    a silent drift ship — the same contract the `access` block already
    has (see that file's own _comment)."""

    @classmethod
    def setUpClass(cls):
        import json

        path = Path(__file__).resolve().parents[1] / "docs" / "permissions_matrix.json"
        cls.contract = json.loads(path.read_text(encoding="utf-8"))["ai_tools"]

    def test_the_may_call_list_matches_the_real_tool_allowlist(self):
        from agent_core.llm.tools import TOOL_ROLE_REQUIREMENTS

        self.assertEqual(
            sorted(self.contract["get_customer_overview"]["may_call"]),
            sorted(TOOL_ROLE_REQUIREMENTS["get_customer_overview"]),
        )

    def test_every_section_gate_matches_the_real_one(self):
        from agent_core.llm.tools import OVERVIEW_SECTION_ROLES

        contract_sections = self.contract["get_customer_overview"]["sections"]
        self.assertEqual(sorted(contract_sections), sorted(OVERVIEW_SECTION_ROLES))
        for section, roles in contract_sections.items():
            self.assertEqual(sorted(roles), sorted(OVERVIEW_SECTION_ROLES[section]), section)

    def test_no_section_is_visible_to_a_role_that_cannot_call_the_tool(self):
        """A section gate wider than the call gate would be dead policy at
        best and a leak at worst."""
        from agent_core.llm.tools import OVERVIEW_SECTION_ROLES, TOOL_ROLE_REQUIREMENTS

        may_call = set(TOOL_ROLE_REQUIREMENTS["get_customer_overview"])
        for section, roles in OVERVIEW_SECTION_ROLES.items():
            self.assertTrue(set(roles) <= may_call, f"{section} is visible to a role that cannot call the tool")

    def test_each_section_gate_is_no_wider_than_the_tool_that_already_owns_that_data(self):
        """The whole safety argument for Customer 360: it must never
        become a way around an existing restriction."""
        from agent_core.llm.tools import OVERVIEW_SECTION_ROLES, TOOL_ROLE_REQUIREMENTS

        owners = {
            "sales_trend_monthly": "get_sales_intelligence",
            "sales_by_fiscal_year": "get_sales_intelligence",
            "lifetime_sales": "get_sales_intelligence",
            "last_order": "get_sales_intelligence",
            "top_products": "get_sales_intelligence",
            "outstanding_ageing": "get_outstanding_intelligence",
            "outstanding_total": "get_outstanding_intelligence",
            "recent_quotations": "get_quotation_by_reference",
            "quotation_summary": "get_quotation_by_reference",
        }
        for section, owner_tool in owners.items():
            self.assertEqual(
                sorted(OVERVIEW_SECTION_ROLES[section]),
                sorted(TOOL_ROLE_REQUIREMENTS[owner_tool]),
                f"{section} does not match {owner_tool}'s own gate",
            )

    def test_a_role_that_may_not_call_the_tool_is_refused_by_the_real_gate(self):
        from agent_core.llm.tools import is_tool_allowed

        self.assertFalse(is_tool_allowed("get_customer_overview", "desk4"))
        self.assertTrue(is_tool_allowed("get_customer_overview", "md"))


if __name__ == "__main__":
    unittest.main()
