"""Inventory Intelligence Agent — Phase 3.

Reuses existing inventory logic (utils/stock_loader.py, forecasting.py,
data/permaweld.db) rather than duplicating it — see
INVENTORY_AGENT_CAPABILITY_REPORT.md for the full source audit and the
real-vs-estimated/fresh-vs-stale labeling every field below follows.

READ ONLY. This agent never calls utils/stock_loader.update_stock_dispatch()
(the one write function in that module) or any other mutating function. It
never creates purchase orders, never contacts suppliers, never changes stock
quantities. Every recommendation is a plain suggestion string, never an
executed action.

Imports of utils.stock_loader / forecasting are lazy (inside run(), via the
shared _shared_inventory_data module), matching the pattern established by
FinancialAgent and the Tally adapter.
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent
from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

MODES = {
    "SUMMARY",
    "LOW_STOCK",
    "EXCESS_STOCK",
    "STOCK_VALUE",
    "MOVEMENT_ANALYSIS",
    "SLOW_MOVING",
    "FAST_MOVING",
    "FORECAST",
    "REORDER_RECOMMENDATIONS",
}
DEFAULT_MODES = ["SUMMARY", "LOW_STOCK", "SLOW_MOVING", "REORDER_RECOMMENDATIONS"]


class InventoryAgent(BaseAgent):
    agent_id = "inventory_agent"
    agent_name = "Inventory Intelligence Agent"
    description = (
        "Read-only inventory analysis built on utils/stock_loader.py (live "
        "stock + dispatch data), forecasting.py (demand estimate), and "
        "data/permaweld.db (stock value, stale). Never modifies stock, "
        "never creates purchase orders."
    )

    def validate_input(self, context: AgentContext) -> list[str]:
        errors: list[str] = []
        modes = context.get("modes")
        if modes is not None:
            if not isinstance(modes, list) or not all(isinstance(m, str) for m in modes):
                errors.append("input_data['modes'], if provided, must be a list of strings")
            else:
                unknown = set(modes) - MODES
                if unknown:
                    errors.append(f"unknown modes requested: {sorted(unknown)}")
        return errors

    def run(self, context: AgentContext) -> AgentResult:
        modes = context.get("modes") or DEFAULT_MODES

        data: dict[str, Any] = {}
        findings: list[dict[str, Any]] = []
        errors: list[str] = []
        risk_level = RiskLevel.LOW

        summary = self._safe_call("stock_summary", errors, self._load_summary)
        combined_df = self._safe_call("combined_stock_df", errors, self._load_combined_df)
        dispatch_totals = self._safe_call("dispatch_totals", errors, self._load_dispatch_totals) or {}

        if "SUMMARY" in modes:
            data["summary"] = self._build_summary(summary)

        if "LOW_STOCK" in modes:
            low_stock_findings, risk_level = self._check_low_stock(summary, findings, risk_level)

        if "EXCESS_STOCK" in modes:
            data["excess_stock"] = self._excess_stock(combined_df, dispatch_totals)

        if "STOCK_VALUE" in modes:
            data["stock_value"] = self._stock_value()

        if "MOVEMENT_ANALYSIS" in modes:
            data["movement_analysis"] = self._movement_analysis()

        if "SLOW_MOVING" in modes:
            data["slow_moving"] = self._slow_moving(combined_df, dispatch_totals)

        if "FAST_MOVING" in modes:
            data["fast_moving"] = self._fast_moving(dispatch_totals)

        if "FORECAST" in modes:
            data["forecast"] = self._forecast()

        if "REORDER_RECOMMENDATIONS" in modes:
            data["reorder_recommendations"] = self._reorder_recommendations(summary, combined_df, dispatch_totals)

        recommendations = self._generate_recommendations(findings, data)

        status = AgentStatus.SUCCESS if not errors else (
            AgentStatus.PARTIAL if data else AgentStatus.FAILED
        )
        summary_text = self._build_summary_text(status, findings, errors)

        return AgentResult(
            status=status,
            summary=summary_text,
            data=data,
            findings=findings,
            recommendations=recommendations,
            actions=[],
            risk_level=risk_level,
            requires_approval=False,
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Data loading
    # ------------------------------------------------------------------

    @staticmethod
    def _load_summary() -> dict:
        from agent_core.agents._shared_inventory_data import load_stock_summary

        return load_stock_summary()

    @staticmethod
    def _load_combined_df():
        from agent_core.agents._shared_inventory_data import load_combined_stock_df

        return load_combined_stock_df()

    @staticmethod
    def _load_dispatch_totals() -> dict[str, float]:
        from agent_core.agents._shared_inventory_data import compute_dispatch_totals_by_product

        return compute_dispatch_totals_by_product()

    def _safe_call(self, label: str, errors: list[str], fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}: {exc}")
            return None

    # ------------------------------------------------------------------
    # Modes
    # ------------------------------------------------------------------

    @staticmethod
    def _build_summary(summary: dict | None) -> dict[str, Any]:
        if summary is None:
            return {"status": "DATA_NOT_AVAILABLE"}
        return {
            "data_quality": "real",
            "total_products": summary.get("total_products", 0),
            "low_stock": summary.get("low_stock", 0),
            "out_of_stock": summary.get("out_of_stock", 0),
            "categories": list(summary.get("categories", {}).keys()),
        }

    @staticmethod
    def _check_low_stock(summary: dict | None, findings: list[dict], risk_level: RiskLevel) -> tuple[list[dict], RiskLevel]:
        if summary is None:
            return findings, risk_level
        out_of_stock = summary.get("out_of_stock", 0)
        low_stock = summary.get("low_stock", 0)
        new_risk = risk_level
        if out_of_stock >= DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD:
            findings.append({
                "type": "out_of_stock_high",
                "severity": "high",
                "message": f"{out_of_stock} products are fully out of stock.",
                "value": out_of_stock,
                "threshold": DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD,
            })
            new_risk = RiskLevel.HIGH
        elif low_stock >= DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD:
            findings.append({
                "type": "low_stock_elevated",
                "severity": "medium",
                "message": f"{low_stock} products are low on stock.",
                "value": low_stock,
                "threshold": DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD,
            })
            if new_risk == RiskLevel.LOW:
                new_risk = RiskLevel.MEDIUM
        return findings, new_risk

    @staticmethod
    def _excess_stock(combined_df, dispatch_totals: dict[str, float]) -> dict[str, Any]:
        if combined_df is None or combined_df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}
        import pandas as pd

        df = combined_df.copy()
        # MASTER TASK v3, Item 6 (2026-11-10): service items (surveys,
        # audits, demo, maintenance charges) are not physical inventory
        # and must never be flagged as "excess stock" — this df carries
        # is_service_item on the Tally path.
        if "is_service_item" in df.columns:
            df = df[~df["is_service_item"]]
        df["current_stock"] = pd.to_numeric(df["current_stock"], errors="coerce").fillna(0)
        df["dispatched_qty"] = df["product_name"].map(dispatch_totals).fillna(0)
        excess = df[
            (df["current_stock"] >= DEFAULT_THRESHOLDS.EXCESS_STOCK_MIN_UNITS)
            & (df["dispatched_qty"] == 0)
        ].sort_values("current_stock", ascending=False)
        return {
            "data_quality": "heuristic",
            "definition": (
                f"current_stock >= {DEFAULT_THRESHOLDS.EXCESS_STOCK_MIN_UNITS:.0f} units AND "
                "zero recorded dispatches in the movement log — not a formal excess-inventory "
                "model (no max-stock/reorder-ceiling reference exists in the source data)"
            ),
            "count": len(excess),
            "products": [
                {"product": r["product_name"], "category": r["category"], "current_stock": r["current_stock"]}
                for _, r in excess.head(20).iterrows()
            ],
        }

    @staticmethod
    def _stock_value() -> dict[str, Any]:
        # Owner decision (2026-11-05) — Tally-only mode. Real, fresh
        # value straight from Tally (same source utils.stock_loader now
        # uses) instead of the ~107-day-stale SQLite snapshot. Falls
        # back to that stale snapshot only if Tally has no stock data
        # at all (never silently invented either way).
        from agent_core.agents._shared_inventory_data import (
            load_stock_value_from_sqlite,
            load_stock_value_from_tally,
            stock_sqlite_freshness_warning,
            stock_value_tally_data_as_of,
        )

        result = load_stock_value_from_tally()
        if result is not None:
            return {
                "data_quality": "real",
                "source": "Tally stock_item_current (closing_value)",
                "total_value": result["total_value"],
                "row_count": result["row_count"],
                "by_category": result["by_category"],
                "tally_data_as_of": stock_value_tally_data_as_of(),
            }

        result = load_stock_value_from_sqlite()
        if result is None:
            return {"status": "DATA_NOT_AVAILABLE", "reason": "No Tally stock data and data/permaweld.db unreachable or empty"}
        return {
            "data_quality": "real",
            "source": "data/permaweld.db (SQLite, Tally-derived) — the only source with a value field; "
                       "the live Excel stock source has none",
            "total_value": result["total_value"],
            "row_count": result["row_count"],
            "by_category": result["by_category"],
            "freshness_warning": stock_sqlite_freshness_warning(),
        }

    @staticmethod
    def _movement_analysis() -> dict[str, Any]:
        from agent_core.agents._shared_inventory_data import load_dispatch_df

        df = load_dispatch_df()
        if df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}
        import pandas as pd

        dates = pd.to_datetime(df["inv_date"], errors="coerce")
        qty = pd.to_numeric(df["qty"], errors="coerce").fillna(0)
        return {
            "data_quality": "real",
            "total_dispatches": len(df),
            "unique_products_moved": int(df["product"].nunique()),
            "total_quantity_dispatched": float(qty.sum()),
            "date_range": {
                "from": str(dates.min().date()) if dates.notna().any() else None,
                "to": str(dates.max().date()) if dates.notna().any() else None,
            },
        }

    @staticmethod
    def _slow_moving(combined_df, dispatch_totals: dict[str, float]) -> dict[str, Any]:
        if combined_df is None or combined_df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}
        import pandas as pd

        df = combined_df.copy()
        df["current_stock"] = pd.to_numeric(df["current_stock"], errors="coerce").fillna(0)
        no_movement = df[
            (df["current_stock"] > 0) & (~df["product_name"].isin(dispatch_totals.keys()))
        ].sort_values("current_stock", ascending=False)
        return {
            "data_quality": "real",
            "caveat": (
                "'No recorded movement' reflects the 115-row dispatch log's ~3-month "
                "coverage window, not proof of zero real-world demand outside it."
            ),
            "count": len(no_movement),
            "products": [
                {"product": r["product_name"], "category": r["category"], "current_stock": r["current_stock"]}
                for _, r in no_movement.head(20).iterrows()
            ],
        }

    @staticmethod
    def _fast_moving(dispatch_totals: dict[str, float]) -> dict[str, Any]:
        if not dispatch_totals:
            return {"status": "DATA_NOT_AVAILABLE"}
        ranked = sorted(dispatch_totals.items(), key=lambda kv: kv[1], reverse=True)[:20]
        return {
            "data_quality": "real",
            "top_products": [{"product": p, "total_dispatched_qty": q} for p, q in ranked],
        }

    @staticmethod
    def _forecast() -> dict[str, Any]:
        from agent_core.agents._shared_inventory_data import load_demand_forecast, stock_sqlite_freshness_warning

        df = load_demand_forecast()
        if df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}
        return {
            "data_quality": "estimated",
            "caveat": (
                "forecasting.py's demand estimate is a fixed formula "
                "(value * 0.15 / (rate+1)), not derived from real historical "
                "dispatch velocity. Source table is stale — see freshness_warning."
            ),
            "freshness_warning": stock_sqlite_freshness_warning(),
            "urgent_restock_count": int((df["urgency"] == "🚨 URGENT").sum()) if "urgency" in df.columns else None,
            "products": df.head(20).to_dict("records"),
        }

    @staticmethod
    def _reorder_recommendations(summary: dict | None, combined_df, dispatch_totals: dict[str, float]) -> dict[str, Any]:
        if combined_df is None or combined_df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}
        import pandas as pd

        df = combined_df.copy()
        # MASTER TASK v3, Item 6 (2026-11-10): reorder recommendations are
        # a physical-stock concept — a service item showing "out of stock"
        # is meaningless and must never generate a reorder candidate.
        if "is_service_item" in df.columns:
            df = df[~df["is_service_item"]]
        df["current_stock"] = pd.to_numeric(df["current_stock"], errors="coerce").fillna(0)
        out_of_stock = df[df["current_stock"] <= 0]
        has_recent_activity = out_of_stock["product_name"].isin(dispatch_totals.keys())
        strong_candidates = out_of_stock[has_recent_activity]
        weak_candidates = out_of_stock[~has_recent_activity]
        return {
            "data_quality": "derived",
            "definition": (
                "STRONG: out of stock AND has real recent dispatch activity in the movement log. "
                "WEAK: out of stock but no recorded recent activity (reorder need less certain)."
            ),
            "strong_candidates": strong_candidates["product_name"].head(20).tolist(),
            "weak_candidates": weak_candidates["product_name"].head(20).tolist(),
        }

    # ------------------------------------------------------------------

    @staticmethod
    def _generate_recommendations(findings: list[dict], data: dict[str, Any]) -> list[str]:
        recs: list[str] = []
        for f in findings:
            if f["type"] == "out_of_stock_high":
                recs.append("Review out-of-stock products for reorder — prioritize STRONG candidates with recent dispatch activity.")
            elif f["type"] == "low_stock_elevated":
                recs.append("Review low-stock products for reorder planning.")
        excess = data.get("excess_stock", {})
        if isinstance(excess, dict) and excess.get("count", 0) > 0:
            recs.append(f"{excess['count']} product(s) show high stock with no recorded movement — review for excess inventory.")
        return recs

    @staticmethod
    def _build_summary_text(status: AgentStatus, findings: list[dict], errors: list[str]) -> str:
        if status == AgentStatus.FAILED:
            return "Inventory Agent could not retrieve any data: " + "; ".join(errors)
        high = [f for f in findings if f.get("severity") == "high"]
        if high:
            return f"Inventory analysis complete — {len(high)} high-severity finding(s): " + \
                "; ".join(f["message"] for f in high)
        if status == AgentStatus.PARTIAL:
            return "Inventory analysis partially complete — some sources were unavailable: " + "; ".join(errors)
        return "Inventory analysis complete — no high-severity findings."
