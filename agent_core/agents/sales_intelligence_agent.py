"""Sales Intelligence Agent — Phase 4.

Built entirely on utils/sales_loader.py (the real, live Excel sales
register — see SALES_DATA_AUDIT.md) via the shared
_shared_sales_data.py module. Does NOT reuse agents/sales_agent.py, which
is confirmed broken (crashes with KeyError against real data) and
unreachable from the live app — see SALES_DATA_AUDIT.md for the full
investigation of why it was not fixed or adapted.

READ ONLY. Never writes to sales_data.xlsx, never calls any messaging
function, never sets requires_approval. Every finding is a plain suggestion
for a human, never an executed action.

Lazy imports throughout, matching the pattern established by every prior
Phase 2/3 agent.
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent
from agent_core.config.monitoring_thresholds import DEFAULT_THRESHOLDS

CAPABILITIES = {
    "SALES_SUMMARY", "PERIOD_COMPARISON", "CUSTOMER_ANALYSIS", "PRODUCT_ANALYSIS",
    "TOP_PRODUCTS", "TOP_CUSTOMERS", "SALES_ANOMALIES", "REVENUE_ANALYSIS",
    "GROWTH_ANALYSIS", "SALES_RISK", "PRODUCT_TRENDS",
}
DEFAULT_CAPABILITIES = [
    "SALES_SUMMARY", "GROWTH_ANALYSIS", "SALES_ANOMALIES",
    "TOP_CUSTOMERS", "TOP_PRODUCTS", "SALES_RISK",
]

# Customer/product concentration threshold — a client or category taking
# this share of total revenue or more is flagged. Mirrors the reasoning
# (not the code) of forecasting.py::analyze_business_risks()'s
# customer-concentration check (>30%), applied here against the fuller,
# fresher Excel sales register rather than the partially-synced SQLite
# table that function reads from — see FORECASTING_CAPABILITY_AUDIT.md.
CONCENTRATION_RISK_PCT = 30.0


class SalesIntelligenceAgent(BaseAgent):
    agent_id = "sales_intelligence_agent"
    agent_name = "Sales Intelligence Agent"
    description = (
        "Read-only sales analysis built on utils/sales_loader.py's real "
        "5-fiscal-year sales register (3,309+ records). Never modifies "
        "invoices, customers, prices, or sends messages."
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
        year = context.get("year")
        if year is not None and not isinstance(year, str):
            errors.append("input_data['year'], if provided, must be a string")
        return errors

    def run(self, context: AgentContext) -> AgentResult:
        capabilities = context.get("capabilities") or DEFAULT_CAPABILITIES

        data: dict[str, Any] = {}
        findings: list[dict[str, Any]] = []
        errors: list[str] = []
        risk_level = RiskLevel.LOW

        df = self._safe_call("sales_data", errors, self._load_data)
        if df is None or df.empty:
            return AgentResult(
                status=AgentStatus.FAILED,
                summary="Sales Intelligence Agent could not retrieve sales data: " + "; ".join(errors),
                errors=errors,
            )

        if "SALES_SUMMARY" in capabilities:
            data["sales_summary"] = self._sales_summary(df)

        if "PERIOD_COMPARISON" in capabilities:
            data["period_comparison"] = self._period_comparison(df)

        if "CUSTOMER_ANALYSIS" in capabilities:
            data["customer_analysis"] = self._customer_analysis(df)

        if "PRODUCT_ANALYSIS" in capabilities:
            data["product_analysis"] = self._product_analysis(df)

        if "TOP_PRODUCTS" in capabilities:
            data["top_products"] = self._top_products(df)

        if "TOP_CUSTOMERS" in capabilities:
            data["top_customers"] = self._top_customers(df)

        if "REVENUE_ANALYSIS" in capabilities:
            data["revenue_analysis"] = self._revenue_analysis(df)

        if "GROWTH_ANALYSIS" in capabilities:
            data["growth_analysis"] = self._growth_analysis(df)

        if "PRODUCT_TRENDS" in capabilities:
            data["product_trends"] = self._product_trends(df)

        if "SALES_ANOMALIES" in capabilities:
            anomaly_findings, risk_level = self._detect_anomalies(df, risk_level)
            findings.extend(anomaly_findings)

        if "SALES_RISK" in capabilities:
            risk_findings, risk_level = self._sales_risk(df, risk_level)
            findings.extend(risk_findings)

        recommendations = self._generate_recommendations(findings)

        status = AgentStatus.SUCCESS if not errors else AgentStatus.PARTIAL
        summary = self._build_summary(status, findings, errors, df)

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

    @staticmethod
    def _load_data():
        from agent_core.agents._shared_sales_data import load_all_years_combined

        return load_all_years_combined()

    def _safe_call(self, label: str, errors: list[str], fn, *args):
        try:
            return fn(*args)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}: {exc}")
            return None

    # ------------------------------------------------------------------
    # Capabilities
    # ------------------------------------------------------------------

    @staticmethod
    def _revenue_col(df):
        return "gross_total" if "gross_total" in df.columns else "value"

    def _sales_summary(self, df) -> dict[str, Any]:
        from agent_core.agents._shared_sales_data import sales_freshness_warning
        import pandas as pd

        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        dates = pd.to_datetime(df["date"], errors="coerce")
        return {
            "data_quality": "real",
            "total_revenue": float(revenue.sum()),
            "total_transactions": len(df),
            "unique_clients": int(df["client_name"].nunique()) if "client_name" in df.columns else None,
            "unique_products": int(df["product"].nunique()) if "product" in df.columns else None,
            "date_range": {
                "from": str(dates.min().date()) if dates.notna().any() else None,
                "to": str(dates.max().date()) if dates.notna().any() else None,
            },
            "freshness_warning": sales_freshness_warning(df),
        }

    def _period_comparison(self, df) -> dict[str, Any]:
        import pandas as pd

        if "year" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_year = df.assign(_rev=revenue).groupby("year")["_rev"].agg(["sum", "count"])
        years = sorted(by_year.index.tolist())
        if len(years) < 2:
            return {"status": "DATA_NOT_AVAILABLE", "reason": "fewer than 2 fiscal years present"}
        latest, previous = years[-1], years[-2]
        latest_rev = float(by_year.loc[latest, "sum"])
        prev_rev = float(by_year.loc[previous, "sum"])
        change_pct = ((latest_rev - prev_rev) / prev_rev * 100) if prev_rev else None
        return {
            "data_quality": "real",
            "caveat": (
                f"'{latest}' may be a partial/in-progress fiscal year, not a full-year "
                "comparison — see sales_summary.date_range."
            ),
            "latest_period": latest,
            "latest_revenue": latest_rev,
            "previous_period": previous,
            "previous_revenue": prev_rev,
            "change_pct": round(change_pct, 1) if change_pct is not None else None,
            "all_years": {str(y): float(by_year.loc[y, "sum"]) for y in years},
        }

    def _customer_analysis(self, df) -> dict[str, Any]:
        import pandas as pd

        if "client_name" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_client = df.assign(_rev=revenue).groupby("client_name")["_rev"].agg(["sum", "count"])
        total = float(by_client["sum"].sum())
        by_client = by_client.sort_values("sum", ascending=False)
        top = by_client.head(10)
        top_share_pct = round(float(top["sum"].sum()) / total * 100, 1) if total else 0
        return {
            "data_quality": "real",
            "unique_clients": len(by_client),
            "top_10_share_of_revenue_pct": top_share_pct,
            "top_clients": [
                {"client": c, "revenue": float(r["sum"]), "transactions": int(r["count"])}
                for c, r in top.iterrows()
            ],
        }

    def _product_analysis(self, df) -> dict[str, Any]:
        import pandas as pd

        if "product_category" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_cat = df.assign(_rev=revenue).groupby("product_category")["_rev"].agg(["sum", "count"])
        by_cat = by_cat.sort_values("sum", ascending=False)
        return {
            "data_quality": "real",
            "by_category": [
                {"category": c, "revenue": float(r["sum"]), "transactions": int(r["count"])}
                for c, r in by_cat.iterrows()
            ],
        }

    def _top_products(self, df) -> dict[str, Any]:
        import pandas as pd

        if "product" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_product = df.assign(_rev=revenue).groupby("product")["_rev"].sum().sort_values(ascending=False)
        return {
            "data_quality": "real",
            "top_products": [{"product": p, "revenue": float(v)} for p, v in by_product.head(15).items()],
        }

    def _product_trends(self, df) -> dict[str, Any]:
        """Phase 12, Part 5 — per-product year-over-year revenue trend.

        Direct extension of _top_products/_growth_analysis above: same df,
        same revenue column, same groupby pattern — no new data source, no
        sales target invented. Compares the two most recently RECORDED
        fiscal years only (never assumes a 12-month calendar window), and
        explicitly discloses that the latest year may still be in progress
        (this codebase has no "is this fiscal year complete" flag anywhere
        to check, so it is never guessed at).
        """
        import pandas as pd

        if "product" not in df.columns or "year" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}

        all_years = sorted(df["year"].dropna().unique().tolist())
        if len(all_years) < 2:
            return {"status": "DATA_NOT_AVAILABLE", "reason": "Fewer than 2 fiscal years of sales data recorded."}

        # Exclude any year still being recorded (transaction count far below
        # the highest year seen) from comparison — see
        # PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO's own comment.
        counts_by_year = df["year"].value_counts()
        max_count = int(counts_by_year.max())
        floor = DEFAULT_THRESHOLDS.PRODUCT_TREND_MIN_YEAR_COMPLETENESS_RATIO * max_count
        complete_years = [y for y in all_years if counts_by_year.get(y, 0) >= floor]
        excluded_years = [y for y in all_years if y not in complete_years]

        if len(complete_years) < 2:
            return {
                "status": "DATA_NOT_AVAILABLE",
                "reason": (
                    "Fewer than 2 fiscal years have enough recorded transactions to compare "
                    f"(excluded as still-accumulating: {excluded_years})."
                ),
            }

        prev_year, latest_year = complete_years[-2], complete_years[-1]
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_product_year = df.assign(_rev=revenue).groupby(["product", "year"])["_rev"].sum()

        change_pct = DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT
        trends = []
        for product in sorted(df["product"].dropna().unique().tolist()):
            if not str(product).strip():
                continue
            prev_rev = float(by_product_year.get((product, prev_year), 0.0))
            latest_rev = float(by_product_year.get((product, latest_year), 0.0))
            if prev_rev <= 0 and latest_rev <= 0:
                continue
            if prev_rev <= 0:
                trend = "INCREASING"
            else:
                pct_change = ((latest_rev - prev_rev) / prev_rev) * 100
                if pct_change >= change_pct:
                    trend = "INCREASING"
                elif pct_change <= -change_pct:
                    trend = "DECREASING"
                else:
                    trend = "STEADY"
            trends.append(
                {
                    "product": product,
                    "data_quality": "real",
                    "trend": trend,
                    f"revenue_{prev_year}": prev_rev,
                    f"revenue_{latest_year}": latest_rev,
                }
            )

        return {
            "data_quality": "real",
            "compared_years": {"from": prev_year, "to": latest_year},
            "excluded_still_accumulating_years": excluded_years,
            "coverage_note": (
                f"Compares fiscal years {prev_year} and {latest_year} — the two most recent years with enough "
                "recorded transactions to compare fairly."
                + (f" Excluded as still-accumulating (too few transactions recorded so far): {excluded_years}." if excluded_years else "")
            ),
            "trend_classification_rule": (
                f"A {change_pct:.0f}%+ change in a product's total revenue between the two years is "
                "INCREASING/DECREASING, otherwise STEADY. Products with zero revenue in both years are omitted."
            ),
            "products": trends,
        }

    def _top_customers(self, df) -> dict[str, Any]:
        import pandas as pd

        if "client_name" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_client = df.assign(_rev=revenue).groupby("client_name")["_rev"].sum().sort_values(ascending=False)
        return {
            "data_quality": "real",
            "top_customers": [{"client": c, "revenue": float(v)} for c, v in by_client.head(15).items()],
        }

    def _revenue_analysis(self, df) -> dict[str, Any]:
        from agent_core.agents._shared_sales_data import monthly_revenue_series

        series = monthly_revenue_series(df)
        if series is None or series.empty:
            return {"status": "DATA_NOT_AVAILABLE"}
        return {
            "data_quality": "real",
            "comparison_type": "historical (real chronological monthly series, unlike smart_accounts.py's month-name-only aggregate)",
            "monthly_revenue": {str(k): float(v) for k, v in series.items()},
        }

    def _growth_analysis(self, df) -> dict[str, Any]:
        import pandas as pd

        if "year" not in df.columns:
            return {"status": "DATA_NOT_AVAILABLE"}
        revenue = pd.to_numeric(df[self._revenue_col(df)], errors="coerce").fillna(0)
        by_year = df.assign(_rev=revenue).groupby("year")["_rev"].sum()
        years = sorted(by_year.index.tolist())
        if len(years) < 2:
            return {"status": "DATA_NOT_AVAILABLE"}
        growth = []
        for i in range(1, len(years)):
            prev, cur = years[i - 1], years[i]
            prev_v, cur_v = float(by_year[prev]), float(by_year[cur])
            pct = ((cur_v - prev_v) / prev_v * 100) if prev_v else None
            growth.append({"from": prev, "to": cur, "growth_pct": round(pct, 1) if pct is not None else None})
        return {
            "data_quality": "real",
            "caveat": "the most recent year in this data may be partial — see sales_summary.date_range",
            "year_over_year": growth,
        }

    @staticmethod
    def _detect_anomalies(df, risk_level: RiskLevel) -> tuple[list[dict], RiskLevel]:
        """Deterministic — percentage change against a real chronological
        series, no LLM call.

        Master task Part 1 fix — previously compared the full previous
        month's total against the CURRENT month's partial-to-date total
        (monthly_revenue_series()'s last two entries), which made a
        normal in-progress month look like a huge crash (confirmed live:
        reported an 84%+ drop for a June that had only 10 days of data).
        Now uses monthly_partial_safe_comparison() instead — same first-N-
        days window on both sides, so the comparison is never full-month-
        vs-partial-month."""
        from agent_core.agents._shared_sales_data import monthly_partial_safe_comparison

        findings: list[dict] = []
        comparison = monthly_partial_safe_comparison(df)
        if comparison is None or comparison.get("change_pct") is None:
            return findings, risk_level
        change_pct = comparison["change_pct"]
        if change_pct <= -DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT:
            findings.append({
                "type": "monthly_revenue_drop",
                "severity": "high",
                "message": (
                    f"Revenue for the first {comparison['days_compared']} day(s) of "
                    f"{comparison['current_period_label']} is down {abs(change_pct):.1f}% versus the same "
                    f"first {comparison['days_compared']} day(s) of {comparison['previous_period_label']} — "
                    "a fair, partial-period-safe comparison, not a full-month figure."
                ),
                "value": round(change_pct, 1),
                "threshold": -DEFAULT_THRESHOLDS.REVENUE_DROP_PERCENT,
                "comparison_type": comparison["comparison_type"],
                "days_compared": comparison["days_compared"],
            })
            risk_level = RiskLevel.HIGH if risk_level != RiskLevel.CRITICAL else risk_level
        return findings, risk_level

    @staticmethod
    def _sales_risk(df, risk_level: RiskLevel) -> tuple[list[dict], RiskLevel]:
        from agent_core.agents._shared_sales_data import compute_concentration_risk

        findings = compute_concentration_risk(df, CONCENTRATION_RISK_PCT)
        new_risk = risk_level
        if findings and new_risk == RiskLevel.LOW:
            new_risk = RiskLevel.MEDIUM
        return findings, new_risk

    @staticmethod
    def _generate_recommendations(findings: list[dict]) -> list[str]:
        recs: list[str] = []
        for f in findings:
            if f["type"] == "monthly_revenue_drop":
                recs.append("Investigate the recent revenue drop — confirm whether it reflects an incomplete period before acting.")
            elif f["type"] == "customer_concentration":
                recs.append("Consider diversifying the customer base — a single client represents a large share of revenue.")
            elif f["type"] == "product_concentration":
                recs.append("Consider diversifying product/category mix to reduce concentration risk.")
        return recs

    @staticmethod
    def _build_summary(status: AgentStatus, findings: list[dict], errors: list[str], df) -> str:
        if status == AgentStatus.FAILED:
            return "Sales Intelligence Agent could not retrieve data: " + "; ".join(errors)
        high = [f for f in findings if f.get("severity") == "high"]
        if high:
            return f"Sales analysis complete — {len(high)} high-severity finding(s): " + \
                "; ".join(f["message"] for f in high)
        if status == AgentStatus.PARTIAL:
            return "Sales analysis partially complete — some sources were unavailable: " + "; ".join(errors)
        return f"Sales analysis complete — {len(df)} transactions analyzed, no high-severity findings."
