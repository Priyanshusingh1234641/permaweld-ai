"""Business Monitoring Agent — Phase 2.

Watches real, currently-available business signals and applies deterministic
threshold rules. Reuses the same shared data accessors as FinancialAgent
(agent_core/agents/_shared_financial_data.py) rather than duplicating them.

Signal honesty note: "Compare Current vs Historical Data" in the Phase 2 flow
is only genuinely historical for the `revenue` signal (forecasting.py reads a
real chronological time series). The `outstanding` and `inventory` signals
have no persisted point-in-time history anywhere in this codebase — both
sources are a single current snapshot — so those two are threshold-only
checks against the current value, not trend comparisons. This is stated
plainly here rather than implying a false trend comparison exists.

Five signals are enabled, matching what the Financial/Inventory/Outstanding
Data Capability Audits confirmed is backed by real data: REVENUE,
OUTSTANDING, INVENTORY, INVENTORY_RISK, OUTSTANDING_RISK.
Profit and Expenses are deliberately NOT monitored (see
agent_core/config/monitoring_thresholds.py's module docstring — those figures
are synthetic estimates in this codebase, not real data). "Sales" as a
distinct signal was considered and folded into REVENUE, since both draw from
the same underlying sales/billing data — a separate SALES signal would
duplicate REVENUE's finding rather than add real new information.

Phase 3 additions:
- INVENTORY_RISK: excess/slow-moving stock (agent_core/agents/inventory_agent.py's
  same excess-stock heuristic, reused via _shared_inventory_data — not a new
  calculation). Distinct from the pre-existing INVENTORY signal (which only
  checks low/out-of-stock counts).
- OUTSTANDING_RISK: count of clients classified HIGH/CRITICAL risk, reusing
  the exact same deterministic rule as OutstandingAgent
  (agent_core/agents/_shared_outstanding_risk.py — one rule, not duplicated).
  Distinct from the pre-existing OUTSTANDING signal (which only checks the
  aggregate 180+ day amount, not per-client risk).
- "Outstanding Increase Signal" (period-over-period) was considered per the
  Phase 3 spec's suggested signal list and NOT implemented — no persisted
  historical snapshot of past outstanding totals exists anywhere in this
  codebase (unchanged finding from Phase 2 — see
  BUSINESS_MONITORING_CAPABILITY_REPORT.md), so a genuine "increase" cannot
  be computed, only documented as unavailable rather than fabricated.

Phase 4 additions:
- SALES_RISK: customer/product revenue-concentration risk (reuses
  SalesIntelligenceAgent's exact rule via
  agent_core/agents/_shared_sales_data.py::compute_concentration_risk — not
  a new calculation). Distinct from REVENUE (which checks month-over-month
  growth trend, not concentration) — this is not the generic "SALES signal"
  ruled out above, it's a different concept entirely.
- FORECAST_RISK: surfaces any HIGH-level risk from
  forecasting.py::analyze_business_risks() (the same function
  ForecastingAgent's TREND_PROJECTION capability wraps — reused, not
  duplicated). Carries the same non-authoritative-outstanding caveat where
  applicable.

READ ONLY. This agent never sends messages, creates payments, or modifies
records — it returns findings, recommendations, suggested actions (as plain
descriptive dicts, not executed), and automation_events (AutomationEvent
instances, also just returned as data — nothing here dispatches them).
"""
from __future__ import annotations

from typing import Any

from agent_core.automation.automation_event import AutomationEvent
from agent_core.automation.trigger_types import TriggerType
from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent
from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

ENABLED_SIGNALS = {
    "revenue", "outstanding", "inventory", "inventory_risk", "outstanding_risk",
    "sales_risk", "forecast_risk",
}
DEFAULT_SIGNALS = [
    "revenue", "outstanding", "inventory", "inventory_risk", "outstanding_risk",
    "sales_risk", "forecast_risk",
]


class BusinessMonitoringAgent(BaseAgent):
    agent_id = "business_monitoring_agent"
    agent_name = "Business Monitoring Agent"
    description = (
        "Read-only threshold monitoring over revenue, outstanding, and "
        "inventory signals. Returns findings/recommendations/suggested "
        "actions/automation events — never sends messages, creates "
        "payments, or modifies records."
    )

    def validate_input(self, context: AgentContext) -> list[str]:
        errors: list[str] = []
        signals = context.get("signals")
        if signals is not None:
            if not isinstance(signals, list) or not all(isinstance(s, str) for s in signals):
                errors.append("input_data['signals'], if provided, must be a list of strings")
            else:
                unknown = set(signals) - ENABLED_SIGNALS
                if unknown:
                    errors.append(
                        f"unknown or disabled signals requested: {sorted(unknown)} "
                        f"(enabled: {sorted(ENABLED_SIGNALS)})"
                    )
        return errors

    def run(self, context: AgentContext) -> AgentResult:
        signals = context.get("signals") or DEFAULT_SIGNALS

        data: dict[str, Any] = {}
        findings: list[dict[str, Any]] = []
        recommendations: list[str] = []
        automation_events: list[dict[str, Any]] = []
        errors: list[str] = []
        risk_levels: list[RiskLevel] = []

        if "revenue" in signals:
            risk_levels.append(self._check_revenue(data, findings, recommendations, automation_events, errors))

        if "outstanding" in signals:
            risk_levels.append(self._check_outstanding(data, findings, recommendations, automation_events, errors))

        if "inventory" in signals:
            risk_levels.append(self._check_inventory(data, findings, recommendations, automation_events, errors))

        if "inventory_risk" in signals:
            risk_levels.append(self._check_inventory_risk(data, findings, recommendations, automation_events, errors))

        if "outstanding_risk" in signals:
            risk_levels.append(self._check_outstanding_risk(data, findings, recommendations, automation_events, errors))

        if "sales_risk" in signals:
            risk_levels.append(self._check_sales_risk(data, findings, recommendations, automation_events, errors))

        if "forecast_risk" in signals:
            risk_levels.append(self._check_forecast_risk(data, findings, recommendations, automation_events, errors))

        data["automation_events"] = automation_events
        risk_level = self._max_risk(risk_levels)

        status = AgentStatus.SUCCESS if not errors else (
            AgentStatus.PARTIAL if data else AgentStatus.FAILED
        )
        summary = self._build_summary(status, findings, errors)

        return AgentResult(
            status=status,
            summary=summary,
            data=data,
            findings=findings,
            recommendations=recommendations,
            actions=[
                {"type": "suggested", "description": r} for r in recommendations
            ],
            risk_level=risk_level,
            requires_approval=False,  # monitoring only — never takes action itself
            errors=errors,
        )

    # ------------------------------------------------------------------

    def _check_revenue(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        try:
            from agent_core.agents._shared_financial_data import load_forecast, forecast_freshness_warning

            forecast = load_forecast()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"revenue: {exc}")
            data["revenue"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        if forecast.get("confidence") == "Low":
            data["revenue"] = {"status": "DATA_NOT_AVAILABLE", "reason": "insufficient chronological history"}
            return RiskLevel.LOW

        growth = forecast.get("growth_rate", 0)
        data["revenue"] = {
            "data_quality": "real",
            "comparison_type": "historical (real chronological month-over-month)",
            "growth_rate_pct": growth,
            "trend": forecast.get("trend"),
            "confidence": forecast.get("confidence"),
            "freshness_warning": forecast_freshness_warning(),
        }
        if growth <= -DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT:
            findings.append({
                "signal": "revenue",
                "type": "revenue_drop",
                "severity": "high",
                "message": f"Revenue dropped {abs(growth):.1f}% month-over-month.",
                "value": growth,
                "threshold": -DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT,
            })
            recommendations.append("Review the revenue drop before the next reporting cycle.")
            automation_events.append(self._make_event(
                "business_monitoring_agent.revenue",
                {"growth_rate_pct": growth, "trend": forecast.get("trend")},
                priority="high",
            ))
            return RiskLevel.HIGH
        return RiskLevel.LOW

    def _check_outstanding(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        try:
            from agent_core.agents._shared_financial_data import load_correct_outstanding

            outstanding = load_correct_outstanding()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"outstanding: {exc}")
            data["outstanding"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        if outstanding is None:
            data["outstanding"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        data["outstanding"] = {
            "data_quality": "real",
            "comparison_type": "threshold only — no persisted historical snapshot exists to trend against",
            "total_outstanding": outstanding["total_outstanding"],
            "by_aging_bucket": outstanding["by_aging_bucket"],
        }
        critical_amount = sum(v for k, v in outstanding["by_aging_bucket"].items() if "180" in k or "360" in k)
        if critical_amount >= DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT:
            findings.append({
                "signal": "outstanding",
                "type": "outstanding_aging_critical",
                "severity": "high",
                "message": f"Rs {critical_amount:,.0f} outstanding in 180+ day aging buckets.",
                "value": critical_amount,
                "threshold": DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT,
            })
            recommendations.append("Prioritize collection follow-up on the oldest outstanding receivables.")
            automation_events.append(self._make_event(
                "business_monitoring_agent.outstanding",
                {"critical_amount": critical_amount},
                priority="high",
            ))
            return RiskLevel.HIGH
        return RiskLevel.LOW

    def _check_inventory(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        try:
            from agent_core.agents._shared_financial_data import load_stock_summary

            stock = load_stock_summary()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"inventory: {exc}")
            data["inventory"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        data["inventory"] = {
            "data_quality": "real",
            "comparison_type": "threshold only — no persisted historical snapshot exists to trend against",
            "total_products": stock.get("total_products", 0),
            "low_stock": stock.get("low_stock", 0),
            "out_of_stock": stock.get("out_of_stock", 0),
        }
        risk = RiskLevel.LOW
        if stock.get("out_of_stock", 0) >= DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD:
            findings.append({
                "signal": "inventory",
                "type": "out_of_stock_high",
                "severity": "high",
                "message": f"{stock['out_of_stock']} products are fully out of stock.",
                "value": stock["out_of_stock"],
                "threshold": DEFAULT_THRESHOLDS.OUT_OF_STOCK_COUNT_THRESHOLD,
            })
            recommendations.append("Review out-of-stock products for reorder.")
            risk = RiskLevel.HIGH
        elif stock.get("low_stock", 0) >= DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD:
            findings.append({
                "signal": "inventory",
                "type": "low_stock_elevated",
                "severity": "medium",
                "message": f"{stock['low_stock']} products are low on stock.",
                "value": stock["low_stock"],
                "threshold": DEFAULT_THRESHOLDS.LOW_STOCK_COUNT_THRESHOLD,
            })
            recommendations.append("Review low-stock products for reorder planning.")
            risk = RiskLevel.MEDIUM
        if risk != RiskLevel.LOW:
            automation_events.append(self._make_event(
                "business_monitoring_agent.inventory",
                {"low_stock": stock.get("low_stock", 0), "out_of_stock": stock.get("out_of_stock", 0)},
                priority="high" if risk == RiskLevel.HIGH else "normal",
            ))
        return risk

    def _check_inventory_risk(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        """Excess/slow-moving stock — reuses InventoryAgent's exact
        excess-stock heuristic via the shared inventory-data module, not a
        second calculation. Distinct from `inventory` above (which only
        checks low/out-of-stock counts, not movement)."""
        try:
            from agent_core.agents._shared_inventory_data import (
                load_combined_stock_df, compute_dispatch_totals_by_product,
            )
            import pandas as pd

            df = load_combined_stock_df()
            dispatch_totals = compute_dispatch_totals_by_product()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"inventory_risk: {exc}")
            data["inventory_risk"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        if df is None or df.empty:
            data["inventory_risk"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        stock = df.copy()
        stock["current_stock"] = pd.to_numeric(stock["current_stock"], errors="coerce").fillna(0)
        excess_count = int((
            (stock["current_stock"] >= DEFAULT_THRESHOLDS.EXCESS_STOCK_MIN_UNITS)
            & (~stock["product_name"].isin(dispatch_totals.keys()))
        ).sum())

        data["inventory_risk"] = {
            "data_quality": "heuristic",
            "comparison_type": "threshold only — no persisted historical snapshot exists to trend against",
            "excess_or_slow_moving_count": excess_count,
        }
        if excess_count >= DEFAULT_THRESHOLDS.INVENTORY_RISK_COUNT_THRESHOLD:
            findings.append({
                "signal": "inventory_risk",
                "type": "excess_stock_elevated",
                "severity": "medium",
                "message": f"{excess_count} product(s) show high stock with no recorded movement.",
                "value": excess_count,
                "threshold": DEFAULT_THRESHOLDS.INVENTORY_RISK_COUNT_THRESHOLD,
            })
            recommendations.append("Review slow-moving/excess-stock products — consider promotions or reallocation.")
            automation_events.append(self._make_event(
                "business_monitoring_agent.inventory_risk",
                {"excess_or_slow_moving_count": excess_count},
                priority="normal",
            ))
            return RiskLevel.MEDIUM
        return RiskLevel.LOW

    def _check_outstanding_risk(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        """Per-client risk classification — reuses OutstandingAgent's exact
        deterministic rule via agent_core/agents/_shared_outstanding_risk.py,
        not a second calculation. Distinct from `outstanding` above (which
        only checks the aggregate 180+ day amount, not per-client risk)."""
        try:
            from smart_accounts import load_outstanding
            from agent_core.agents._shared_outstanding_risk import classify_client_risk, risk_counts

            client_risk = classify_client_risk(load_outstanding())
        except Exception as exc:  # noqa: BLE001
            errors.append(f"outstanding_risk: {exc}")
            data["outstanding_risk"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        if not client_risk:
            data["outstanding_risk"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        counts = risk_counts(client_risk)
        data["outstanding_risk"] = {
            "data_quality": "derived — same deterministic rule as OutstandingAgent",
            "comparison_type": "threshold only — no persisted historical snapshot exists to trend against",
            "counts_by_risk": counts,
        }
        if counts["CRITICAL"] > 0:
            findings.append({
                "signal": "outstanding_risk",
                "type": "clients_at_critical_risk",
                "severity": "high",
                "message": f"{counts['CRITICAL']} client(s) classified CRITICAL outstanding risk.",
                "value": counts["CRITICAL"],
            })
            recommendations.append("Prioritize collection follow-up on CRITICAL-risk clients.")
            automation_events.append(self._make_event(
                "business_monitoring_agent.outstanding_risk",
                {"critical_count": counts["CRITICAL"]},
                priority="high",
            ))
            return RiskLevel.CRITICAL
        if counts["HIGH"] > 0:
            return RiskLevel.HIGH
        return RiskLevel.LOW

    def _check_sales_risk(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        """Customer/product concentration — reuses SalesIntelligenceAgent's
        exact rule via _shared_sales_data.py, not a second calculation."""
        try:
            from agent_core.agents._shared_sales_data import load_all_years_combined, compute_concentration_risk

            df = load_all_years_combined()
            concentration_findings = compute_concentration_risk(df)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"sales_risk: {exc}")
            data["sales_risk"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        data["sales_risk"] = {
            "data_quality": "real",
            "comparison_type": "threshold only — a current-snapshot concentration check, not a trend",
            "concentration_findings": concentration_findings,
        }
        if not concentration_findings:
            return RiskLevel.LOW
        for f in concentration_findings:
            findings.append({**f, "signal": "sales_risk"})
        recommendations.append("Review sales concentration risk — see findings for the specific client/category.")
        automation_events.append(self._make_event(
            "business_monitoring_agent.sales_risk",
            {"finding_count": len(concentration_findings)},
            priority="normal",
        ))
        return RiskLevel.MEDIUM

    def _check_forecast_risk(self, data, findings, recommendations, automation_events, errors) -> RiskLevel:
        """Surfaces HIGH-level items from forecasting.py::analyze_business_risks()
        — the same function ForecastingAgent's TREND_PROJECTION wraps. Reused,
        not duplicated."""
        try:
            from forecasting import analyze_business_risks

            risks = analyze_business_risks()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"forecast_risk: {exc}")
            data["forecast_risk"] = {"status": "DATA_NOT_AVAILABLE"}
            return RiskLevel.LOW

        high_risks = [r for r in risks if r.get("level") == "HIGH"]
        data["forecast_risk"] = {
            "data_quality": "real — deterministic threshold checks (see FORECASTING_CAPABILITY_AUDIT.md)",
            "comparison_type": "threshold only — current snapshot, not a trend",
            "high_risk_count": len(high_risks),
            "risks": risks,
        }
        if not high_risks:
            return RiskLevel.LOW
        for r in high_risks:
            findings.append({
                "signal": "forecast_risk",
                "type": "business_risk",
                "severity": "high",
                "message": f"{r.get('category', 'Risk')}: {r.get('risk', '')}",
            })
        recommendations.append("Review forecasting.py's flagged high-severity business risks.")
        automation_events.append(self._make_event(
            "business_monitoring_agent.forecast_risk",
            {"high_risk_count": len(high_risks)},
            priority="high",
        ))
        return RiskLevel.HIGH

    @staticmethod
    def _make_event(source: str, payload: dict, priority: str) -> dict[str, Any]:
        """Returns an AutomationEvent as plain data. Nothing dispatches this
        event anywhere — it is returned for a future automation engine to
        pick up (see agent_core/integrations/automation_trigger.py, and,
        as of Phase 5, agent_core/automation/event_handlers.py, which
        translates this agent's findings into real domain-typed events).
        This agent itself never fires anything."""
        event = AutomationEvent(
            event_type=TriggerType.THRESHOLD_TRIGGER,
            source=source,
            payload=payload,
            priority=priority,
        )
        return event.to_dict()

    @staticmethod
    def _max_risk(levels: list[RiskLevel]) -> RiskLevel:
        if not levels:
            return RiskLevel.LOW
        order = [RiskLevel.LOW, RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL]
        return max(levels, key=order.index)

    @staticmethod
    def _build_summary(status: AgentStatus, findings: list[dict], errors: list[str]) -> str:
        if status == AgentStatus.FAILED:
            return "Business Monitoring Agent could not retrieve any data: " + "; ".join(errors)
        high = [f for f in findings if f.get("severity") == "high"]
        if high:
            return f"Monitoring complete — {len(high)} high-severity finding(s): " + \
                "; ".join(f["message"] for f in high)
        if findings:
            return f"Monitoring complete — {len(findings)} finding(s), none high severity."
        if status == AgentStatus.PARTIAL:
            return "Monitoring partially complete — some signals were unavailable: " + "; ".join(errors)
        return "Monitoring complete — no significant findings."
