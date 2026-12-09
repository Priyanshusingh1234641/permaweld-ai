"""A transient Tally blip must not cost a whole scheduled sync.

Two real incidents on 2026-12-09, both caused by TallyPrime's HTTP
server being single-worker and momentarily busy (another sync mid-run):

1. `is_tally_running()` — one plain GET, timeout 3 s, any failure =
   False. stock_master_sync started 05:00:00.78 UTC and gave up at
   05:00:03.95 (exactly on the timeout) with "Tally HTTP server is not
   reachable", while a Balance Sheet request succeeded against that same
   Tally 12 s later at 05:00:16. Tally was never down; a whole day's
   stock + outstanding snapshot was skipped.

2. `verify_target_company()` — `get_company_name()` collapses a
   LINEERROR, an empty name AND any raised exception into the single
   literal string "Unknown Company". A timeout therefore looks exactly
   like "a company called Unknown Company is open", and
   verify_target_company() reported it as a definitive mismatch, which
   every sync entry point treats as "stop, write nothing". Reproduced
   twice, both on the first request of a freshly-started process; an
   immediate 8-probe re-check succeeded 8/8.

Hermetic: no network, no Tally, no data store. Sleeps are patched out.
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

import utils.tally_company as tally_company
import utils.tally_connector as tally_connector
from utils.tally_company import CompanyMismatchError, verify_target_company

CONFIGURED = (
    '[{"name": "Permaweld Private Limited 2025-2026", "from": "2025-04-01", "to": "2026-03-31"}, '
    '{"name": "Permaweld Private Limited 2026-27", "from": "2026-04-01", "to": null}]'
)
REAL = "Permaweld Private Limited 2026-27"


class _NoSleep:
    """Patches out both modules' sleeps so a retry test is instant."""

    def __enter__(self):
        self._a = patch.object(tally_company.time, "sleep", lambda *_: None)
        self._b = patch.object(tally_connector.time, "sleep", lambda *_: None)
        self._a.start()
        self._b.start()
        return self

    def __exit__(self, *exc):
        self._a.stop()
        self._b.stop()
        return False


# ── 1. is_tally_running ──────────────────────────────────────────────


class TestIsTallyRunningRetriesATransientFailure(unittest.TestCase):
    def test_a_healthy_server_is_still_one_plain_get(self):
        """The unchanged happy path — measured live at 8-28 ms, so a
        reachable Tally must never pay for the retry."""
        with patch.object(tally_connector.requests, "get") as mock_get:
            mock_get.return_value.status_code = 200
            self.assertTrue(tally_connector.is_tally_running("localhost", 9000))
            mock_get.assert_called_once()
            self.assertEqual(mock_get.call_args.kwargs.get("timeout"), 3)

    def test_a_single_timeout_no_longer_reports_tally_down(self):
        """The 05:00:03.95 incident: first probe times out, Tally is fine."""
        with _NoSleep(), patch.object(tally_connector.requests, "get") as mock_get:
            ok = type("R", (), {"status_code": 200})()
            mock_get.side_effect = [TimeoutError("timed out"), ok]
            self.assertTrue(tally_connector.is_tally_running("localhost", 9000))
            self.assertEqual(mock_get.call_count, 2)

    def test_a_non_200_is_also_retried(self):
        with _NoSleep(), patch.object(tally_connector.requests, "get") as mock_get:
            bad = type("R", (), {"status_code": 503})()
            ok = type("R", (), {"status_code": 200})()
            mock_get.side_effect = [bad, ok]
            self.assertTrue(tally_connector.is_tally_running("localhost", 9000))

    def test_a_genuinely_dead_tally_still_reports_down(self):
        """Retrying must not turn a real outage into a false positive."""
        with _NoSleep(), patch.object(tally_connector.requests, "get") as mock_get:
            mock_get.side_effect = ConnectionError("refused")
            self.assertFalse(tally_connector.is_tally_running("localhost", 9000))
            self.assertEqual(mock_get.call_count, 3)


# ── 2. verify_target_company ─────────────────────────────────────────


class TestVerifyTargetCompanyRetriesTheUnknownSentinel(unittest.TestCase):
    def setUp(self):
        self._env = patch.dict("os.environ", {"TALLY_COMPANIES": CONFIGURED})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_unknown_company_then_the_real_name_verifies(self):
        """The reproduced incident: one blip, then the truth."""
        answers = iter(["Unknown Company", REAL])
        with _NoSleep():
            self.assertEqual(verify_target_company(lambda: next(answers)), REAL)

    def test_a_raised_exception_is_retried_not_fatal(self):
        calls = {"n": 0}

        def flaky():
            calls["n"] += 1
            if calls["n"] == 1:
                raise TimeoutError("read timed out")
            return REAL

        with _NoSleep():
            self.assertEqual(verify_target_company(flaky), REAL)
        self.assertEqual(calls["n"], 2)

    def test_an_empty_answer_is_retried(self):
        answers = iter(["", REAL])
        with _NoSleep():
            self.assertEqual(verify_target_company(lambda: next(answers)), REAL)

    def test_persistent_unknown_company_still_raises(self):
        """Retrying must not mask a Tally that really has no company."""
        with _NoSleep():
            with self.assertRaises(CompanyMismatchError) as ctx:
                verify_target_company(lambda: "Unknown Company")
        self.assertEqual(ctx.exception.actual, "Unknown Company")

    def test_a_real_but_unconfigured_company_fails_immediately(self):
        """A named company that simply isn't configured is a GENUINE
        mismatch — it must not be retried, because retrying only delays
        a correct and actionable error."""
        calls = {"n": 0}

        def other():
            calls["n"] += 1
            return "Some Other Pvt Ltd"

        with _NoSleep():
            with self.assertRaises(CompanyMismatchError):
                verify_target_company(other)
        self.assertEqual(calls["n"], 1, "a real wrong company must fail on the first attempt")

    def test_a_good_first_answer_makes_exactly_one_call(self):
        calls = {"n": 0}

        def good():
            calls["n"] += 1
            return REAL

        self.assertEqual(verify_target_company(good), REAL)
        self.assertEqual(calls["n"], 1)

    def test_the_restore_renamed_company_still_verifies_through_a_blip(self):
        """The two fixes must compose: a transient blip followed by
        Tally's post-restore display name still resolves to the stable
        canonical identity."""
        answers = iter(["Unknown Company", f"{REAL} (Schedule Backup)"])
        with _NoSleep():
            self.assertEqual(verify_target_company(lambda: next(answers)), REAL)


if __name__ == "__main__":
    unittest.main()
