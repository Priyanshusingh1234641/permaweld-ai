"""Forecasting Agent — Phase 4.

A thin, honest wrapper over the EXISTING forecasting.py functions (see
FORECASTING_CAPABILITY_AUDIT.md for the full audit) — forecasting.py itself
is NOT rewritten, per instructions ("Do NOT rewrite forecasting.py unless
absolutely necessary" — nothing found this phase required it).

Built as a BaseAgent subclass in agent_core/agents/ (not
agent_core/adapters/) because there is no existing "Agent" class to wrap
here — forecasting.py is a plain function module, so this follows the same
fresh-BaseAgent-subclass pattern as FinancialAgent/InventoryAgent, not the
TallyAgentAdapter pattern (which wraps an existing agent CLASS).

Every result explicitly reports: method, data_period, data_freshness,
confidence/reliability, and limitations — per Phase 4's "Forecast
Confidence" requirement. No forecast is ever presented as a guaranteed
prediction. Stale sources are labeled STALE_DATA; formula-based (not
real-velocity) estimates are labeled HEURISTIC_FORECAST.

READ ONLY. Never writes anywhere, never sets requires_approval.
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent

CAPABILITIES = {"SALES_FORECAST", "DEMAND_FORECAST", "INVENTORY_FORECAST", "TREND_PROJECTION"}
DEFAULT_CAPABILITIES = ["SALES_FORECAST", "DEMAND_FORECAST", "TREND_PROJECTION"]


class ForecastingAgent(BaseAgent):
    agent_id = "forecasting_agent"
    agent_name = "Forecasting Agent"
    description = (
        "Read-only wrapper over forecasting.py's real functions. Labels "
        "every forecast's method, data period, freshness, confidence, and "
        "limitations explicitly — never presents an estimate as guaranteed."
    )

    def validate_input(self, context: AgentContext) -> list[str]:
        errors: list[str] = []
        capabilities = context.get("capabilities")
        if capabilities is not None:
            if not isinstance(capabilities, list) or not all(isinstance(c, str) for c in capabilities):
                errors.append("input_data['capabilities'], if provided, must be a list of strings")
            else:
                unknown = set(capabilities) - CAPABILITIES
                if unknown:
                    errors.append(f"unknown capabilities requested: {sorted(unknown)}")
        return errors

    def run(self, context: AgentContext) -> AgentResult:
        capabilities = context.get("capabilities") or DEFAULT_CAPABILITIES

        data: dict[str, Any] = {}
        findings: list[dict[str, Any]] = []
        errors: list[str] = []
        risk_level = RiskLevel.LOW

        if "SALES_FORECAST" in capabilities:
            data["sales_forecast"] = self._sales_forecast(errors)

        if "DEMAND_FORECAST" in capabilities:
            data["demand_forecast"] = self._demand_forecast(errors)

        if "INVENTORY_FORECAST" in capabilities:
            data["inventory_forecast"] = self._inventory_forecast(errors)

        if "TREND_PROJECTION" in capabilities:
            trend_findings, risk_level = self._trend_projection(data, errors, risk_level)
            findings.extend(trend_findings)

        recommendations = self._generate_recommendations(findings)

        status = AgentStatus.SUCCESS if not errors else (
            AgentStatus.PARTIAL if data else AgentStatus.FAILED
        )
        summary = self._build_summary(status, data, findings, errors)

        return AgentResult(
            status=status,
            summary=summary,
            data=data,
            findings=findings,
            recommendations=recommendations,
            actions=[],
            risk_level=risk_level,
            requires_approval=False,
            errors=errors,
        )

    # ------------------------------------------------------------------

    def _sales_forecast(self, errors: list[str]) -> dict[str, Any]:
        try:
            from forecasting import forecast_next_month_revenue
            from agent_core.agents._shared_financial_data import forecast_freshness_warning

            result = forecast_next_month_revenue()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"sales_forecast: {exc}")
            return {"status": "DATA_NOT_AVAILABLE"}

        if not result or result.get("forecast", 0) == 0:
            return {"status": "DATA_NOT_AVAILABLE", "reason": "insufficient chronological history"}

        freshness = forecast_freshness_warning()
        return {
            "status": "STALE_DATA" if freshness else "OK",
            "forecast_next_month_revenue": result.get("forecast"),
            "method": "3-month simple moving average with growth-rate adjustment",
            "data_period": "data/permaweld.db 'sales' table, monthly aggregates",
            "data_freshness": freshness or "recent (within 14 days)",
            "confidence": result.get("confidence"),
            "limitations": [
                "Based on a moving average of a limited monthly history, not a full statistical time-series model.",
                "Source table is only updated by an on-demand sync (POST /api/live-sync/sync), not automatically.",
                "This is an estimate, not a guaranteed figure.",
            ],
            "trend": result.get("trend"),
            "growth_rate_pct": result.get("growth_rate"),
        }

    def _demand_forecast(self, errors: list[str]) -> dict[str, Any]:
        try:
            from agent_core.agents._shared_inventory_data import load_demand_forecast, stock_sqlite_freshness_warning

            df = load_demand_forecast()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"demand_forecast: {exc}")
            return {"status": "DATA_NOT_AVAILABLE"}

        if df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}

        freshness = stock_sqlite_freshness_warning()
        return {
            "status": "HEURISTIC_FORECAST",
            "method": "fixed formula: monthly_demand_est = stock_value * 0.15 / (rate + 1) — NOT derived from real historical sales velocity",
            "data_period": "data/permaweld.db 'stock' table, current snapshot",
            "data_freshness": freshness or "recent",
            "confidence": "low — formula-based estimate, not a statistical model",
            "limitations": [
                "The 15% figure is a fixed assumption, not fitted to real demand history.",
                "Source table is stale (see data_freshness) and only updated on-demand.",
                "Should be treated as a rough restock-timing hint, not a demand prediction.",
            ],
            "urgent_restock_count": int((df["urgency"] == "🚨 URGENT").sum()) if "urgency" in df.columns else None,
            "sample_products": df.head(10).to_dict("records"),
        }

    def _inventory_forecast(self, errors: list[str]) -> dict[str, Any]:
        """Deliberately NOT import_planning.get_sales_velocity() — that
        function's 'velocity_score' is a stock-value quartile, not real
        movement (see FORECASTING_CAPABILITY_AUDIT.md). Uses Phase 3's real
        dispatch-log data instead — reused, not duplicated."""
        try:
            from agent_core.agents._shared_inventory_data import compute_dispatch_totals_by_product, load_combined_stock_df
            import pandas as pd

            dispatch_totals = compute_dispatch_totals_by_product()
            stock_df = load_combined_stock_df()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"inventory_forecast: {exc}")
            return {"status": "DATA_NOT_AVAILABLE"}

        if not dispatch_totals or stock_df is None or stock_df.empty:
            return {"status": "DATA_NOT_AVAILABLE"}

        ranked = sorted(dispatch_totals.items(), key=lambda kv: kv[1], reverse=True)[:10]
        return {
            "status": "OK",
            "method": "real dispatch-log velocity ranking (utils/stock_loader.get_dispatch_df()) — NOT a statistical forecast, a ranking of actual recent movement",
            "data_period": "115 real dispatch transactions, 2026-04-01 to 2026-06-26",
            "data_freshness": "stale — same ~3-month-old window as Phase 3's InventoryAgent movement data",
            "confidence": "medium — real transaction data, but a short window and no seasonality model",
            "limitations": [
                "This is a fastest-moving-products ranking, not a quantity forecast.",
                "Only covers products with at least one recorded dispatch in this window.",
            ],
            "fastest_moving_products": [{"product": p, "total_dispatched_qty": q} for p, q in ranked],
        }

    def _trend_projection(self, data: dict, errors: list[str], risk_level: RiskLevel) -> tuple[list[dict], RiskLevel]:
        """Wraps forecasting.py::analyze_business_risks() as-is — real,
        deterministic threshold checks. The Collection Risk item (if
        present) is explicitly re-labeled as non-authoritative, since it
        reads a third, unreconciled outstanding data pipeline distinct from
        the corrected one OutstandingAgent uses — see
        FORECASTING_CAPABILITY_AUDIT.md."""
        findings: list[dict] = []
        try:
            from forecasting import analyze_business_risks

            risks = analyze_business_risks()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"trend_projection: {exc}")
            data["trend_projection"] = {"status": "DATA_NOT_AVAILABLE"}
            return findings, risk_level

        annotated = []
        new_risk = risk_level
        for r in risks:
            entry = dict(r)
            if "collection" in entry.get("category", "").lower():
                entry["source_caveat"] = (
                    "This reads data/permaweld.db's 'outstanding' table — a separate, "
                    "unreconciled pipeline from the corrected outstanding data "
                    "OutstandingAgent uses (smart_accounts.py). Prefer OutstandingAgent "
                    "for authoritative outstanding figures."
                )
            annotated.append(entry)
            if entry.get("level") == "HIGH":
                findings.append({
                    "type": "business_risk",
                    "severity": "high",
                    "message": f"{entry.get('category', 'Risk')}: {entry.get('risk', '')}",
                })
                new_risk = RiskLevel.HIGH if new_risk != RiskLevel.CRITICAL else new_risk
            elif entry.get("level") == "MEDIUM" and new_risk == RiskLevel.LOW:
                new_risk = RiskLevel.MEDIUM

        data["trend_projection"] = {
            "status": "OK" if annotated else "DATA_NOT_AVAILABLE",
            "method": "forecasting.py::analyze_business_risks() — 4 independent deterministic threshold checks (FX rate, outstanding total, stock concentration, customer concentration)",
            "data_period": "current snapshot (FX rate live; other checks against data/permaweld.db)",
            "data_freshness": "mixed — FX rate live, other checks against the ~60-day-stale SQLite tables",
            "confidence": "real threshold checks, not a statistical projection",
            "limitations": [
                "Each risk is a simple threshold rule, not a trend model.",
                "The Collection Risk item (if present) uses a non-authoritative outstanding source — see source_caveat.",
            ],
            "risks": annotated,
        }
        return findings, new_risk

    @staticmethod
    def _generate_recommendations(findings: list[dict]) -> list[str]:
        recs: list[str] = []
        for f in findings:
            if f["type"] == "business_risk":
                recs.append(f"Review flagged risk: {f['message']}")
        return recs

    @staticmethod
    def _build_summary(status: AgentStatus, data: dict, findings: list[dict], errors: list[str]) -> str:
        if status == AgentStatus.FAILED:
            return "Forecasting Agent could not retrieve any data: " + "; ".join(errors)
        high = [f for f in findings if f.get("severity") == "high"]
        if high:
            return f"Forecasting complete — {len(high)} high-severity risk(s) flagged: " + \
                "; ".join(f["message"] for f in high)
        if status == AgentStatus.PARTIAL:
            return "Forecasting partially complete — some sources were unavailable: " + "; ".join(errors)
        return "Forecasting complete — see individual forecast confidence/limitations for details."
