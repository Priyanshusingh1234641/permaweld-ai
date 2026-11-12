"""Financial Intelligence Agent — Phase 2.

Reuses existing financial logic (smart_accounts.py, forecasting.py,
utils/outstanding_loader.py) rather than duplicating it. Every function this
agent calls already exists and is already live behind
fastapi_service/routers/accounts.py and forecasting.py — this agent adds
structured findings, deterministic anomaly detection, and honest
real-vs-estimated data labeling on top, per
FINANCIAL_AGENT_CAPABILITY_REPORT.md.

READ ONLY. This agent never writes to any file, calls no mutating API, and
never sets requires_approval — there is nothing here to approve because it
takes no action beyond returning an analysis.

Imports of smart_accounts / forecasting / utils.* are deliberately lazy
(inside run(), not at module level) so importing agent_core does not require
the data files or a working pandas/openpyxl install to be present — matching
the pattern established by agent_core/adapters/tally_agent_adapter.py.
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent
from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

# Capabilities backed by real, verified data (see capability report).
REAL_CAPABILITIES = {
    "financial_summary",
    "revenue_analysis",
    "outstanding_analysis",
    "period_comparison",
    "anomaly_detection",
    "recommendation_generation",
}
# Capabilities backed by synthetic/estimated data. Still offered (the
# underlying existing functions do compute them), but every value returned
# under these is tagged data_quality="estimated" and is excluded from
# anomaly detection, per the capability report's finding that these are
# fixed percentages of revenue rather than real expense/profit records.
ESTIMATED_CAPABILITIES = {
    "expense_analysis",
    "profit_analysis",
    "gross_margin_analysis",
}
ALL_CAPABILITIES = REAL_CAPABILITIES | ESTIMATED_CAPABILITIES
DEFAULT_CAPABILITIES = [
    "financial_summary",
    "revenue_analysis",
    "outstanding_analysis",
    "period_comparison",
    "anomaly_detection",
    "recommendation_generation",
]


class FinancialAgent(BaseAgent):
    agent_id = "financial_agent"
    agent_name = "Financial Intelligence Agent"
    description = (
        "Read-only financial analysis built on smart_accounts.py, "
        "forecasting.py, and utils/outstanding_loader.py. Labels every "
        "figure as real or estimated; never modifies financial data."
    )

    def validate_input(self, context: AgentContext) -> list[str]:
        errors: list[str] = []
        capabilities = context.get("capabilities")
        if capabilities is not None:
            if not isinstance(capabilities, list) or not all(isinstance(c, str) for c in capabilities):
                errors.append("input_data['capabilities'], if provided, must be a list of strings")
            else:
                unknown = set(capabilities) - ALL_CAPABILITIES
                if unknown:
                    errors.append(f"unknown capabilities requested: {sorted(unknown)}")
        year = context.get("year")
        if year is not None and not isinstance(year, str):
            errors.append("input_data['year'], if provided, must be a string")
        return errors

    def run(self, context: AgentContext) -> AgentResult:
        capabilities = context.get("capabilities") or DEFAULT_CAPABILITIES
        year = context.get("year")

        data: dict[str, Any] = {}
        findings: list[dict[str, Any]] = []
        errors: list[str] = []
        risk_level = RiskLevel.LOW

        pl = self._safe_call("financial_summary/revenue_analysis", errors, self._load_pl, year)
        outstanding = self._safe_call("outstanding_analysis", errors, self._load_correct_outstanding)
        forecast = self._safe_call("period_comparison", errors, self._load_forecast)

        if "financial_summary" in capabilities and pl is not None:
            data["financial_summary"] = {
                "data_quality": "real",
                "total_revenue": pl["total_revenue"],
                "billing_revenue": pl["billing_revenue"],
                "sales_revenue": pl["sales_revenue"],
                "total_collected": pl["total_collected"],
                "collection_pct": pl["collection_pct"],
                "collection_pct_caveat": (
                    "total_revenue = max(billing_revenue, sales_revenue) while "
                    "total_collected is summed only from the billing dataset's "
                    "payment_received column — the two do not share the same "
                    "denominator, so this percentage is not a clean accounting KPI. "
                    "See FINANCIAL_AGENT_CAPABILITY_REPORT.md."
                ),
                "total_invoices": pl["total_invoices"],
            }

        if "revenue_analysis" in capabilities and pl is not None:
            data["revenue_analysis"] = {
                "data_quality": "real",
                "total_revenue": pl["total_revenue"],
                "monthly_revenue_by_month_name": pl["monthly_revenue"],
                "monthly_revenue_caveat": (
                    "Keyed by calendar month name only (e.g. 'April'), summed "
                    "across ALL years combined — not a true chronological series. "
                    "Use period_comparison for a real time-ordered trend."
                ),
            }

        if "outstanding_analysis" in capabilities:
            if outstanding is not None:
                data["outstanding_analysis"] = {
                    "data_quality": "real",
                    "source": outstanding.get("source") or "tally_balance_sheet_group",
                    "total_outstanding": outstanding["total_outstanding"],
                    "by_category": outstanding["by_category"],
                    "by_aging_bucket": outstanding["by_aging_bucket"],
                    "data_authority_note": (
                        "Fix 1 (F9) — same authoritative total every other outstanding "
                        "surface in this app now shares: Tally's own Balance Sheet "
                        "'Sundry Debtors' group total, via "
                        "smart_accounts.calculate_outstanding_analysis(). by_category "
                        "has no Tally equivalent and is always empty, never fabricated; "
                        "by_aging_bucket is empty whenever Tally bill-wise ageing is "
                        "unavailable, for the same reason."
                    ),
                }
            else:
                data["outstanding_analysis"] = {"status": "DATA_NOT_AVAILABLE"}

        for cap in capabilities:
            if cap in ESTIMATED_CAPABILITIES and pl is not None:
                data[cap] = self._estimated_capability(cap, pl)

        if "period_comparison" in capabilities:
            if forecast is not None and forecast.get("confidence") != "Low":
                data["period_comparison"] = {
                    "data_quality": "real",
                    "source": "forecasting.py (data/permaweld.db, real chronological series)",
                    "current_month_revenue": forecast["current_month"],
                    "avg_3month_revenue": forecast["avg_3months"],
                    "growth_rate_pct": forecast["growth_rate"],
                    "trend": forecast["trend"],
                    "confidence": forecast["confidence"],
                    "freshness_warning": self._freshness_warning(),
                }
            else:
                data["period_comparison"] = {
                    "status": "DATA_NOT_AVAILABLE",
                    "reason": "insufficient chronological history in data/permaweld.db, or the file/table is empty",
                }

        if "anomaly_detection" in capabilities:
            anomaly_findings, risk_level = self._detect_anomalies(forecast, outstanding)
            findings.extend(anomaly_findings)

        if "recommendation_generation" in capabilities:
            recommendations = self._generate_recommendations(findings)
        else:
            recommendations = []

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
            actions=[],  # read-only agent: no executable actions, only suggestions in `recommendations`
            risk_level=risk_level,
            requires_approval=False,  # never — this agent takes no action
            errors=errors,
        )

    # ------------------------------------------------------------------
    # Data loading (each wrapped by _safe_call so one broken source
    # degrades the result to PARTIAL rather than failing the whole agent)
    # ------------------------------------------------------------------

    @staticmethod
    def _load_pl(year: str | None) -> dict:
        from smart_accounts import calculate_pl

        return calculate_pl(year=year)

    @staticmethod
    def _load_correct_outstanding() -> dict | None:
        from agent_core.agents._shared_financial_data import load_correct_outstanding

        return load_correct_outstanding()

    @staticmethod
    def _load_forecast() -> dict:
        from agent_core.agents._shared_financial_data import load_forecast

        return load_forecast()

    @staticmethod
    def _freshness_warning() -> str | None:
        from agent_core.agents._shared_financial_data import forecast_freshness_warning

        return forecast_freshness_warning()

    def _safe_call(self, label: str, errors: list[str], fn, *args):
        try:
            return fn(*args)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}: {exc}")
            return None

    # ------------------------------------------------------------------
    # Estimated (synthetic) capabilities — always labeled, never presented
    # as real, never used for anomaly detection.
    # ------------------------------------------------------------------

    @staticmethod
    def _estimated_capability(name: str, pl: dict) -> dict[str, Any]:
        # Owner decision (2026-11-05) — STEP 3: pl["status"] == "PROVISIONAL"
        # means this IS Tally's own real P&L (smart_accounts._real_pl_from_tally()),
        # not the old percentage-of-revenue heuristic — "estimated" would be
        # actively misleading here. JARVIS must say "provisional" + the real
        # reason (the stock_movement_note's own finding, when present) so a
        # person asking about profit is never told a figure is official
        # before the accountant has reviewed it. "ESTIMATED_FALLBACK" (the
        # genuine old heuristic, only reachable via an explicit DATA_SOURCE=
        # excel opt-in or Tally having no P&L data at all) keeps the
        # original caveat unchanged below.
        if pl.get("status") == "PROVISIONAL":
            stock_note = pl.get("stock_movement_note") or {}
            caveat = (
                "PROVISIONAL — these are Tally's own real P&L figures (not an estimate), "
                "but NOT yet confirmed by the accountant. " + (
                    stock_note.get("note", "")
                    if name == "profit_analysis" and stock_note
                    else "Tally's Balance Sheet 'Closing Stock' line is not correctly "
                         "date-scoped for a partial-year period, which can distort the "
                         "cost-of-sales figure for this period — see stock_movement_note "
                         "on the profit_analysis capability for the specific numbers."
                )
            )
            data_quality = "provisional"
        elif pl.get("status") == "ACCOUNTANT_CONFIRMED":
            # MASTER TASK v3, Item 7 (2026-11-10) — this exact period
            # (pl["period"]) has a reference/pnl_confirmation.json entry;
            # state the figure as final, never with a provisional caveat.
            confirmation = pl.get("pnl_confirmation") or {}
            caveat = (
                f"Accountant-confirmed for {pl.get('period', 'this period')} "
                f"(confirmed by {confirmation.get('confirmed_by', 'the accountant')} "
                f"on {confirmation.get('confirmed_on', 'an unrecorded date')}) — "
                "these figures are final for this period, not provisional."
            )
            data_quality = "real"
        else:
            caveat = (
                "ESTIMATED — smart_accounts.py computes this as a fixed percentage of "
                "revenue (or a hardcoded constant), not from real expense/payroll records. "
                "See FINANCIAL_AGENT_CAPABILITY_REPORT.md — 'What IS real data'."
            )
            data_quality = "estimated"

        if name == "expense_analysis":
            return {
                "data_quality": data_quality,
                "caveat": caveat,
                "cogs": pl["cogs"],
                "salaries_est": pl["salaries_est"],
                "rent_est": pl["rent_est"],
                "admin_est": pl["admin_est"],
                "travel_expenses": pl["travel_expenses"],
                "total_opex": pl["total_opex"],
            }
        if name == "profit_analysis":
            return {
                "data_quality": data_quality,
                "caveat": caveat,
                "gross_profit": pl["gross_profit"],
                "ebitda": pl["ebitda"],
                "ebitda_margin": pl["ebitda_margin"],
                "net_profit": pl["net_profit"],
                "np_margin": pl["np_margin"],
                "stock_movement_note": pl.get("stock_movement_note"),
            }
        if name == "gross_margin_analysis":
            return {
                "data_quality": data_quality,
                "caveat": caveat,
                "gross_profit": pl["gross_profit"],
                "gp_margin": pl["gp_margin"],
            }
        return {"status": "DATA_NOT_AVAILABLE"}

    # ------------------------------------------------------------------
    # Deterministic anomaly detection — percentage change + threshold
    # rules only. No LLM call for this (per instructions).
    # ------------------------------------------------------------------

    @staticmethod
    def _detect_anomalies(forecast: dict | None, outstanding: dict | None) -> tuple[list[dict], RiskLevel]:
        findings: list[dict] = []
        risk = RiskLevel.LOW

        if forecast and forecast.get("confidence") != "Low":
            growth = forecast.get("growth_rate", 0)
            if growth <= -DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT:
                findings.append({
                    "type": "revenue_drop",
                    "severity": "high",
                    "message": (
                        f"Revenue dropped {abs(growth):.1f}% month-over-month "
                        f"(threshold: {DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT}%)."
                    ),
                    "value": growth,
                    "threshold": -DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT,
                })
                risk = RiskLevel.HIGH

        if outstanding:
            aging = outstanding.get("by_aging_bucket", {})
            critical_amount = sum(
                v for k, v in aging.items()
                if "180" in k or "360" in k
            )
            if critical_amount >= DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT:
                findings.append({
                    "type": "outstanding_aging_critical",
                    "severity": "high",
                    "message": (
                        f"Rs {critical_amount:,.0f} of outstanding receivables are in the "
                        f"180+ day aging bucket(s) (threshold: "
                        f"Rs {DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT:,.0f})."
                    ),
                    "value": critical_amount,
                    "threshold": DEFAULT_THRESHOLDS.OUTSTANDING_AGING_CRITICAL_AMOUNT,
                })
                risk = RiskLevel.HIGH
            elif outstanding.get("total_outstanding", 0) > 0:
                findings.append({
                    "type": "outstanding_present",
                    "severity": "info",
                    "message": (
                        f"Rs {outstanding['total_outstanding']:,.0f} total outstanding "
                        "(no aging bucket over threshold)."
                    ),
                    "value": outstanding["total_outstanding"],
                })

        return findings, risk

    @staticmethod
    def _generate_recommendations(findings: list[dict]) -> list[str]:
        """Deterministic, rule-based — not an LLM call."""
        recs: list[str] = []
        for f in findings:
            if f["type"] == "revenue_drop":
                recs.append("Investigate the cause of the revenue drop before the next billing cycle.")
            elif f["type"] == "outstanding_aging_critical":
                recs.append("Prioritize collection follow-up on the oldest outstanding receivables.")
        return recs

    @staticmethod
    def _build_summary(status: AgentStatus, findings: list[dict], errors: list[str]) -> str:
        if status == AgentStatus.FAILED:
            return "Financial Agent could not retrieve any data: " + "; ".join(errors)
        high = [f for f in findings if f.get("severity") == "high"]
        if high:
            return f"Financial analysis complete — {len(high)} high-severity finding(s): " + \
                "; ".join(f["message"] for f in high)
        if status == AgentStatus.PARTIAL:
            return "Financial analysis partially complete — some sources were unavailable: " + "; ".join(errors)
        return "Financial analysis complete — no high-severity findings."
