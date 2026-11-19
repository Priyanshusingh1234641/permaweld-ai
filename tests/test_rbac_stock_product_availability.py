"""RBAC audit fix (2026-11-19, Fix 1) — utils/stock_loader.py::
get_product_availability() must return a quantity-only view (item, qty,
unit) for roles that build quotations/tenders (desk1/desk2 via
server/src/routes/stock.routes.ts) but must never see inventory value or
valuation. Distinct from get_product_list() (names only) and
get_stock_summary() (full valuation, md/desk4-only after this fix).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FASTAPI_ROOT = REPO_ROOT / "fastapi_service"
if str(FASTAPI_ROOT) not in sys.path:
    sys.path.insert(0, str(FASTAPI_ROOT))

import utils.stock_loader as stock_loader


def _df(rows):
    return pd.DataFrame(rows)


class TestGetProductAvailability(unittest.TestCase):
    def test_returns_item_qty_unit_only_no_value_field(self):
        df = _df([
            {"product_name": "Widget A", "current_stock": 12.0, "size": "15mm", "category": "OMEGA", "value": 999.0},
        ])
        with patch.object(stock_loader, "load_stock_data", return_value=df):
            result = stock_loader.get_product_availability()

        self.assertEqual(result, [{"item": "Widget A", "qty": 12.0, "unit": "15mm"}])
        for row in result:
            self.assertNotIn("value", row)
            self.assertEqual(set(row.keys()), {"item", "qty", "unit"})

    def test_falls_back_to_pack_when_size_missing(self):
        df = _df([{"product_name": "Widget B", "current_stock": 5.0, "size": None, "pack": "5 KG", "category": "OMEGA"}])
        with patch.object(stock_loader, "load_stock_data", return_value=df):
            result = stock_loader.get_product_availability()

        self.assertEqual(result, [{"item": "Widget B", "qty": 5.0, "unit": "5 KG"}])

    def test_category_filter_matches_get_product_list(self):
        df = _df([
            {"product_name": "A", "current_stock": 1.0, "size": "", "category": "OMEGA"},
            {"product_name": "B", "current_stock": 2.0, "size": "", "category": "MAGNA"},
        ])
        with patch.object(stock_loader, "load_stock_data", return_value=df):
            result = stock_loader.get_product_availability(category="magna")

        self.assertEqual(result, [{"item": "B", "qty": 2.0, "unit": ""}])

    def test_dedupes_by_product_name_keeping_first_row(self):
        df = _df([
            {"product_name": "Widget C", "current_stock": 3.0, "size": "10mm", "category": "OMEGA"},
            {"product_name": "Widget C", "current_stock": 999.0, "size": "WRONG", "category": "OMEGA"},
        ])
        with patch.object(stock_loader, "load_stock_data", return_value=df):
            result = stock_loader.get_product_availability()

        self.assertEqual(result, [{"item": "Widget C", "qty": 3.0, "unit": "10mm"}])

    def test_empty_dataframe_returns_empty_list(self):
        with patch.object(stock_loader, "load_stock_data", return_value=pd.DataFrame()):
            result = stock_loader.get_product_availability()

        self.assertEqual(result, [])

    def test_missing_product_name_column_returns_empty_list(self):
        with patch.object(stock_loader, "load_stock_data", return_value=_df([{"current_stock": 1.0}])):
            result = stock_loader.get_product_availability()

        self.assertEqual(result, [])


class TestProductsAvailabilityRoute(unittest.TestCase):
    """fastapi_service/routers/stock.py::products_availability() — the
    GET /stock/products/availability route Express's stock.routes.ts
    calls for desk1/desk2. Must echo get_product_availability() rows
    verbatim and attach the shared report_date, never total_value."""

    def test_route_shape_has_no_value_field(self):
        import routers.stock as stock_router

        with patch.object(stock_router, "get_or_set", lambda key, ttl, loader: (loader(), False)), \
             patch("utils.stock_loader.get_product_availability", return_value=[{"item": "X", "qty": 1.0, "unit": "Nos"}]), \
             patch("utils.stock_loader.get_stock_quantity_freshness", return_value={"report_date": "2026-11-19", "status": "ok"}):
            result = stock_router.products_availability()

        self.assertEqual(result, {"products": [{"item": "X", "qty": 1.0, "unit": "Nos"}], "reportDate": "2026-11-19"})
        self.assertNotIn("total_value", str(result))


if __name__ == "__main__":
    unittest.main()
