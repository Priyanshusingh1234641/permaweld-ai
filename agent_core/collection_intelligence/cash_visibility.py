"""Payment Collection Intelligence — near-term cash visibility, Phase 59 Section 4.

Section 4 requires separating confirmed figures from estimates and never
representing outstanding invoices as cash already received. This module
does neither forecasting nor probability-weighting: it buckets REAL
per-bill outstanding rows (smart_accounts.load_outstanding() — the exact
same authoritative per-bill data agent_core/outstanding_intelligence
already uses) by their REAL recorded due_date. A bucket total is "the
amount that becomes contractually due in this window, based on recorded
due dates" — never a prediction of when or whether it will actually be
paid.

smart_accounts.load_outstanding()'s own `overdue_days` column is NOT used
here: it is `.clip(lower=0)`'d, so a not-yet-due bill and a bill due today
both read 0 — that column cannot distinguish "due in 3 days" from "due in
30 days". This module instead computes `(due_date - as_of).days` directly
from the real `due_date` column (never floored), which load_outstanding()
also exposes.

Bills with a missing or unparseable due_date are EXCLUDED from every
bucket and reported separately (count + amount) — Section 2's explicit
rule: "Never infer that an invoice is overdue when its due date is
unavailable or unreliable" applies symmetrically here: never infer it is
NOT yet due either. An unknown due date is unknown, not zero risk.
"""
from __future__ import annotations

from datetime import date
from typing import Any

BUCKET_ORDER = ["overdue", "due_0_7", "due_8_15", "due_16_30", "due_31_60", "due_60_plus"]
BUCKET_LABELS = {
    "overdue": "Already overdue (past due date)",
    "due_0_7": "Due within 7 days",
    "due_8_15": "Due in 8-15 days",
    "due_16_30": "Due in 16-30 days",
    "due_31_60": "Due in 31-60 days",
    "due_60_plus": "Due in 60+ days",
}


def _bucket_for(days_to_due: int) -> str:
    if days_to_due < 0:
        return "overdue"
    if days_to_due <= 7:
        return "due_0_7"
    if days_to_due <= 15:
        return "due_8_15"
    if days_to_due <= 30:
        return "due_16_30"
    if days_to_due <= 60:
        return "due_31_60"
    return "due_60_plus"


def compute_near_term_cash_visibility(as_of: date) -> dict[str, Any]:
    from smart_accounts import load_outstanding

    df = load_outstanding()
    buckets: dict[str, dict[str, Any]] = {
        key: {"label": BUCKET_LABELS[key], "amount": 0.0, "bill_count": 0} for key in BUCKET_ORDER
    }
    excluded_unknown_due_date = {"amount": 0.0, "bill_count": 0}

    if df is None or df.empty or "due_date" not in df.columns or "pending_amount" not in df.columns:
        return {
            "as_of": as_of.isoformat(),
            "status": "DATA_NOT_AVAILABLE",
            "reason": "Outstanding source has no usable due_date/pending_amount columns.",
            "buckets": list(buckets.values()),
            "bucket_order": BUCKET_ORDER,
            "excluded_unknown_due_date": excluded_unknown_due_date,
            "total_scheduled_amount": 0.0,
            "data_authority_note": (
                "Buckets are computed directly from smart_accounts.load_outstanding()'s real "
                "due_date and pending_amount columns — the same authoritative per-bill data "
                "OutstandingAgent uses. No forecast, no probability-weighting, no assumed "
                "collection rate."
            ),
        }

    import pandas as pd

    as_of_ts = pd.Timestamp(as_of)
    for _, row in df.iterrows():
        amount = float(row.get("pending_amount") or 0)
        due_date = row.get("due_date")
        if pd.isna(due_date):
            excluded_unknown_due_date["amount"] += amount
            excluded_unknown_due_date["bill_count"] += 1
            continue
        days_to_due = (pd.Timestamp(due_date) - as_of_ts).days
        bucket_key = _bucket_for(days_to_due)
        buckets[bucket_key]["amount"] += amount
        buckets[bucket_key]["bill_count"] += 1

    for b in buckets.values():
        b["amount"] = round(b["amount"], 2)
    excluded_unknown_due_date["amount"] = round(excluded_unknown_due_date["amount"], 2)
    total_scheduled = round(sum(b["amount"] for b in buckets.values()), 2)

    return {
        "as_of": as_of.isoformat(),
        "status": "AVAILABLE",
        "buckets": [buckets[k] for k in BUCKET_ORDER],
        "bucket_order": BUCKET_ORDER,
        "excluded_unknown_due_date": excluded_unknown_due_date,
        "total_scheduled_amount": total_scheduled,
        "data_authority_note": (
            "Buckets are computed directly from smart_accounts.load_outstanding()'s real "
            "due_date and pending_amount columns — the same authoritative per-bill data "
            "OutstandingAgent uses. No forecast, no probability-weighting, no assumed "
            "collection rate. A bucket total is the amount contractually due in that window, "
            "not a prediction that it will be collected."
        ),
    }
