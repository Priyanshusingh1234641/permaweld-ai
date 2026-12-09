"""A blank quantity cell returned HTTP 500 from the customer-360 API.

agent_core/customer_history/timeline.py built its numeric fields with
`float(x or 0) or None` in eight places. That idiom silently lets NaN
through, because NaN is TRUTHY in Python:

    float("nan") or 0   -> nan   (not 0)
    nan or None         -> nan   (not None)

so the `or None` only ever caught a real zero. A pandas column with a
blank cell yields NaN, so such a row put a raw NaN into the API response
and json.dumps() rejected it:

    ValueError: Out of range float values are not JSON compliant: nan

Confirmed live 2026-12-09: GET /customer-identity/360/
cust_0c6c93bbbb1a492b returned 500 with exactly 4 NaN values (one
products_purchased.total_quantity, one recent_activity.quantity, two
historical_activity_timeline.quantity), which also broke the
/learning-intelligence page. cust_a2fcdd480bfc1ea2, whose rows have no
blank quantities, returned 200 -- which is why this went unnoticed.

Hermetic: exercises the pure helper and asserts strict JSON
serialisability. No network, no data store, no Tally.
"""
from __future__ import annotations

import json
import math
import unittest

from agent_core.customer_history.timeline import _num


class TestNumIsJsonSafe(unittest.TestCase):
    # ── the bug ──────────────────────────────────────────────────────

    def test_nan_becomes_none(self):
        """The regression. NaN is truthy, so the old idiom passed it on."""
        self.assertIsNone(_num(float("nan")))

    def test_the_old_idiom_really_did_let_nan_through(self):
        """Pins WHY this happened, so the reasoning survives in code."""
        nan = float("nan")
        leaked = float(nan or 0) or None
        self.assertTrue(math.isnan(leaked), "the old expression yields NaN, not None")

    def test_positive_and_negative_infinity_become_none(self):
        """json.dumps() emits a non-standard `Infinity` literal that
        strict parsers reject, so Inf is unsafe for the same reason."""
        self.assertIsNone(_num(float("inf")))
        self.assertIsNone(_num(float("-inf")))

    def test_a_payload_containing_nan_is_strict_json_serialisable_after_coercion(self):
        payload = {"quantity": _num(float("nan")), "amount": _num(1234.5)}
        json.dumps(payload, allow_nan=False)  # must not raise
        self.assertEqual(payload, {"quantity": None, "amount": 1234.5})

    def test_a_raw_nan_payload_is_what_fastapi_choked_on(self):
        """Shows the failure the fix prevents, so the test documents the
        actual 500 rather than only the happy path."""
        with self.assertRaises(ValueError):
            json.dumps({"quantity": float("nan")}, allow_nan=False)

    # ── behaviour that must NOT change ───────────────────────────────

    def test_zero_still_becomes_none(self):
        """These fields mean "not recorded", and the downstream
        aggregates already treat None that way -- so the previous
        behaviour of every call site is preserved exactly."""
        self.assertIsNone(_num(0))
        self.assertIsNone(_num(0.0))
        self.assertIsNone(_num("0"))

    def test_none_stays_none(self):
        self.assertIsNone(_num(None))

    def test_a_real_number_is_returned_as_a_float(self):
        self.assertEqual(_num(1500), 1500.0)
        self.assertEqual(_num("2500.75"), 2500.75)
        self.assertEqual(_num(-99.5), -99.5)
        self.assertIsInstance(_num(7), float)

    def test_unparseable_text_becomes_none_rather_than_raising(self):
        self.assertIsNone(_num("not a number"))
        self.assertIsNone(_num(""))
        self.assertIsNone(_num([]))

    def test_a_pandas_na_value_becomes_none(self):
        import pandas as pd

        self.assertIsNone(_num(pd.NA))
        self.assertIsNone(_num(pd.NaT))
        self.assertIsNone(_num(float(pd.Series([float("nan")]).iloc[0])))


class TestEveryTimelineNumericFieldUsesTheHelper(unittest.TestCase):
    def test_no_call_site_still_uses_the_unsafe_idiom(self):
        """Guards all eight sites at once: if someone reintroduces
        `float(x or 0) or None`, this fails."""
        from pathlib import Path

        import agent_core.customer_history.timeline as mod

        source = Path(mod.__file__).read_text(encoding="utf-8")
        # the helper's own docstring quotes the idiom, so strip docstrings
        # by checking only lines that look like dict-field assignments
        offenders = [
            line.strip()
            for line in source.splitlines()
            if "or 0) or None" in line and line.strip().startswith('"')
        ]
        self.assertEqual(offenders, [], f"unsafe numeric coercion still present: {offenders}")


if __name__ == "__main__":
    unittest.main()
