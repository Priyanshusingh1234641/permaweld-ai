"""RBAC audit fix (2026-11-19, Fix 5) — fastapi_service/routers/
forecasting.py::ai_summary() used to recompute revenue/risks/demand AND
re-run the real Claude call on EVERY single GET (~30-35s observed live,
every time, with no way to get a prior result back quickly). Now cached
(6h TTL) with a `generatedAt` timestamp travelling inside the cached
value itself, and `regenerate=true` bypasses the cache outright.
"""
from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FASTAPI_ROOT = REPO_ROOT / "fastapi_service"
if str(FASTAPI_ROOT) not in sys.path:
    sys.path.insert(0, str(FASTAPI_ROOT))


def _run(coro):
    return asyncio.run(coro)


class TestAiSummaryCaching(unittest.TestCase):
    def setUp(self):
        import routers.forecasting as forecasting_router

        self.forecasting_router = forecasting_router
        # Clean slate for this one cache key before every test — the
        # real services/cache.py store is module-level/shared.
        forecasting_router.invalidate("forecasting:ai-summary")

    def tearDown(self):
        self.forecasting_router.invalidate("forecasting:ai-summary")

    def _mocks(self, summary_text="a real strategic summary"):
        return (
            patch("forecasting.forecast_next_month_revenue", return_value={"next_month_revenue": 100}),
            patch("forecasting.analyze_business_risks", return_value=[]),
            patch("forecasting.predict_stock_demand", return_value=None),
            patch("forecasting.get_ai_forecast", return_value=summary_text),
        )

    def test_first_call_computes_and_returns_a_generatedAt_timestamp(self):
        m1, m2, m3, m4 = self._mocks()
        with m1, m2, m3, m4 as mock_ai:
            result = _run(self.forecasting_router.ai_summary())

        self.assertEqual(result["summary"], "a real strategic summary")
        self.assertIn("generatedAt", result)
        self.assertIsInstance(result["generatedAt"], str)
        mock_ai.assert_called_once()

    def test_second_call_within_ttl_is_served_from_cache_never_recomputing(self):
        m1, m2, m3, m4 = self._mocks()
        with m1, m2, m3, m4 as mock_ai:
            first = _run(self.forecasting_router.ai_summary())
            second = _run(self.forecasting_router.ai_summary())

        self.assertEqual(first, second)  # same summary AND same generatedAt
        mock_ai.assert_called_once()  # the real (mocked) LLM call ran exactly once, not twice

    def test_regenerate_true_bypasses_the_cache_and_produces_a_new_generatedAt(self):
        m1, m2, m3, m4 = self._mocks("first summary")
        with m1, m2, m3, m4:
            first = _run(self.forecasting_router.ai_summary())

        m1b, m2b, m3b, m4b = self._mocks("second, regenerated summary")
        with m1b, m2b, m3b, m4b as mock_ai2:
            second = _run(self.forecasting_router.ai_summary(regenerate=True))

        self.assertEqual(second["summary"], "second, regenerated summary")
        self.assertNotEqual(first["summary"], second["summary"])
        mock_ai2.assert_called_once()  # regenerate really did call the LLM again, not served stale cache

    def test_regenerate_false_default_does_not_bypass_an_existing_cache_entry(self):
        m1, m2, m3, m4 = self._mocks("cached summary")
        with m1, m2, m3, m4:
            _run(self.forecasting_router.ai_summary())

        m1b, m2b, m3b, m4b = self._mocks("should never be returned")
        with m1b, m2b, m3b, m4b as mock_ai2:
            result = _run(self.forecasting_router.ai_summary(regenerate=False))

        self.assertEqual(result["summary"], "cached summary")
        mock_ai2.assert_not_called()


if __name__ == "__main__":
    unittest.main()
