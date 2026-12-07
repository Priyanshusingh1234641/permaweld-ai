"""Outstanding Intelligence Agent — Phase 3.

Built entirely on smart_accounts.py's now-corrected load_outstanding() /
calculate_outstanding_analysis() (Phase 2.5's header-row fix + Phase 3's
aging-bucket fix — see OUTSTANDING_FIX_REPORT.md and
AGING_ANALYSIS_REPORT.md). No parallel outstanding-calculation system was
created, per instructions — this agent calls the existing, corrected
function directly rather than re-parsing the source Excel file itself.

READ ONLY. Never writes to outstanding_data.xlsx, never calls any
messaging/notification function, never sets requires_approval. Returns
findings, a deterministic risk classification per client, and a
recommendation list — all for a human to act on.

Risk classification rule (see OUTSTANDING_AGENT_CAPABILITY_REPORT.md Part 5):
amount + overdue-bucket only — explainable, deterministic, no ML, no
invented "historical risk" variable (no such data exists in this codebase).
"""
from __future__ import annotations

from typing import Any

from agent_core.base.agent_context import AgentContext
from agent_core.base.agent_result import AgentResult, AgentStatus, RiskLevel
from agent_core.base.base_agent import BaseAgent

CAPABILITIES = {
    "TOTAL_OUTSTANDING",
    "AGING_ANALYSIS",
    "OVERDUE_ANALYSIS",
    "RISK_ANALYSIS",
    "COLLECTION_PRIORITY",
    "CUSTOMER_ANALYSIS",
    "TREND_ANALYSIS",
}
DEFAULT_CAPABILITIES = [
    "TOTAL_OUTSTANDING", "AGING_ANALYSIS", "OVERDUE_ANALYSIS",
    "RISK_ANALYSIS", "COLLECTION_PRIORITY", "CUSTOMER_ANALYSIS",
]

SEVERITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]


class OutstandingAgent(BaseAgent):
    agent_id = "outstanding_agent"
    agent_name = "Outstanding Intelligence Agent"
    description = (
        "Read-only receivables analysis built on smart_accounts.py's "
        "corrected outstanding calculation. Never sends collection "
        "messages, never modifies balances."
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

        result = self._safe_call("outstanding_analysis", errors, self._load_outstanding_analysis)
        per_client = self._safe_call("per_client_rows", errors, self._load_per_client_rows)

        if "TOTAL_OUTSTANDING" in capabilities:
            data["total_outstanding"] = self._total_outstanding(result)

        if "AGING_ANALYSIS" in capabilities:
            data["aging_analysis"] = self._aging_analysis(result)

        if "OVERDUE_ANALYSIS" in capabilities:
            data["overdue_analysis"] = self._overdue_analysis(result)

        client_risk = None
        if per_client is not None:
            client_risk = self._classify_client_risk(per_client)

        if "RISK_ANALYSIS" in capabilities:
            data["risk_analysis"] = self._risk_analysis(client_risk, findings)
            if client_risk:
                worst = max((c["risk"] for c in client_risk), key=SEVERITY_ORDER.index, default="LOW")
                risk_level = {
                    "LOW": RiskLevel.LOW, "MEDIUM": RiskLevel.MEDIUM,
                    "HIGH": RiskLevel.HIGH, "CRITICAL": RiskLevel.CRITICAL,
                }[worst]

        if "COLLECTION_PRIORITY" in capabilities:
            data["collection_priority"] = self._collection_priority(client_risk)

        if "CUSTOMER_ANALYSIS" in capabilities:
            data["customer_analysis"] = self._customer_analysis(result)

        if "TREND_ANALYSIS" in capabilities:
            data["trend_analysis"] = {
                "status": "DATA_NOT_AVAILABLE",
                "reason": (
                    "No persisted historical snapshot of past outstanding totals exists "
                    "anywhere in this codebase — only a single current snapshot. See "
                    "OUTSTANDING_AGENT_CAPABILITY_REPORT.md."
                ),
            }

        recommendations = self._generate_recommendations(findings, client_risk)

        status = AgentStatus.SUCCESS if not errors else (
            AgentStatus.PARTIAL if data else AgentStatus.FAILED
        )
        summary = self._build_summary(status, result, findings, errors)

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
    # Data loading — reuses the existing, corrected smart_accounts.py
    # functions directly. No parallel calculation.
    # ------------------------------------------------------------------

    @staticmethod
    def _load_outstanding_analysis() -> dict:
        from smart_accounts import calculate_outstanding_analysis

        return calculate_outstanding_analysis()

    @staticmethod
    def _load_per_client_rows():
        """The corrected per-row DataFrame (client_name + pending_amount +
        one populated aging-bucket column per row) — used only for risk
        classification, which needs per-row bucket membership that the
        aggregated calculate_outstanding_analysis() result doesn't expose."""
        from smart_accounts import load_outstanding

        return load_outstanding()

    def _safe_call(self, label: str, errors: list[str], fn):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}: {exc}")
            return None

    # ------------------------------------------------------------------
    # Capabilities
    # ------------------------------------------------------------------

    @staticmethod
    def _total_outstanding(result: dict | None) -> dict[str, Any]:
        if result is None:
            return {"status": "DATA_NOT_AVAILABLE"}
        return {
            "data_quality": "real",
            "source": "smart_accounts.calculate_outstanding_analysis() (Phase 2.5-corrected)",
            "total_outstanding": result["total_outstanding"],
            "overdue_count": result["overdue_count"],
            # MASTER TASK v3 — forwards calculate_outstanding_analysis()'s
            # own data_source ("tally_ledger_level"/"excel_outstanding"/
            # "excel_billing"/"none") so callers (e.g. the JARVIS tool)
            # can show the right freshness label — a file-mtime check on
            # outstanding_data.xlsx is misleading once Tally is primary.
            "data_source": result.get("source"),
        }

    @staticmethod
    def _aging_analysis(result: dict | None) -> dict[str, Any]:
        if result is None:
            return {"status": "DATA_NOT_AVAILABLE"}
        # MASTER TASK v3 — ledger-level is the primary outstanding source;
        # bill-wise ageing is NOT_AVAILABLE from Tally in this environment
        # (confirmed repeatedly this session). An empty aging dict here
        # means "we don't know", never "zero overdue" — reporting a
        # fabricated reconciles_with_total=False against it would be a
        # false "doesn't reconcile" signal, not an honest "not available"
        # one, so this is checked explicitly rather than inferred from an
        # empty dict (which the Phase 3 Excel bug this test guards against
        # would also have produced, for a different, real reason).
        if result.get("ageing_available") is False:
            return {"status": "DATA_NOT_AVAILABLE", "reason": "Tally bill-wise ageing is not available in this environment; ledger-level total_outstanding is the primary figure instead."}
        aging = result.get("aging", {})
        # The ageing buckets describe the BILL REGISTER, so they must be
        # reconciled against the bill-wise total — not against
        # total_outstanding, which since 2026-12-07 is the HEADLINE and
        # is Tally's Balance Sheet ledger balance by default (owner
        # instruction; see agent_core/outstanding_intelligence/
        # headline_source.py). Comparing buckets to the headline made the
        # Outstanding page show "DATA RECONCILIATION ERROR — aging
        # buckets do not sum to the authoritative total" for a difference
        # that is expected, explained, and already reported on its own
        # reconciling line. `reconciles_with_headline` keeps the
        # headline comparison visible as its own, separate fact.
        bill_wise_total = result.get("bill_wise_total")
        reconcile_against = bill_wise_total if bill_wise_total is not None else result.get("total_outstanding")
        headline_total = result.get("total_outstanding")
        # bool(...) is required here: comparing numpy.float64 values (as
        # calculate_outstanding_analysis()'s aging dict and
        # total_outstanding both are) produces numpy.bool_, which
        # FastAPI's jsonable_encoder cannot serialize (confirmed this
        # session — a real 500 error, not a hypothetical one).
        return {
            "data_quality": "real",
            "source": "smart_accounts.calculate_outstanding_analysis()['aging'] — the bill register (Bills Receivable)",
            "buckets": aging,
            "reconciles_with_total": bool(
                reconcile_against is not None and abs(sum(aging.values()) - reconcile_against) < 0.01
            ),
            "reconciled_against": "bill_wise_total",
            "reconciles_with_headline": bool(
                headline_total is not None and abs(sum(aging.values()) - headline_total) < 0.01
            ),
            "headline_reconciliation": result.get("reconciliation") or {},
        }

    @staticmethod
    def _overdue_analysis(result: dict | None) -> dict[str, Any]:
        if result is None:
            return {"status": "DATA_NOT_AVAILABLE"}
        # MASTER TASK v3 — see _aging_analysis() above: an empty aging
        # dict when ageing_available is False means "unknown", never
        # "zero" — 0 would understate real overdue risk, not report it
        # honestly.
        if result.get("ageing_available") is False:
            return {"status": "DATA_NOT_AVAILABLE", "reason": "Tally bill-wise ageing is not available in this environment."}
        aging = result.get("aging", {})
        overdue_90_plus = aging.get("90-180", 0) + aging.get("180-360", 0) + aging.get("360+", 0)
        return {
            "data_quality": "real",
            "overdue_90_plus_days": overdue_90_plus,
            "overdue_90_plus_pct_of_total": (
                round(overdue_90_plus / result["total_outstanding"] * 100, 1)
                if result["total_outstanding"] else 0
            ),
        }

    @staticmethod
    def _classify_client_risk(df) -> list[dict[str, Any]]:
        from agent_core.agents._shared_outstanding_risk import classify_client_risk

        return classify_client_risk(df)

    @staticmethod
    def _risk_analysis(client_risk: list[dict] | None, findings: list[dict]) -> dict[str, Any]:
        if not client_risk:
            return {"status": "DATA_NOT_AVAILABLE"}
        from agent_core.agents._shared_outstanding_risk import critical_risk_message, risk_counts

        counts = risk_counts(client_risk)
        if counts["CRITICAL"] > 0:
            findings.append({
                "type": "clients_at_critical_risk",
                "severity": "high",
                "message": critical_risk_message(counts["CRITICAL"]),
                "value": counts["CRITICAL"],
            })
        return {
            "data_quality": "derived — deterministic rule, not ML",
            "rule": "highest aging-bucket severity per client, escalated to CRITICAL if total pending >= OUTSTANDING_AGING_CRITICAL_AMOUNT",
            "counts_by_risk": counts,
        }

    @staticmethod
    def _collection_priority(client_risk: list[dict] | None) -> dict[str, Any]:
        if not client_risk:
            return {"status": "DATA_NOT_AVAILABLE"}
        return {
            "data_quality": "derived",
            "ordering": "risk severity (CRITICAL first), then amount (highest first)",
            "top_priority": client_risk[:15],
        }

    @staticmethod
    def _customer_analysis(result: dict | None) -> dict[str, Any]:
        if result is None:
            return {"status": "DATA_NOT_AVAILABLE"}
        return {
            "data_quality": "real",
            "source": "calculate_outstanding_analysis()['top_outstanding']",
            "top_outstanding_clients": result.get("top_outstanding", []),
        }

    @staticmethod
    def _generate_recommendations(findings: list[dict], client_risk: list[dict] | None) -> list[str]:
        recs: list[str] = []
        for f in findings:
            if f["type"] == "clients_at_critical_risk":
                recs.append("Prioritize collection follow-up on CRITICAL-risk clients first.")
        if client_risk:
            critical_clients = [c["client"] for c in client_risk if c["risk"] == "CRITICAL"]
            if critical_clients:
                recs.append(f"Review these accounts first: {', '.join(critical_clients[:5])}.")
        return recs

    @staticmethod
    def _build_summary(status: AgentStatus, result: dict | None, findings: list[dict], errors: list[str]) -> str:
        if status == AgentStatus.FAILED:
            return "Outstanding Agent could not retrieve any data: " + "; ".join(errors)
        high = [f for f in findings if f.get("severity") == "high"]
        if high:
            return f"Outstanding analysis complete — {len(high)} high-severity finding(s): " + \
                "; ".join(f["message"] for f in high)
        if status == AgentStatus.PARTIAL:
            return "Outstanding analysis partially complete — some sources were unavailable: " + "; ".join(errors)
        if result:
            # Real crash found by the no-Excel guard test, 2026-12-06:
            # this formatted `result['total_outstanding']` unconditionally
            # and raised TypeError the moment that was None. None is the
            # DATA_NOT_AVAILABLE case — Tally has no bill-wise
            # receivables synced for the current company — which is now a
            # genuinely reachable, correct state (owner requirement 3:
            # "show 'Not available' ... NEVER fall back to any Excel
            # file"), so it must read as a plain honest sentence rather
            # than crash the agent.
            total = result.get("total_outstanding")
            if total is None:
                reason = result.get("reason") or "Tally has no bill-wise outstanding data for the current company."
                return f"Outstanding is not available right now — {reason}"
            return f"Outstanding analysis complete — total outstanding Rs {total:,.0f}, no critical-risk clients."
        return "Outstanding analysis complete."
