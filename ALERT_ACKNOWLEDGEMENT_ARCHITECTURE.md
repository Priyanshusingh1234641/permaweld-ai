# Alert Acknowledgement — Architecture

## What acknowledgement means (and does not mean)

Acknowledgement means **only** "an authorized user has seen/reviewed this specific alert occurrence." It never means:

- The business issue is fixed.
- The outstanding balance was collected.
- Stock was replenished.
- A duplicate quotation was corrected.

This is the literal, unambiguous meaning Part 3 specified, so it was implemented directly — no clarification was needed.

## States: `ACTIVE` → `ACKNOWLEDGED` only

No `RESOLVED` state exists anywhere in this feature. There is no existing rule anywhere in this codebase for when a business issue is considered "fixed" (confirmed by the audit — see `SMART_PHASE8_ARCHITECTURE_AUDIT.md` §4), and inventing one was explicitly out of scope. `ACTIVE` is the implicit default (no matching acknowledgement record, or an acknowledgement whose stored explanation no longer matches — see below); `ACKNOWLEDGED` is set only by an explicit, authorized human action.

## Persistence — reuses the Kill Switch's precedent, not a new architecture

`agent_core/alerts/alert_acknowledgement_store.py::AlertAcknowledgementStore` — a plain JSON file (`data/agent_reports/alert_acknowledgements.json`), the exact durable-JSON-file convention `agent_core/operations/kill_switch.py` already established. This was a deliberate choice among the audited precedents (Approval Engine's in-memory `history`, Kill Switch's disk-persisted history, Daily Snapshot's keyed JSON store, Activity Log's append-only JSON): acknowledgement, like the kill switch, is a low-risk, directly-authorized state change that must survive a routine FastAPI restart — an acknowledgement silently reset on every reload would defeat the entire point of asking a human to review an alert once.

Record shape (mirrors Kill Switch's `{changed_by, role, previous_value, new_value, reason, timestamp}` pattern, adapted):

```json
{
  "<alert_id>": {
    "alert_id": "outstanding:clients_at_critical_risk:OutstandingAgent.findings",
    "explanation": "2 client(s) classified CRITICAL risk.",
    "acknowledged_by": "priyanshu",
    "role": "md",
    "acknowledged_at": "2026-09-05T09:00:00+00:00",
    "history": [
      {"event": "acknowledged", "username": "priyanshu", "role": "md", "timestamp": "2026-09-05T09:00:00+00:00", "explanation": "2 client(s) classified CRITICAL risk."}
    ]
  }
}
```

Re-acknowledging the same alert appends a new history entry (never overwrites the trail) and updates the top-level `acknowledged_by`/`role`/`acknowledged_at` to the most recent acknowledger.

## Required fields — all present (Part 3)

Alert ID (`alert_id`), user (`acknowledged_by`/`username`), role (`role`), timestamp (`acknowledged_at`/`timestamp`) are recorded on every acknowledgement and preserved in `history` — nothing is overwritten or lost across re-acknowledgements.

## Never modifies source business data

Confirmed structurally: `AlertAcknowledgementStore` reads and writes only its own JSON file. No function in this module imports, reads, or writes any outstanding/stock/quotation/Tally data. Verified by test (`test_acknowledgement_never_touches_business_data_files`): after an acknowledgement, exactly one file exists in the store directory, and it is `alert_acknowledgements.json`.

## Never routed through the Approval Engine or Safe Action Framework (Part 10)

Acknowledging an alert is not business execution: it never creates an `ApprovalCandidate`, never calls `ApprovalEngine`, and never calls `SafeActionExecutor`. Verified by test (`test_acknowledging_never_creates_an_approval_candidate_or_touches_the_approval_engine`): the Approval Engine's own record count is unchanged before and after an acknowledgement.

## The condition-changed → reactivation rule (satisfies "must not hide a new critical alert")

An acknowledgement is recorded against the exact `(alert_id, explanation)` pair a human actually reviewed — not the `alert_id` alone. `alert_id` is deliberately coarse (`category:type:source`, excluding the free-text explanation, per `ALERT_DEDUPLICATION_RULES.md`), so the SAME `alert_id` can recur with a materially different explanation (e.g. "2 client(s) classified CRITICAL risk." → "5 client(s)..."). `get_status(alert_id, current_explanation)` reports `ACKNOWLEDGED` **only** when the stored explanation still matches the current one — otherwise it honestly reports `ACTIVE` again, because the acknowledging user never actually saw this new version. This is a non-arbitrary rule derived directly from data already being compared (stored vs. current explanation text), not a fabricated time-based expiry — and it is the concrete mechanism that satisfies Part 3's explicit "acknowledgement must never hide a new critical alert" requirement. Verified by test (`test_changed_explanation_reactivates_the_alert`).

## Role rules (Part 3 — reuses existing role gates, no new role system)

Acknowledging (or listing acknowledgements for) an alert requires the SAME role authorization the alert's own category already requires to be **seen** — `agent_core/alerts/alert_categories.py::ALERT_CATEGORY_ROLES`, the identical mapping the Alert Center page itself uses:

| Category | Who may acknowledge |
|---|---|
| outstanding | md, desk3 |
| stock | md, desk4 |
| quotation | md, desk1, desk2 |
| automation, data_quality, sales | md only |

MD may acknowledge every category (the one role with cross-desk administrative authority throughout this codebase). A desk role attempting to acknowledge a category outside its own is rejected (`403 Forbidden`) by `agent_core/alerts/acknowledgement_service.py::acknowledge_alert()` — the exact same check the frontend already uses to decide whether to even show the "Mark as reviewed" button, so a role can never acknowledge something it could not have seen in the first place.

## Frontend

`next-app/lib/domain/alert-center.ts::applyAcknowledgements()` overlays the fetched acknowledgement records onto already-built `UnifiedAlert`s (setting `status`) — a pure display-field change, never a mutation of business data. `components/alerts/alert-list.tsx`'s `AlertCard` shows an `ACTIVE`/`ACKNOWLEDGED` badge and, only when `actions.canAcknowledge(alert)` is true and the alert is currently `ACTIVE`, a "Mark as reviewed" button.

## Data flow

```
User clicks "Mark as reviewed"
        │
        ▼
POST /api/alert-acknowledgements/acknowledge  (Express, requireAuth)
  { alert_id, category, explanation, role: req.user.role, username: req.user.username }
        │
        ▼
POST /alert-acknowledgements/acknowledge  (FastAPI, x-internal-secret required)
        │
        ▼
agent_core.alerts.acknowledgement_service.acknowledge_alert()
  1. role in KNOWN_ROLES?           else 403
  2. role_can_see_category(role, category)?   else 403
  3. AlertAcknowledgementStore.acknowledge()  →  disk-persisted JSON
```
