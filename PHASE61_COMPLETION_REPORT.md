# Phase 61 Completion Report — Critical Alert Notification

Explicitly out of scope per the user's instructions and not touched:
hosting, deployment, HTTPS/TLS cutover, NSSM installation. This phase is
purely an application feature, closing a real gap identified in
`PHASE11_SMART_FEATURE_ROADMAP.md` (items F2/F3/F6).

---

## 1. Audit summary (Phase 1)

A forked, read-only audit verified the roadmap against actual code
rather than trusting it. Finding: most Priority-A roadmap items are
already done or superseded by later phases (A6, G1, C4, I1/I2 and
others). The one genuinely incomplete, high-value gap:

**Critical-risk alerting exists but never notifies anyone.** Traced
directly in code:
- `agent_core/alerts/alert_observation.py::observe_current_alerts()` —
  already computes the real current alert set hourly (via the existing
  `alertObservationScheduler.ts` cron), each item tagged `CRITICAL`/
  `HIGH`/`MEDIUM`/`LOW`.
- `agent_core/alerts/alert_lifecycle_store.py::record_observation()` —
  already detects exactly which alerts are newly new/reactivated each
  run.
- **Nothing read that result and told anyone.** A human had to manually
  open the Alert Center. The legacy `alerts/alert_agent.py::
  check_outstanding_critical()`/`check_stock()` do send email, but only
  via `run_daily_alerts.py` — already confirmed dead/unregistered by the
  earlier production readiness audit.

Also confirmed: no TODO/FIXME debt beyond this, no dead-end dashboard
pages (51 checked), the one known duplicate-architecture issue
(`command_center.py`'s legacy endpoints alongside `agent_core`) is
pre-existing debt this phase did not need to touch.

## 2. Feature selected (Phase 2)

Presented to the user with the exact evidence above; confirmed before
any code was written. **Extend the existing hourly observation job**:
when a `CRITICAL`-severity alert newly appears or reactivates, send one
notification email to the business owner — reusing
`alerts/alert_agent.py::AlertAgent.send_email()` (the exact Gmail-SMTP
mechanism `health_monitor.py`'s active-recovery extension already uses;
no new alerting channel).

This adds zero new agents, schedulers, dashboards, or approval paths.

## 3. Implementation (Phase 3)

**Files changed:**
- `agent_core/alerts/alert_lifecycle_service.py` — new `_notify_new_critical_alerts()`
  function; `run_observation()` now accepts an injectable `send_email_fn`
  and calls it.
- `server/src/services/alertObservationScheduler.ts` — `AlertObservationJobStatus.lastSummary`
  type extended with the new `critical_notification_sent: boolean` field
  (the real Python response already included it; this just keeps the TS
  type honest).
- `tests/test_smart_phase9_alert_lifecycle.py` — new test coverage, and
  one pre-existing test fixed (see §4).

**Design decisions, each grounded in existing code/architecture:**
- Severity lookup reuses `AlertLifecycleStore.list_all()` — no new store
  method added just for this.
- Deduplicated by alert ID across `new_ids`/`reactivated_ids` — one email
  per run, listing every newly-critical item, never one email per alert.
- **Kill-Switch-gated** (`agent_core.operations.kill_switch.get_kill_switch().is_active`) —
  matching `PHASE11_SMART_FEATURE_ROADMAP.md`'s own original design
  intent for this exact feature ("New scheduled check + Kill-Switch-gated
  send"), caught on a re-read of the roadmap's exact wording after an
  initial implementation pass that didn't gate it. The underlying
  hourly observation/lifecycle-recording is unaffected either way — only
  the notification send is skipped while automation is disabled, mirroring
  how Action Center automation already respects the same switch.
- RBAC: no new API surface was added — `POST /agent-core/alert-lifecycle/observe`
  already requires `role == "md"` and has no Express route at all (no
  browser client can ever reach it), unchanged by this phase.
- Data Authority: the email body's `explanation` text is the exact same
  string the Alert Center already shows for that alert (sourced from
  the same authoritative `outstanding_intelligence_service`/
  `stock_intelligence_service` the live UI uses) — no new, parallel, or
  duplicated computation.
- No business data was modified — the only persisted state this phase
  writes to is `data/agent_reports/alert_lifecycle.json` (lifecycle
  bookkeeping, gitignored, explicitly documented as containing no
  customer names or financial amounts beyond the alert's own carried
  `source`/`explanation` fields — the identical scope the pre-existing
  Phase 9 store already had).

## 4. Testing (Phase 4)

**Mocked, isolated unit tests — 33 passed** (`tests/test_smart_phase9_alert_lifecycle.py`,
26 pre-existing + 7 new/changed). Every new test injects a mock
`send_email_fn`; none opens a real SMTP connection.

New coverage: no email when nothing is new/reactivated; no email when
the new alert isn't CRITICAL; email sent (with correct subject/body) for
a new CRITICAL alert; email sent for a resolved-then-reactivated
CRITICAL alert; multiple new CRITICALs produce exactly one combined
email (not one each); **Kill Switch active → no email, even for a
genuine CRITICAL alert** (isolated kill-switch instance, never the real,
shared one); `run_observation()` itself correctly wires the notification
through end-to-end.

**A regression caught and fixed before this ran**: the pre-existing
`test_run_observation_is_a_real_end_to_end_call` called the real
`run_observation()` with no mocking at all. Once this phase's change
gave that function a real-by-default email side effect, that test could
have sent a real email on every future test run if the real business
data happened to contain a genuine CRITICAL alert. Fixed by injecting a
mock there too — the exact same category of fix already applied to
`health_monitor.py`'s own tests earlier in this engagement.

**Live verification, clearly distinguished from the above (real data,
mocked send)**: ran the real, fully-wired `run_observation()` against
today's actual business data with only `send_email_fn` mocked (to avoid
an unannounced first real send). Result: 8 real alerts currently active,
all `HIGH`/`MEDIUM` severity — **directly confirmed** by reading
`data/agent_reports/alert_lifecycle.json`'s real severities afterward,
not inferred. `critical_notification_sent: False`, `mock_send.called:
False` — correct, not a bug, since no CRITICAL alert genuinely exists
right now.

**What was not, and could not responsibly be, live-verified**: an actual
end-to-end send of a real email for a real CRITICAL alert — because no
CRITICAL-severity alert exists in the business's real data at the time
of this phase. The decision logic that would trigger it is covered by
direct, synthetic-data unit tests (§ above); the real detection pipeline
that would feed it real severities is live-verified (above) against
today's real data. The combination of "real CRITICAL data exists" +
"real send fires" has not occurred and was not forced to occur.

**Regression / build checks:**
- FastAPI app: imports cleanly with the change (`import main` sanity check).
- Express: `npx tsc -p .` clean; `npm run build` clean; full suite
  **278 passed** (32 files).
- No other Python test file imports `alert_lifecycle_service`/
  `alert_lifecycle_store` (confirmed via repo-wide grep) — the targeted
  suite above is the complete relevant regression; the full ~1500-test
  backend suite was not re-run for this single-module, already-isolated
  change (a judgment call, stated plainly rather than silently skipped).
- No ESLint config exists for `server/` (a pre-existing gap, noted in
  earlier remediation work, unrelated to this phase).

**Role-based access**: unchanged — no new endpoint, no new role check
needed; the existing `md`-only, no-Express-route gate on `/observe`
covers this entirely.

**Business data**: confirmed unmodified. This phase never writes to any
`data/*.xlsx` file; the only write is the pre-existing, gitignored
`alert_lifecycle.json` bookkeeping file.

## 5. Known limitations

- Real end-to-end send (real CRITICAL data → real email) is unverified,
  for the honest reason given in §4 — not because it was skipped, but
  because the condition to trigger it doesn't currently exist in the
  business's real data.
- The email body currently lists `category` + `explanation` only (no
  direct link to the Alert Center). A follow-up could add one, but this
  was kept out of scope to stay narrow, per the "avoid broad
  refactoring" instruction.
- `F1` (daily MD briefing as a sent notification) and the
  roadmap's broader F-series notification batch remain open — this
  phase closed F2/F3/F6's core mechanism (the critical-severity path);
  F1 needs its own delivery-parameter decision, same as the roadmap
  already noted, and was not bundled into this phase.

## 6. Roadmap update

`PHASE11_SMART_FEATURE_ROADMAP.md`'s F2/F3/F6 rows updated to point to
this report with verified status (see diff).

---

**No live service was restarted. No production environment variable was
changed. No business data was modified.** This phase is additive,
isolated to the alert-lifecycle module, and gated behind the same Kill
Switch the roadmap always intended.
