# Alert Acknowledgement — Audit Trail Verification

Companion to `ALERT_ACKNOWLEDGEMENT_ARCHITECTURE.md`. This document is the evidence record: what was tested, how, and what the live system actually did.

## Persistence verification

| Check | Method | Result |
|---|---|---|
| Defaults to ACTIVE with no record | Unit test | Pass |
| Acknowledge → ACKNOWLEDGED | Unit test | Pass |
| State survives a fresh store instance, same directory (simulates a process restart) | Unit test (`test_state_persists_across_instances_same_dir`) | Pass |
| Acknowledging writes only its own JSON file, never business data | Unit test (`test_acknowledgement_never_touches_business_data_files`) — asserts exactly one file exists in the store directory after an acknowledgement | Pass |
| Live persistence to `data/agent_reports/alert_acknowledgements.json` | Live verification (fresh servers, this session) | Confirmed — a real `POST /alert-acknowledgements/acknowledge` call (via the FastAPI internal-secret header, simulating an Express-forwarded request) wrote a real record with a real ISO timestamp; the test artifact was removed afterward, as it was not real user data |

## Audit trail verification

| Required field (Part 3) | Present | Evidence |
|---|---|---|
| Alert ID | Yes | `record.alert_id`, test `test_audit_history_captures_alert_id_user_role_timestamp` |
| User | Yes | `record.acknowledged_by` / `history[].username` |
| Role | Yes | `record.role` / `history[].role` |
| Timestamp | Yes | `record.acknowledged_at` / `history[].timestamp` |
| History preserved across re-acknowledgement | Yes | `test_re_acknowledging_the_same_explanation_appends_to_history_not_overwrites` — asserts `len(history) == 2` after a second acknowledgement by a different user, and that the top-level record reflects the most recent acknowledger |

Live evidence (this session, redacted of the internal secret): acknowledging `outstanding:x:y` twice (once via an earlier smoke test, once via live verification) produced a `history` array with two distinct entries, each carrying its own `username`/`role`/`timestamp`/`explanation` — nothing was overwritten.

## "Must not modify business data" verification

Unit test `test_acknowledging_never_creates_an_approval_candidate_or_touches_the_approval_engine`: the Approval Engine's own record count (`get_approval_engine().list()`) is asserted equal before and after an acknowledgement — proving acknowledgement never creates an `ApprovalCandidate`, and by extension never enters the Approval Engine's PENDING→APPROVED→EXECUTED lifecycle or the Safe Action Framework it feeds.

No test or live call in this phase ever imported or invoked `SafeActionExecutor`, `ApprovalEngine.approve()`/`.execute()`, or any Tally/invoice/outstanding-write function from anywhere in the acknowledgement code path — confirmed by direct code inspection of `agent_core/alerts/acknowledgement_service.py` (its only imports are the store and the category-role mapping).

## Permission verification — unauthorized user cannot acknowledge restricted alerts

| Scenario | Method | Result |
|---|---|---|
| desk3 acknowledges an outstanding alert (its own category) | Unit test + live (`x-internal-secret`, role=desk3) | `200` |
| desk3 acknowledges a stock alert (not its category) | Unit test + live | `403` |
| desk1 acknowledges an automation alert | Unit test | `403` |
| An unrecognized role acknowledges anything | Unit test | `403` (rejected before the category check even runs) |
| `list` only returns acknowledgements for categories the requesting role can see | Unit test (`test_list_only_returns_categories_the_requesting_role_can_see`) + live (desk3's `list` response above) | desk3 saw its own outstanding acknowledgement and never a stock one, even though both existed in the store |

## Reactivation ("must not hide a new critical alert") verification

Unit test `test_changed_explanation_reactivates_the_alert`: an alert acknowledged with explanation "2 client(s) classified CRITICAL risk." is checked against a NEW explanation "3 client(s) classified CRITICAL risk." for the same `alert_id` — `get_status()` correctly returns `ACTIVE`, not `ACKNOWLEDGED`. Frontend-side equivalent verified in `next-app/tests/alert-center.test.ts::applyAcknowledgements` ("never hides a NEW critical alert").

## Critical alerts remain visible per documented rules

`AlertList`/`AlertCard` never hide an `ACKNOWLEDGED` alert — they show it with an `ACKNOWLEDGED` badge instead of an `ACTIVE` one, still grouped and sorted by severity exactly as before (see `SMART_ALERT_CENTER_RULES.md`'s CRITICAL→HIGH→MEDIUM→LOW ordering, unchanged by acknowledgement status). Verified in `next-app/tests/alert-center-page.test.tsx::"an ACKNOWLEDGED alert shows the ACKNOWLEDGED badge and no longer offers Mark as reviewed"` — the alert itself remains visible; only the action button is withdrawn.
