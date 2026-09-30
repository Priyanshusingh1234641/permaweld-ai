"""Legacy /alerts endpoint role-based group filtering — Smart Features
Phase 8 Part 1. See LEGACY_ALERT_ENDPOINT_SECURITY_REPORT.md for the full
audit and decision record.

Kept deliberately separate from alert_categories.py's ALERT_CATEGORY_ROLES
(the Smart Alert Center's own taxonomy: outstanding/stock/quotation/
automation/data_quality/sales) because this legacy endpoint's four groups
(outstanding/billing/stock/tender) are an older, different vocabulary —
conflating the two would blur genuinely distinct category systems. Each
mapping below mirrors the SAME role array the analogous domain page
already uses elsewhere in this codebase (ACCOUNTS_ROLES, INVOICES_ROLES,
STOCK_ROLES, TENDER_ROLES) — never an invented permission.
"""
from __future__ import annotations

from typing import Any

LEGACY_GROUP_ROLES: dict[str, frozenset[str]] = {
    "outstanding": frozenset({"md", "desk3"}),  # ACCOUNTS_ROLES
    "billing": frozenset({"md", "desk1"}),      # INVOICES_ROLES
    "stock": frozenset({"md", "desk4"}),        # STOCK_ROLES
    "tender": frozenset({"md", "desk2"}),       # TENDER_ROLES
}

KNOWN_ROLES = frozenset({"md", "desk1", "desk2", "desk3", "desk4"})


def filter_legacy_alerts_for_role(data: dict[str, Any], role: str) -> dict[str, Any]:
    """Never fabricates or merges — simply omits a group the role isn't
    authorized for, then recomputes the counts from what's actually
    returned, so the header counts always match the visible groups, never
    the unfiltered totals."""
    groups = {group: (data["groups"].get(group, []) if role in allowed else []) for group, allowed in LEGACY_GROUP_ROLES.items()}
    all_alerts = [a for items in groups.values() for a in items]
    return {
        "groups": groups,
        "critical_count": len([a for a in all_alerts if a.get("priority") == "CRITICAL"]),
        "high_count": len([a for a in all_alerts if a.get("priority") == "HIGH"]),
        "total_count": len(all_alerts),
    }
