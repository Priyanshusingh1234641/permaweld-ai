"""PermaBot "answer any business question" — 2026-12-06.

Covers the four pieces the owner's task adds or fixes, each tested at the
level where a regression would actually bite:

1. The guarded SQL tool (agent_core/analytics_store/sql_tool.py) — that
   SELECT really is the only thing that runs, that only the documented
   views are reachable, and that the limits and the query log work.
   Exercised against a SEEDED FIXTURE store (not the real one), so these
   tests say the same thing on any machine and after any Tally sync.

2. The view/dictionary layer (agent_core/analytics_store/ask_views.py) —
   that every column the model is told about genuinely exists, which is
   the one way a data dictionary silently becomes a liability.

3. The masking fixes (agent_core/llm/masking.py) — the two live failures
   found in the 2026-12-06 diagnosis, as explicit regression guards:
   ordinary question words must not match a customer, and a real customer
   name containing punctuation must mask (it previously could not, which
   withheld whole tool results).

4. The error categories (agent_core/llm/service.py) and tool wiring.

Plus the golden eval (reference/eval/questions.yaml) as a single
must-be-100% test, run against the real local analytics store when one
exists — see agent_core/analytics_store/eval_runner.py's own docstring
for exactly what that proves and what it does not.

HERMETIC: no network, no Claude call, no live service, no Tally
connection. Nothing here writes to the real data/ directory — the fixture
store lives in a temp directory and is removed afterwards.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Masking tokens are HMAC-keyed by MASKING_TOKEN_SECRET and fail CLOSED
# when it is unset (see agent_core/llm/masking.py's _require_token_secret()
# for why). Same convention every other masking test file in this suite
# already uses — setdefault, so a real environment value is never
# overwritten, and a test-only value never reaches anything real.
os.environ.setdefault("MASKING_TOKEN_SECRET", "test-only-secret-never-use-in-production")

import duckdb  # noqa: E402
import pandas as pd  # noqa: E402

from agent_core.analytics_store import ask_views, sql_tool  # noqa: E402


# ---------------------------------------------------------------------------
# Fixture store
# ---------------------------------------------------------------------------
def _build_fixture_store(db_path: Path) -> None:
    """A tiny but STRUCTURALLY REAL analytics store: the same table names
    and the same columns the real loaders produce, with a handful of rows
    chosen so every assertion below has an unambiguous expected answer.
    Deliberately not a copy of real data — these tests must not depend on
    what Tally currently holds, and must never read a real customer name."""
    con = duckdb.connect(str(db_path))
    tables = {
        "customers": pd.DataFrame([
            {"canonical_customer_id": "cust_aaa", "customer_name": "Alpha Boilers Ltd", "normalized_customer_name": "alpha boilers ltd",
             "alias_count": 0, "state": "Karnataka", "gstin": None, "first_seen": None, "last_seen": None},
            {"canonical_customer_id": "cust_bbb", "customer_name": "Beta Thermal Works", "normalized_customer_name": "beta thermal works",
             "alias_count": 0, "state": "Maharashtra", "gstin": None, "first_seen": None, "last_seen": None},
        ]),
        "suppliers": pd.DataFrame([
            {"supplier_name": "Gamma Imports", "tally_group": "TRADE CREDITORS", "state": "Gujarat", "gstin": None, "closing_balance_value": -50000.0},
        ]),
        "products": pd.DataFrame([
            {"product_name": "OMEGA 85 5KG", "product_group": "OMEGA", "base_units": "KGS", "opening_qty": 10.0,
             "opening_value": 1000.0, "closing_qty": 4.0, "closing_value": 400.0, "closing_rate": None},
            {"product_name": "MAGNA 405 8G", "product_group": "MAGNA", "base_units": "No's", "opening_qty": 5.0,
             "opening_value": 500.0, "closing_qty": 0.0, "closing_value": 0.0, "closing_rate": None},
        ]),
        "sales": pd.DataFrame([
            {"date": "2025-05-10", "voucher_no": "S-1", "party": "Alpha Boilers Ltd", "vch_type": "Sales", "amount": 100000.0,
             "source_company": "c1", "canonical_customer_id": "cust_aaa", "identity_excluded_reason": None},
            {"date": "2026-05-10", "voucher_no": "S-2", "party": "Alpha Boilers Ltd", "vch_type": "Sales", "amount": 250000.0,
             "source_company": "c1", "canonical_customer_id": "cust_aaa", "identity_excluded_reason": None},
            {"date": "2026-06-11", "voucher_no": "S-3", "party": "Beta Thermal Works", "vch_type": "Sales", "amount": 50000.0,
             "source_company": "c1", "canonical_customer_id": "cust_bbb", "identity_excluded_reason": None},
        ]),
        "sales_detail_lines": pd.DataFrame([
            {"date": "2026-05-10", "voucher_no": "S-2", "vch_type": "Sales", "party": "Alpha Boilers Ltd",
             "canonical_customer_id": "cust_aaa", "stock_item_name": "OMEGA 85 5KG", "actual_qty": 20.0,
             "rate_display": "10000.00/KGS", "amount": 200000.0, "product_group": "OMEGA"},
            {"date": "2026-06-11", "voucher_no": "S-3", "vch_type": "Sales", "party": "Beta Thermal Works",
             "canonical_customer_id": "cust_bbb", "stock_item_name": "MAGNA 405 8G", "actual_qty": 5.0,
             "rate_display": "8000.00/No's", "amount": 40000.0, "product_group": "MAGNA"},
            # Belongs to a CANCELLED voucher — must never be counted.
            {"date": "2026-07-01", "voucher_no": "S-X", "vch_type": "Sales", "party": "Alpha Boilers Ltd",
             "canonical_customer_id": "cust_aaa", "stock_item_name": "OMEGA 85 5KG", "actual_qty": 999.0,
             "rate_display": None, "amount": 999999.0, "product_group": "OMEGA"},
        ]),
        "sales_tax": pd.DataFrame([
            {"date": "2026-05-10", "voucher_no": "S-2", "vch_type": "Sales", "party": "Alpha Boilers Ltd",
             "canonical_customer_id": "cust_aaa", "party_gstin": None, "place_of_supply": "Karnataka", "is_cancelled": "No",
             "taxable_value": 200000.0, "cgst_amount": 18000.0, "sgst_amount": 18000.0, "igst_amount": 0.0,
             "cess_amount": 0.0, "total_tax_amount": 36000.0, "other_ledger_amount": 0.0, "voucher_total": 236000.0, "line_count": 1},
            {"date": "2026-07-01", "voucher_no": "S-X", "vch_type": "Sales", "party": "Alpha Boilers Ltd",
             "canonical_customer_id": "cust_aaa", "party_gstin": None, "place_of_supply": "Karnataka", "is_cancelled": "Yes",
             "taxable_value": 999999.0, "cgst_amount": 1.0, "sgst_amount": 1.0, "igst_amount": 0.0,
             "cess_amount": 0.0, "total_tax_amount": 2.0, "other_ledger_amount": 0.0, "voucher_total": 1000001.0, "line_count": 1},
        ]),
        "outstanding": pd.DataFrame([
            {"party": "Alpha Boilers Ltd", "ref_no": "S-1", "pending": 25000.0, "due_date": "2025-06-10",
             "overdue_days": 400, "source_company": "c1", "canonical_customer_id": "cust_aaa"},
        ]),
        "sync_freshness": pd.DataFrame([
            {"table_name": "sales", "source": "fixture", "updated_at": None, "row_count": 3, "rebuilt_at": "2026-12-06T00:00:00Z"},
        ]),
    }
    for name, frame in tables.items():
        con.register("_df", frame)
        con.execute(f'CREATE TABLE "{name}" AS SELECT * FROM _df')
        con.unregister("_df")
    con.close()


class FixtureStoreTestCase(unittest.TestCase):
    """Points the analytics store's own DEFAULT_DB_PATH at a seeded temp
    database for the duration of each test. Patched at the module
    attribute (never as a parameter default) — see get_connection()'s own
    docstring for why that distinction matters here."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "fixture.duckdb"
        _build_fixture_store(self.db_path)
        self._patches = [
            patch("agent_core.analytics_store.build.DEFAULT_DB_PATH", self.db_path),
            patch("agent_core.analytics_store.sql_tool.QUERY_LOG_PATH", Path(self._tmp.name) / "query_log.jsonl"),
        ]
        for p in self._patches:
            p.start()
        self.query_log_path = Path(self._tmp.name) / "query_log.jsonl"

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def run_sql(self, sql: str):
        return sql_tool.run_analytics_sql(sql, requested_by="test", purpose="unit test")


# ---------------------------------------------------------------------------
# 1. The guarded SQL tool
# ---------------------------------------------------------------------------
class TestSqlToolOnlyRunsSelect(FixtureStoreTestCase):
    def test_a_plain_select_over_a_documented_view_succeeds(self):
        result = self.run_sql("SELECT SUM(sales_value) AS total FROM v_sales_vouchers WHERE fiscal_year = '2026-27'")
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["rows"], [{"total": 300000.0}])

    def test_every_write_statement_is_refused(self):
        for sql in (
            "DROP TABLE sales",
            "DELETE FROM sales",
            "UPDATE sales SET amount = 0",
            "INSERT INTO sales VALUES ('x')",
            "CREATE TABLE evil AS SELECT 1",
            "ALTER TABLE sales RENAME TO gone",
            "TRUNCATE sales",
        ):
            with self.subTest(sql=sql):
                result = self.run_sql(sql)
                self.assertEqual(result["status"], "not_allowed", sql)
                self.assertIn("Only SELECT", result["message"])

    def test_statements_that_could_reach_outside_the_database_are_refused(self):
        for sql in (
            "ATTACH 'other.db' AS other",
            "COPY v_customers TO 'leak.csv'",
            "PRAGMA database_list",
            "INSTALL httpfs",
            "LOAD httpfs",
            "EXPORT DATABASE 'dump'",
        ):
            with self.subTest(sql=sql):
                self.assertEqual(self.run_sql(sql)["status"], "not_allowed", sql)

    def test_table_functions_are_refused_by_node_type(self):
        result = self.run_sql("SELECT * FROM read_csv_auto('anything.csv')")
        self.assertEqual(result["status"], "not_allowed")
        self.assertIn("Table functions are not allowed", result["message"])

    def test_the_raw_base_tables_are_not_reachable(self):
        """The allowlist is the VIEWS only. A query against a raw table
        bypasses every sign normalisation, fiscal-year derivation and
        cancelled-voucher exclusion the views apply, so reaching one
        would silently produce a wrong answer rather than an error."""
        for table in ("sales", "sales_detail_lines", "customers", "sales_tax", "sync_freshness"):
            with self.subTest(table=table):
                result = self.run_sql(f"SELECT * FROM {table} LIMIT 1")
                self.assertEqual(result["status"], "not_allowed")
                self.assertIn("is not available", result["message"])

    def test_a_table_referenced_only_inside_a_subquery_is_still_checked(self):
        result = self.run_sql("SELECT (SELECT COUNT(*) FROM sales) AS n FROM v_customers LIMIT 1")
        self.assertEqual(result["status"], "not_allowed")
        self.assertIn("'sales' is not available", result["message"])

    def test_a_table_referenced_only_inside_a_cte_is_still_checked(self):
        result = self.run_sql("WITH x AS (SELECT * FROM sales) SELECT COUNT(*) AS n FROM x")
        self.assertEqual(result["status"], "not_allowed")
        self.assertIn("'sales' is not available", result["message"])

    def test_a_cte_the_query_defines_itself_is_allowed(self):
        result = self.run_sql(
            "WITH ranked AS (SELECT customer_name, SUM(sales_value) AS v FROM v_sales_vouchers GROUP BY 1) "
            "SELECT customer_name, v FROM ranked ORDER BY v DESC LIMIT 1"
        )
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["rows"][0]["customer_name"], "Alpha Boilers Ltd")

    def test_multiple_statements_are_refused(self):
        result = self.run_sql("SELECT 1 FROM v_customers; SELECT 2 FROM v_customers")
        self.assertEqual(result["status"], "not_allowed")
        self.assertIn("Exactly one SELECT statement", result["message"])

    def test_a_query_reading_no_business_table_is_refused(self):
        self.assertEqual(self.run_sql("SELECT 1")["status"], "not_allowed")

    def test_a_qualified_table_name_is_refused(self):
        result = self.run_sql("SELECT * FROM memory.main.v_customers LIMIT 1")
        self.assertEqual(result["status"], "not_allowed")
        self.assertIn("Qualified table names", result["message"])

    def test_a_syntax_error_comes_back_as_a_fixable_message(self):
        result = self.run_sql("SELECT FROM WHERE v_customers")
        self.assertEqual(result["status"], "not_allowed")
        self.assertIn("syntax error", result["message"])

    def test_an_unknown_column_comes_back_as_a_fixable_query_error(self):
        """A column mistake must read as 'fix the query', NOT as 'the data
        is missing' — that distinction is what stops the assistant telling
        the user it cannot find something that is actually there."""
        result = self.run_sql("SELECT no_such_column FROM v_customers LIMIT 1")
        self.assertEqual(result["status"], "query_error")
        self.assertIn("Fix it and try again", result["message"])


class TestSqlToolLimitsAndLogging(FixtureStoreTestCase):
    def test_a_query_with_no_limit_gets_one_appended(self):
        result = self.run_sql("SELECT customer_name FROM v_customers")
        self.assertEqual(result["status"], "success")
        self.assertIn(f"LIMIT {sql_tool.DEFAULT_LIMIT}", result["sql"])

    def test_an_explicit_limit_is_left_alone(self):
        result = self.run_sql("SELECT customer_name FROM v_customers LIMIT 1")
        self.assertEqual(result["row_count"], 1)
        self.assertNotIn(f"LIMIT {sql_tool.DEFAULT_LIMIT}", result["sql"])

    def test_rows_are_hard_capped_at_max_rows(self):
        with patch.object(sql_tool, "MAX_ROWS", 1):
            result = self.run_sql("SELECT customer_name FROM v_customers LIMIT 50")
        self.assertEqual(result["row_count"], 1)
        self.assertTrue(result["truncated"])
        self.assertIn("truncated", result["message"])

    def test_every_attempt_is_logged_including_a_refused_one(self):
        self.run_sql("SELECT COUNT(*) AS n FROM v_customers")
        self.run_sql("DROP TABLE sales")
        entries = [json.loads(line) for line in self.query_log_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(entries), 2)
        self.assertEqual([e["status"] for e in entries], ["success", "not_allowed"])
        self.assertEqual(entries[0]["requested_by"], "test")
        self.assertIn("v_customers", entries[0]["sql"])
        for entry in entries:
            self.assertIn("duration_ms", entry)
            self.assertIn("at", entry)

    def test_a_logging_failure_never_fails_the_query(self):
        with patch.object(sql_tool, "QUERY_LOG_PATH", Path("Z:/definitely/not/writable/log.jsonl")):
            result = self.run_sql("SELECT COUNT(*) AS n FROM v_customers")
        self.assertEqual(result["status"], "success")

    def test_a_missing_store_reports_data_unavailability_not_a_query_problem(self):
        with patch("agent_core.analytics_store.build.DEFAULT_DB_PATH", Path(self._tmp.name) / "absent.duckdb"):
            result = self.run_sql("SELECT COUNT(*) AS n FROM v_customers")
        self.assertEqual(result["status"], "query_error")
        self.assertIn("not available", result["message"])


# ---------------------------------------------------------------------------
# 2. The views and the data dictionary
# ---------------------------------------------------------------------------
class TestViewsAndDataDictionary(FixtureStoreTestCase):
    def test_tally_sign_conventions_are_normalised_to_positive(self):
        """Purchase line amounts and creditor balances are negative in
        Tally. A view that passed those through would make "how much do we
        owe" answer with a negative number."""
        owed = self.run_sql("SELECT amount_we_owe FROM v_suppliers LIMIT 1")
        self.assertEqual(owed["rows"], [{"amount_we_owe": 50000.0}])

    def test_fiscal_year_follows_the_april_to_march_convention(self):
        result = self.run_sql("SELECT fiscal_year, SUM(sales_value) AS v FROM v_sales_vouchers GROUP BY 1 ORDER BY 1")
        self.assertEqual(result["rows"], [{"fiscal_year": "2025-26", "v": 100000.0}, {"fiscal_year": "2026-27", "v": 300000.0}])

    def test_a_cancelled_voucher_is_excluded_from_product_level_sales(self):
        """The fixture's cancelled voucher S-X carries a 999,999 line. If
        the exclusion regressed, this total would be wrong by that much —
        which is exactly the shape of the real finding this guards."""
        result = self.run_sql("SELECT SUM(line_value) AS v FROM v_sales_lines")
        self.assertEqual(result["rows"], [{"v": 240000.0}])

    def test_a_cancelled_voucher_is_excluded_from_gst(self):
        result = self.run_sql("SELECT SUM(gst_amount) AS v FROM v_sales_tax")
        self.assertEqual(result["rows"], [{"v": 36000.0}])

    def test_a_customer_name_is_resolved_through_the_identity_mapping(self):
        result = self.run_sql("SELECT customer_name, SUM(sales_value) AS v FROM v_sales_vouchers GROUP BY 1 ORDER BY v DESC")
        self.assertEqual([r["customer_name"] for r in result["rows"]], ["Alpha Boilers Ltd", "Beta Thermal Works"])

    def test_omega_magna_resolves_to_both_real_groups(self):
        result = self.run_sql("SELECT SUM(line_value) AS v FROM v_sales_lines WHERE product_group IN ('OMEGA','MAGNA')")
        self.assertEqual(result["rows"], [{"v": 240000.0}])

    def test_outstanding_ageing_buckets_are_derived_from_real_overdue_days(self):
        """The fixture bill is 400 days overdue. Labels changed on
        2026-12-06 when the view's own five-band ladder (which had a
        catch-all '180+ days') was replaced by the canonical six bands
        shared with agent_core/tally_history/outstanding_rollup.py, so
        SQL and Python can never disagree about which band a bill is in."""
        result = self.run_sql("SELECT ageing_bucket, amount_pending FROM v_outstanding_bills")
        self.assertEqual(result["rows"], [{"ageing_bucket": "360+", "amount_pending": 25000.0}])

    def test_every_bill_lands_in_exactly_one_of_the_six_canonical_bands(self):
        result = self.run_sql(
            "SELECT DISTINCT ageing_bucket, ageing_sort FROM v_outstanding_bills ORDER BY ageing_sort"
        )
        allowed = {"0-30", "30-60", "60-90", "90-180", "180-360", "360+"}
        self.assertTrue({row["ageing_bucket"] for row in result["rows"]} <= allowed)

    def test_every_documented_column_actually_exists(self):
        """The one failure mode a data dictionary has: describing a column
        that is not there. The model would write a query against it, the
        query would fail, and the assistant would look broken for a
        reason no business user could diagnose. Checked against the REAL
        store's views, since that is the dictionary the model is given."""
        from agent_core.analytics_store.build import DEFAULT_DB_PATH, get_connection

        if not Path(str(DEFAULT_DB_PATH)).exists():
            self.skipTest("real analytics store not built on this machine")
        con = get_connection()
        try:
            created = set(ask_views.create_ask_views(con))
            problems: list[str] = []
            for view in ask_views.ASK_VIEWS:
                if view.name not in created:
                    continue
                actual = {d[0] for d in con.execute(f'SELECT * FROM "{view.name}" LIMIT 0').description}
                for column in view.columns:
                    if column not in actual:
                        problems.append(f"{view.name}.{column} is documented but does not exist")
            self.assertEqual(problems, [], "\n".join(problems))
        finally:
            con.close()

    def test_the_dictionary_only_describes_views_that_exist(self):
        from agent_core.analytics_store.build import get_connection

        con = get_connection()
        try:
            created = ask_views.create_ask_views(con)
        finally:
            con.close()
        text = ask_views.data_dictionary_text(available=created)
        for view in ask_views.ASK_VIEWS:
            if view.name in created:
                self.assertIn(f"TABLE {view.name} ", text)
            else:
                self.assertNotIn(f"TABLE {view.name} ", text)

    def test_the_dictionary_carries_the_limitation_notes(self):
        """A note that drops out of the dictionary is a correctness risk,
        not a documentation nicety: the purchase-lines warning is the only
        thing standing between the model and a purchase total that is 77%
        too low."""
        text = ask_views.data_dictionary_text()
        self.assertIn("NOTE:", text)
        # The purchase-lines warning: without it a purchase total built
        # from line items is 77% too low (confirmed live, 2026-11-10).
        self.assertIn("77%", text)
        self.assertIn("Never use this view for a purchase TOTAL", text)
        # The sales-lines warning: without it a sales total built from
        # line items omits every service-only invoice.
        self.assertIn("use v_sales_vouchers instead", text)
        # The current-only warnings on stock and outstanding.
        self.assertIn("CURRENT position only", text)


# ---------------------------------------------------------------------------
# 3. Masking regressions from the 2026-12-06 diagnosis
# ---------------------------------------------------------------------------
class _FakeRecord:
    def __init__(self, canonical_customer_id: str, display_name: str, normalized: str, aliases=None):
        self.canonical_customer_id = canonical_customer_id
        self.display_name = display_name
        self.normalized_customer_name = normalized
        self.aliases = list(aliases or [])
        self.record_type = "customer"


class _FakeStore:
    def __init__(self, records):
        self._records = records

    def list_customers(self):
        return list(self._records)


class TestMaskingDoesNotBreakAnswers(unittest.TestCase):
    """The two live failures the diagnosis found, as regression guards.
    Both were silent: neither produced an error, both produced a confident
    wrong or refused answer."""

    def setUp(self) -> None:
        from agent_core.llm import masking

        self.masking = masking
        masking.reset_customer_name_index_cache()
        # The product-vocabulary guard reads the real analytics store;
        # pinned to an empty set here so these tests assert the LIST-based
        # behaviour only and never depend on local data.
        self._product_patch = patch.object(masking, "_own_product_words", lambda: set())
        self._product_patch.start()

    def tearDown(self) -> None:
        self._product_patch.stop()
        self.masking.reset_customer_name_index_cache()

    def test_an_ordinary_question_word_never_matches_a_customer(self):
        """Live failure 1: "Which company buys the most product?" had the
        word "product" matched to a real customer whose name contains
        PRODUCT, so Claude received an unanswerable question and spent
        the turn asking for clarification."""
        store = _FakeStore([_FakeRecord("cust_1", "HAVUKAL TEA PRODUCT CO P LTD", "havukal tea product co p ltd")])
        for question in (
            "Which company buys the most product?",
            "mera kaun sa product sabse zyada bika aur kis customer ne liya?",
            "Top 5 products by value and by quantity",
            "Kisne sabse zyada outstanding rakha hai?",
        ):
            with self.subTest(question=question):
                self.assertEqual(self.masking.find_customer_name_spans(question, store), [], question)

    def test_the_singular_of_a_blocked_word_is_blocked_too(self):
        """The precise hole that caused failure 1: "products" was already
        on the stoplist, so "product" looked distinctive."""
        self.assertTrue(self.masking._solo_blocked("product"))
        self.assertTrue(self.masking._solo_blocked("products"))
        self.assertTrue(self.masking._solo_blocked("service"))
        self.assertTrue(self.masking._solo_blocked("services"))

    def test_our_own_product_family_words_never_match_a_customer(self):
        """Live failure 2: "Omega Magna sales year-wise" had "Omega"
        matched to a real customer ledger named OMEGA COOLING SOLUTIONS."""
        from agent_core.llm import masking

        store = _FakeStore([_FakeRecord("cust_2", "OMEGA COOLING SOLUTIONS", "omega cooling solutions")])
        with patch.object(masking, "_own_product_words", lambda: {"omega", "magna"}):
            masking.reset_customer_name_index_cache()
            self.assertEqual(masking.find_customer_name_spans("Omega Magna sales year-wise", store), [])

    def test_a_real_full_name_still_masks_even_with_punctuation_inside_it(self):
        """Live failure 3 (the cause of the withheld tool results): the
        full-name pattern joined words with whitespace only, so a real
        ledger name like "ITC LIMITED - CHENNAI" could not be matched —
        and the outbound guard then withheld the WHOLE tool result,
        turning "Top 5 customers this FY" into "masking failed"."""
        records = [
            _FakeRecord("cust_a", "ITC LIMITED - CHENNAI", "itc limited - chennai"),
            _FakeRecord("cust_b", "I O C L- GUJARAT", "i o c l- gujarat"),
            _FakeRecord("cust_c", "SEG Automotive India Pvt. Ltd-Hassan", "seg automotive india pvt. ltd-hassan"),
            _FakeRecord("cust_d", "TLV PTE LTD", "tlv pte ltd"),
        ]
        store = _FakeStore(records)
        for record in records:
            with self.subTest(name=record.display_name):
                spans = self.masking.find_customer_name_spans(record.display_name, store)
                self.assertEqual(len(spans), 1, record.display_name)
                self.assertEqual(spans[0][2], record.canonical_customer_id)

    def test_a_masked_tool_result_passes_the_outbound_guard(self):
        """End to end for the withhold bug: mask a by-customer ranking,
        then run the exact guard that used to reject it."""
        records = [
            _FakeRecord("cust_a", "ITC LIMITED - CHENNAI", "itc limited - chennai"),
            _FakeRecord("cust_b", "TLV PTE LTD", "tlv pte ltd"),
        ]
        store = _FakeStore(records)
        payload = {"rows": [{"customer": r.display_name, "value": 100.0} for r in records]}
        session = self.masking.MaskingSession()
        masked = session.mask_value(payload, store=store, known_person_names=set())
        known = {r.display_name.lower() for r in records}
        self.masking.assert_payload_fully_masked(masked, known)  # must not raise
        for row in masked["rows"]:
            self.assertNotIn("ITC", row["customer"])
            self.assertTrue(row["customer"].startswith("CUST_"), row["customer"])

    def test_the_answer_is_unmasked_back_to_real_names(self):
        """Owner requirement 4 — the user must see real names."""
        store = _FakeStore([_FakeRecord("cust_a", "ITC LIMITED - CHENNAI", "itc limited - chennai")])
        session = self.masking.MaskingSession()
        masked = session.mask_text("ITC LIMITED - CHENNAI is our top customer", store=store, known_person_names=set())
        self.assertNotIn("ITC", masked)
        self.assertEqual(session.unmask_text(masked), "ITC LIMITED - CHENNAI is our top customer")

    def test_an_abbreviation_too_short_to_mask_cannot_block_a_result_forever(self):
        """A known name with fewer than 4 alphanumeric characters (the
        real example was "L & T") is structurally unmaskable, so keeping
        it in the outbound guard made that guard impossible to satisfy —
        four real outstanding rows were withheld with no masking step able
        to fix them."""
        self.masking.assert_no_known_sensitive_name("L & T SHIPBUILDING LIMITED here", {"l & t", "rcf"})

    def test_a_long_known_name_is_still_caught_by_the_guard(self):
        with self.assertRaises(self.masking.MaskingGuardError):
            self.masking.assert_no_known_sensitive_name(
                "paid by ITC LIMITED - CHENNAI today", {"itc limited - chennai"}
            )

    def test_the_guard_catches_a_repunctuated_copy_of_a_known_name(self):
        with self.assertRaises(self.masking.MaskingGuardError):
            self.masking.assert_no_known_sensitive_name("ITC LIMITED-CHENNAI", {"itc limited - chennai"})

    def test_the_name_index_is_not_shared_between_two_different_stores(self):
        """An id-keyed cache handed one store another store's index
        whenever both had the same record count and CPython had reused the
        address — reproduced by the existing isolated-store tests."""
        from agent_core.llm import masking

        masking.reset_customer_name_index_cache()
        first = _FakeStore([_FakeRecord("cust_a", "Zephyr Castings Limited", "zephyr castings limited")])
        self.assertEqual(len(masking.find_customer_name_spans("Zephyr Castings Limited", first)), 1)
        second = _FakeStore([_FakeRecord("cust_b", "Quillon Forgings Limited", "quillon forgings limited")])
        self.assertEqual(masking.find_customer_name_spans("Zephyr Castings Limited", second), [])
        self.assertEqual(len(masking.find_customer_name_spans("Quillon Forgings Limited", second)), 1)


# ---------------------------------------------------------------------------
# 4. Error categories, tool wiring, prompt assembly
# ---------------------------------------------------------------------------
class TestErrorCategories(unittest.TestCase):
    def test_every_real_failure_reason_maps_to_a_named_category(self):
        from agent_core.llm.service import ERROR_CATEGORIES, classify_failure_reason

        expected = {
            "ANTHROPIC_API_KEY not configured": "not_configured",
            "Claude API error: APITimeoutError": "ai_timeout",
            "Claude API error: RateLimitError": "rate_limit",
            "Claude API error: APIConnectionError": "ai_unavailable",
            "blocked before sending — masking failed: MaskingGuardError": "blocked",
            "unexpected error: KeyError": "internal_error",
            "empty message": "invalid_request",
        }
        for reason, category in expected.items():
            with self.subTest(reason=reason):
                self.assertEqual(classify_failure_reason(reason), category)
                self.assertIn(category, ERROR_CATEGORIES)

    def test_an_unavailable_result_never_says_only_that_it_is_unavailable(self):
        """Owner requirement 6 — a bare "could not reach the AI
        assistant" with no reason is not an acceptable answer."""
        from agent_core.llm.service import _unavailable_result

        result = _unavailable_result("Claude API error: APITimeoutError")
        self.assertEqual(result["error_category"], "ai_timeout")
        self.assertEqual(result["error_label"], "AI timeout")
        self.assertTrue(result["retryable"])
        self.assertIn("AI timeout", result["answer"])
        self.assertTrue(len(result["error_detail"]) > 20)

    def test_a_configuration_failure_is_not_offered_as_retryable(self):
        from agent_core.llm.service import _unavailable_result

        self.assertFalse(_unavailable_result("ANTHROPIC_API_KEY not configured")["retryable"])

    def test_a_category_is_recorded_in_telemetry(self):
        from agent_core.llm.telemetry import AiChatTelemetry

        telemetry = AiChatTelemetry()
        telemetry.record(status="unavailable", duration_ms=None, error_category="ai_timeout")
        telemetry.record(status="unavailable", duration_ms=None, error_category="ai_timeout")
        telemetry.record(status="ok", duration_ms=10.0)
        snapshot = telemetry.snapshot()
        self.assertEqual(snapshot["failures_by_category"], {"ai_timeout": 2})
        self.assertEqual(snapshot["last_failure_category"], "ai_timeout")


class TestToolWiring(unittest.TestCase):
    def test_the_sql_tool_is_registered_with_a_schema_a_role_gate_and_an_executor(self):
        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS, TOOL_ROLE_REQUIREMENTS, TOOL_SCHEMAS

        names = {schema["name"] for schema in TOOL_SCHEMAS}
        for tool in ("run_analytics_sql", "describe_analytics_tables"):
            with self.subTest(tool=tool):
                self.assertIn(tool, names)
                self.assertIn(tool, TOOL_ROLE_REQUIREMENTS)
                self.assertIn(tool, AGENT_CORE_TOOL_EXECUTORS)

    def test_the_sql_tool_is_md_only(self):
        from agent_core.llm.tools import is_tool_allowed

        self.assertTrue(is_tool_allowed("run_analytics_sql", "md"))
        for role in ("desk1", "desk2", "desk3", "desk4", "", "admin"):
            with self.subTest(role=role):
                self.assertFalse(is_tool_allowed("run_analytics_sql", role))

    def test_the_sql_tool_is_not_classed_as_write_capable(self):
        """It must stay available on a voice turn: it is read-only by
        construction, and removing it would silently make voice far less
        capable than text for no safety gain."""
        from agent_core.llm.tools import WRITE_CAPABLE_TOOL_NAMES, tool_schemas_for_channel

        self.assertNotIn("run_analytics_sql", WRITE_CAPABLE_TOOL_NAMES)
        self.assertIn("run_analytics_sql", {s["name"] for s in tool_schemas_for_channel("voice")})

    def test_a_missing_sql_argument_is_refused_without_running_anything(self):
        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS

        result = AGENT_CORE_TOOL_EXECUTORS["run_analytics_sql"]({}, "md", "test_qa")
        self.assertEqual(result["status"], "not_allowed")

    def test_describe_analytics_tables_returns_descriptions_and_no_business_rows(self):
        from agent_core.llm.tools import AGENT_CORE_TOOL_EXECUTORS

        result = AGENT_CORE_TOOL_EXECUTORS["describe_analytics_tables"]({}, "md", "test_qa")
        self.assertEqual(result["status"], "success")
        self.assertIn("data_dictionary", result)
        self.assertNotIn("rows", result)


class TestTheReadyNinetyDayMetric(unittest.TestCase):
    """Owner requirement, 2026-12-15: "who owes us for more than 90 days"
    must be fast. It was slow because it was answered by several rounds of
    SQL over the bill-wise view, each one a model round trip. The fix is a
    ready per-customer view, so the question is ONE query.

    Fully hermetic: its own seeded temp store, with bills placed either
    side of the 90-day boundary - the one place a ready metric can quietly
    disagree with the bill-wise ageing it is supposed to match.
    """

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "overdue.duckdb"
        con = duckdb.connect(str(self.db_path))
        con.register("_c", pd.DataFrame([
            {"canonical_customer_id": "cust_aaa", "customer_name": "Alpha Boilers Ltd",
             "normalized_customer_name": "alpha boilers ltd", "alias_count": 0, "state": "Karnataka",
             "gstin": None, "first_seen": None, "last_seen": None},
        ]))
        con.execute("CREATE TABLE customers AS SELECT * FROM _c")
        con.register("_o", pd.DataFrame([
            # Alpha: one bill just inside 90, one just outside, one far past.
            {"party": "Alpha Boilers Ltd", "ref_no": "A-1", "pending": 10000.0, "due_date": "2026-09-01",
             "overdue_days": 89, "source_company": "c1", "canonical_customer_id": "cust_aaa"},
            {"party": "Alpha Boilers Ltd", "ref_no": "A-2", "pending": 20000.0, "due_date": "2026-08-01",
             "overdue_days": 90, "source_company": "c1", "canonical_customer_id": "cust_aaa"},
            {"party": "Alpha Boilers Ltd", "ref_no": "A-3", "pending": 30000.0, "due_date": "2025-01-01",
             "overdue_days": 400, "source_company": "c1", "canonical_customer_id": "cust_aaa"},
            # An unresolved party keeps its OWN name, never a shared bucket.
            {"party": "Delta Unmapped Pvt Ltd", "ref_no": "D-1", "pending": 5000.0, "due_date": "2026-11-20",
             "overdue_days": 10, "source_company": "c1", "canonical_customer_id": None},
            # Tally writes a pending amount negative on some bills.
            {"party": "Delta Unmapped Pvt Ltd", "ref_no": "D-2", "pending": -7000.0, "due_date": "2026-05-01",
             "overdue_days": 200, "source_company": "c1", "canonical_customer_id": None},
        ]))
        con.execute("CREATE TABLE outstanding AS SELECT * FROM _o")
        con.close()
        self._patches = [
            patch("agent_core.analytics_store.build.DEFAULT_DB_PATH", self.db_path),
            patch("agent_core.analytics_store.sql_tool.QUERY_LOG_PATH", Path(self._tmp.name) / "query_log.jsonl"),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def run_sql(self, sql: str):
        return sql_tool.run_analytics_sql(sql, requested_by="test", purpose="unit test")

    def test_the_whole_question_is_one_query(self):
        result = self.run_sql(
            "SELECT customer_name, amount_overdue_90_plus FROM v_receivables_overdue_by_customer "
            "WHERE amount_overdue_90_plus > 0 ORDER BY amount_overdue_90_plus DESC"
        )
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["rows"], [
            {"customer_name": "Alpha Boilers Ltd", "amount_overdue_90_plus": 50000.0},
            {"customer_name": "Delta Unmapped Pvt Ltd", "amount_overdue_90_plus": 7000.0},
        ])

    def test_a_bill_at_exactly_ninety_days_counts_and_eighty_nine_does_not(self):
        """The boundary the bill-wise ladder already uses: the '60-90' band
        is days < 90, so 90 itself is the first day of the 90+ bands."""
        rows = self.run_sql(
            "SELECT amount_outstanding, amount_overdue_90_plus FROM v_receivables_overdue_by_customer "
            "WHERE customer_name = 'Alpha Boilers Ltd'"
        )["rows"]
        self.assertEqual(rows, [{"amount_outstanding": 60000.0, "amount_overdue_90_plus": 50000.0}])

    def test_it_agrees_with_the_bill_wise_ageing_to_the_rupee(self):
        """A ready metric that disagrees with the detail it summarises is
        worse than no ready metric. Same store, both routes."""
        ready = self.run_sql(
            "SELECT SUM(amount_overdue_90_plus) AS t FROM v_receivables_overdue_by_customer"
        )["rows"][0]["t"]
        detail = self.run_sql(
            "SELECT SUM(amount_pending) AS t FROM v_outstanding_bills WHERE ageing_sort >= 4"
        )["rows"][0]["t"]
        self.assertEqual(ready, detail)
        self.assertEqual(ready, 57000.0)

    def test_the_deeper_bands_nest_inside_the_ninety_plus_figure(self):
        rows = self.run_sql(
            "SELECT customer_name, amount_overdue_90_plus, amount_overdue_180_plus, amount_overdue_360_plus "
            "FROM v_receivables_overdue_by_customer ORDER BY customer_name"
        )["rows"]
        for row in rows:
            self.assertGreaterEqual(row["amount_overdue_90_plus"], row["amount_overdue_180_plus"])
            self.assertGreaterEqual(row["amount_overdue_180_plus"], row["amount_overdue_360_plus"])
        self.assertEqual(rows[0]["amount_overdue_360_plus"], 30000.0)
        self.assertEqual(rows[1]["amount_overdue_180_plus"], 7000.0)
        self.assertEqual(rows[1]["amount_overdue_360_plus"], 0.0)

    def test_an_unresolved_party_keeps_its_own_name(self):
        names = {r["customer_name"] for r in self.run_sql(
            "SELECT customer_name FROM v_receivables_overdue_by_customer"
        )["rows"]}
        self.assertEqual(names, {"Alpha Boilers Ltd", "Delta Unmapped Pvt Ltd"})

    def test_the_bill_counts_are_reported_too(self):
        rows = self.run_sql(
            "SELECT bills, bills_overdue_90_plus, oldest_overdue_days FROM v_receivables_overdue_by_customer "
            "WHERE customer_name = 'Alpha Boilers Ltd'"
        )["rows"]
        self.assertEqual(rows, [{"bills": 3, "bills_overdue_90_plus": 2, "oldest_overdue_days": 400}])

    def test_the_dictionary_tells_the_model_this_is_the_one_query(self):
        view = ask_views.ASK_VIEWS_BY_NAME["v_receivables_overdue_by_customer"]
        notes = " ".join(view.notes)
        self.assertIn("v_receivables_overdue_by_customer", notes)
        self.assertIn("do not rebuild it", notes.lower())

    def test_the_dictionary_says_the_total_must_be_selected_not_hand_summed(self):
        """Observed live, 2026-12-15: the eleven rows were right and the
        headline total above them was Rs 17,830 short, because it was
        added up in prose rather than selected."""
        notes = " ".join(ask_views.ASK_VIEWS_BY_NAME["v_receivables_overdue_by_customer"].notes)
        self.assertIn("IF YOU QUOTE A TOTAL, SELECT IT", notes)
        self.assertIn("SUM(amount_overdue_90_plus)", notes)

    def test_the_total_is_available_in_the_same_query(self):
        rows = self.run_sql(
            "SELECT SUM(amount_overdue_90_plus) AS total_90_plus, COUNT(*) AS customers "
            "FROM v_receivables_overdue_by_customer WHERE amount_overdue_90_plus > 0"
        )["rows"]
        self.assertEqual(rows, [{"total_90_plus": 57000.0, "customers": 2}])


class TestTheCostDictionary(unittest.TestCase):
    """Owner requirement, 2026-12-15: the data dictionary must name
    tally_stock_valuation_rate - Tally's average cost - because it is the
    method behind every costed figure today, and the dictionary described
    only the two methods that produce nothing."""

    def setUp(self) -> None:
        self.cost_view = ask_views.ASK_VIEWS_BY_NAME["v_product_cost"]
        self.text = ask_views.data_dictionary_text()

    def test_the_method_actually_in_use_is_documented(self):
        self.assertIn("tally_stock_valuation_rate", self.cost_view.columns["cost_method"])
        self.assertIn("tally_stock_valuation_rate", self.text)

    def test_every_method_a_per_item_cost_can_carry_is_documented(self):
        """A method the dictionary names but the engine cannot produce
        would have the model explaining a figure that never appears - and
        the reverse, a method it CAN produce but the dictionary omits, is
        what this fix was for. The closed vocabulary also holds
        product_group_purchase_ledger and not_available, and neither can
        reach this view: the first is a product-GROUP figure, never a per
        item cost (nothing in resolve_unit_costs emits it), and the second
        means the item is ABSENT from the view entirely."""
        from agent_core.contribution.config import (
            METHOD_GROUP_LEDGER,
            METHOD_LANDED_TEMPLATE,
            METHOD_PURCHASE_LINE_WAVG,
            METHOD_TALLY_STOCK_RATE,
        )

        described = self.cost_view.columns["cost_method"]
        for method in (METHOD_TALLY_STOCK_RATE, METHOD_LANDED_TEMPLATE, METHOD_PURCHASE_LINE_WAVG):
            self.assertIn(method, described, method)
        self.assertNotIn(METHOD_GROUP_LEDGER, described)

    def test_the_duty_caveat_covers_the_method_that_is_actually_used(self):
        """The old caveat warned only about purchase_line_weighted_average
        - the method nothing uses - while every real figure came from
        Tally's rate, which excludes duty just the same."""
        notes = " ".join(self.cost_view.notes)
        self.assertIn("tally_stock_valuation_rate", notes)
        self.assertIn("customs duty", notes)
        self.assertIn("OVERSTATED", notes)

    def test_the_dictionary_says_a_tally_rate_figure_is_an_estimate(self):
        self.assertIn("estimate", self.cost_view.columns["is_estimate"].lower())
        self.assertIn(
            "estimate — cost from Tally average cost as of",
            self.cost_view.columns["is_estimate"],
        )

    def test_no_real_customer_name_is_generated_into_the_dictionary(self):
        """This text is rendered into reference/PERMABOT_DATA_DICTIONARY.md,
        which is committed and pushed. The branch-suffix example is made up
        on purpose (owner instruction, 2026-12-15)."""
        lowered = self.text.lower()
        for real_name in ("reliance industries", "bharat petroleum", "hindalco"):
            self.assertNotIn(real_name, lowered, real_name)
        self.assertIn("EXAMPLE CHEMICALS LIMITED - PLANT A", self.text)


class TestSystemPromptAssembly(unittest.TestCase):
    def test_md_is_given_the_sql_guidance_the_dictionary_and_the_answer_format(self):
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("ANSWERING DATA QUESTIONS WITH SQL", prompt)
        self.assertIn("v_sales_vouchers", prompt)
        self.assertIn("How calculated:", prompt)
        self.assertIn("General information — not from Permaweld data", prompt)

    def test_names_must_be_shown_exactly_as_tally_spells_them(self):
        """Owner requirement, 2026-12-15. The owner searches Tally for the
        name the answer printed; a tidied name is a name he cannot find,
        and two similar names merged into one is a wrong figure under a
        real customer's name."""
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("NAMES ARE WRITTEN EXACTLY AS TALLY SPELLS THEM", prompt)
        self.assertIn("NEVER MERGE TWO ENTITIES INTO ONE", prompt)
        for instruction in ("Do NOT tidy a name", "drop a branch or location suffix"):
            self.assertIn(instruction, prompt)

    def test_the_footer_is_the_same_on_every_answer_and_carries_the_cost_basis(self):
        """Owner requirement, 2026-12-15: one footer shape everywhere -
        plain words, the real data date, and the cost-basis sentence
        whenever a cost was used."""
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("THE SAME FOOTER ON EVERY ANSWER", prompt)
        self.assertIn("estimate — cost from Tally average cost as of <date>", prompt)
        self.assertIn("Data up to <the real latest voucher date>", prompt)
        self.assertIn("NO INTERNAL WORDING IN IT", prompt)

    def test_the_footer_rule_forbids_naming_a_view_in_it(self):
        """It used to ask for "<tables used>", which put v_sales_vouchers
        in front of the owner - contradicting the prompt's own rule that
        an answer never shows a table name."""
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertNotIn("How calculated: <tables used>", prompt)
        self.assertIn("<what you looked at, in plain words>", prompt)

    def test_the_prompt_forbids_hand_summing_a_total_into_the_answer(self):
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("EVERY TOTAL IS SELECTED, NEVER ADDED UP BY HAND", prompt)
        self.assertIn("ask for the SUM in the same query", prompt)

    def test_the_prompt_tells_the_model_to_pass_an_absolute_rate_as_a_rate(self):
        """"If the dollar goes to 90" must reach get_contribution as
        what_if_rate=90, not as a percentage the model rounded itself."""
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("what_if_rate", prompt)
        self.assertIn("never convert it to a percentage yourself", prompt)

    def test_the_prompt_names_the_cost_method_that_is_actually_in_use(self):
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("tally_stock_valuation_rate", prompt)
        self.assertIn("THIS IS THE METHOD BEHIND EVERY COSTED PRODUCT TODAY", prompt)

    def test_no_real_customer_name_is_used_as_an_example_in_the_prompt(self):
        """Owner instruction, 2026-12-15 - the branch-suffix example is
        made up, because this text is also rendered into a committed
        document."""
        from agent_core.llm.system_prompt import build_system_prompt

        lowered = build_system_prompt("md").lower()
        for real_name in ("reliance industries", "bharat petroleum", "hindalco"):
            self.assertNotIn(real_name, lowered, real_name)

    def test_a_role_without_the_tool_is_not_told_about_it(self):
        from agent_core.llm.system_prompt import build_system_prompt

        for role in ("desk1", "desk2", "desk3", "desk4"):
            with self.subTest(role=role):
                self.assertNotIn("ANSWERING DATA QUESTIONS WITH SQL", build_system_prompt(role))

    def test_the_prompt_forbids_showing_internal_wording(self):
        """Owner requirement 4 — no ids, tokens, or internal wording in an
        answer. The live diagnosis found all three leaking."""
        from agent_core.llm.service import MASKING_SYSTEM_PROMPT_NOTE
        from agent_core.llm.system_prompt import build_system_prompt

        prompt = build_system_prompt("md")
        self.assertIn("NEVER SHOW INTERNAL WORDING", prompt)
        self.assertIn("Never mention masking, tokens, placeholders", MASKING_SYSTEM_PROMPT_NOTE)

    def test_a_broken_analytics_store_does_not_take_the_assistant_offline(self):
        from agent_core.llm import system_prompt

        with patch("agent_core.analytics_store.sql_tool.list_queryable_tables", side_effect=RuntimeError("boom")):
            prompt = system_prompt.build_system_prompt("md")
        self.assertIn("Permaweld AI business intelligence assistant", prompt)
        self.assertNotIn("ANSWERING DATA QUESTIONS WITH SQL", prompt)


# ---------------------------------------------------------------------------
# 5. The golden eval
# ---------------------------------------------------------------------------
class TestGoldenEval(unittest.TestCase):
    def test_the_question_set_meets_the_owners_own_bar(self):
        from agent_core.analytics_store.eval_runner import load_questions

        cases = load_questions()
        self.assertGreaterEqual(len(cases), 60, "the owner asked for 60+ questions")
        languages = {case.get("language") for case in cases}
        self.assertEqual(languages, {"en", "hi", "hinglish"})
        ids = [case["id"] for case in cases]
        self.assertEqual(len(ids), len(set(ids)), "duplicate case ids")
        for case in cases:
            with self.subTest(case=case.get("id")):
                self.assertTrue(case.get("question"), "every case needs a real question")
                self.assertTrue(case.get("sql"), "every case needs the SQL that answers it")
                self.assertIsInstance(case.get("check"), dict, "every case needs an independent check")
        # All three fiscal years must genuinely be exercised.
        text = " ".join(str(case.get("sql")) + str(case.get("check")) for case in cases)
        for fiscal_year in ("2024-25", "2025-26", "2026-27"):
            self.assertIn(fiscal_year, text)

    def test_every_question_in_the_golden_set_passes(self):
        from agent_core.analytics_store.build import DEFAULT_DB_PATH
        from agent_core.analytics_store.eval_runner import run_golden_eval

        if not Path(str(DEFAULT_DB_PATH)).exists():
            self.skipTest("real analytics store not built on this machine")
        report = run_golden_eval()
        self.assertEqual(report.passed, report.total, "\n" + report.summary())


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
