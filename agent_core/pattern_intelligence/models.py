"""Pattern record schema and deterministic id generation — Phase 32.

A pattern is an OBSERVATION, never a prediction, score, or classification.
This module intentionally does not expose any field or status value that
could be read as churn/risk/propensity/health/probability — the Phase 32
spec forbids all of those explicitly. Every generated pattern record uses
ONLY the vocabulary defined here.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any

# -- status values -----------------------------------------------------
# A pattern with a real, deterministically-computed direction/observation.
STATUS_OBSERVED = "OBSERVED_CHANGE"
# Not enough real history existed to compute this pattern honestly.
STATUS_INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
# The underlying event type produced zero real records for this scope.
STATUS_NO_DATA = "NO_DATA"
# A specific sub-capability (e.g. quotation-to-sale linkage) has no
# reliable data-model support at all — never silently invented.
STATUS_UNAVAILABLE = "UNAVAILABLE"

# -- data quality ---------------------------------------------------------
# The ONLY value this package's real service functions ever emit in
# production. Tests use a clearly-named synthetic fixture path and must
# never allow this constant to be overridden to look like real data.
DATA_QUALITY_REAL = "REAL_DATA"

ENGINEERING_DEFAULT_TREND_THRESHOLD_PCT = 15.0
ENGINEERING_DEFAULT_ANOMALY_THRESHOLD_PCT = 40.0


def new_pattern_id(pattern_type: str, scope: str, scope_id: str, period_key: str) -> str:
    """Deterministic — the SAME pattern computed from the SAME inputs
    always produces the SAME pattern_id, so repeated generation is
    idempotent rather than accumulating duplicate ids (Part 9 / Part 13
    'deterministic repeated execution')."""
    digest = hashlib.sha256(f"{pattern_type}|{scope}|{scope_id}|{period_key}".encode("utf-8")).hexdigest()[:16]
    return f"pattern_{digest}"


def build_pattern_record(
    *,
    pattern_type: str,
    scope: str,  # "CUSTOMER" | "BUSINESS"
    canonical_customer_id: str | None,
    status: str,
    summary: str,
    metrics: dict[str, Any],
    period: dict[str, Any] | None,
    evidence_count: int,
    source_categories: list[str],
    data_quality_status: str = DATA_QUALITY_REAL,
    identity_status: str | None = None,
    provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    period = period or {}
    period_key = "|".join(str(period.get(k, "")) for k in sorted(period)) or "no_period"
    scope_id = canonical_customer_id or "business"
    return {
        "pattern_id": new_pattern_id(pattern_type, scope, scope_id, period_key),
        "scope": scope,
        "canonical_customer_id": canonical_customer_id,
        "pattern_type": pattern_type,
        "status": status,
        "summary": summary,
        "metrics": metrics,
        "period": period,
        "evidence_count": evidence_count,
        "source_categories": sorted(set(source_categories)),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "data_quality_status": data_quality_status,
        "identity_status": identity_status,
        "provenance": provenance or {},
    }
