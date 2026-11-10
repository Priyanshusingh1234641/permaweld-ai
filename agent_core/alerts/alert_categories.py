"""Alert category → authorized-role mapping — Smart Features Phase 8.

Mirrors, verbatim, the SAME role arrays next-app/lib/domain/roles.ts and
next-app/lib/domain/alert-center.ts already use to gate each Smart Alert
Center category (see SMART_ALERT_CENTER_RULES.md) — restated here in
Python because this is the one place a backend permission check on an
acknowledgement request needs it. No new role or permission concept is
introduced; this is the same duplication-across-languages convention
fastapi_service/routers/outstanding_intelligence.py's `_require_accounts_role`
already establishes for the identical ("md","desk3") pair.

Sales alerts (Phase 8 Part 2) are sourced from the daily-summary endpoint,
which is md-only server-side (fastapi_service/routers/agent_core_test.py's
`_require_md`) — so "sales" is md-only here too, not a separately-invented
restriction.
"""
from __future__ import annotations

ALERT_CATEGORY_ROLES: dict[str, frozenset[str]] = {
    "outstanding": frozenset({"md", "desk3"}),          # ACCOUNTS_ROLES
    "stock": frozenset({"md", "desk4"}),                # STOCK_ROLES
    "quotation": frozenset({"md", "desk1", "desk2"}),   # QUOTATION_ROLES
    "automation": frozenset({"md"}),                    # agent-core/operations gate
    "data_quality": frozenset({"md"}),                  # agent-core/approvals gate
    "sales": frozenset({"md"}),                         # daily-summary's own md-only gate
    # MASTER TASK v3, Part 2 — the Data Accuracy Agent (agent_core/
    # data_accuracy/service.py). Deliberately a DIFFERENT category from
    # "data_quality" above (the Approval Engine's own, pre-existing,
    # in-memory-only discrepancy flags) — these are two unrelated things
    # that happen to sound similar; see alert_observation.py's own
    # docstring for why "data_quality" is excluded from the persisted
    # lifecycle categories while "data_accuracy" is not.
    "data_accuracy": frozenset({"md"}),
    # MASTER TASK v3, Item 8b (2026-11-10) — the NEW, Tally-based Smart
    # Stock Calculator (agent_core/stock_intelligence/smart_stock_
    # calculator.py), distinct from the OLDER, Excel-sourced "stock"
    # category above. Same role gate as its own dedicated endpoint
    # (fastapi_service/routers/smart_stock.py) and the pre-existing
    # "stock" category — both stock-domain alert sources are md/desk4.
    "smart_stock": frozenset({"md", "desk4"}),
}

KNOWN_ROLES = frozenset({"md", "desk1", "desk2", "desk3", "desk4"})


def role_can_see_category(role: str, category: str) -> bool:
    allowed = ALERT_CATEGORY_ROLES.get(category)
    if allowed is None:
        return False
    return role in allowed
