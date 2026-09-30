# Alert Deduplication Rules

## Identity strategy

Every `UnifiedAlert.id` is deterministic: `${category}:${type-or-equivalent}:${source}` (see `next-app/lib/domain/alert-center.ts`, e.g. `outstanding:clients_at_critical_risk:OutstandingAgent.findings`). This mirrors — but does not literally import — the fingerprint concept `agent_core/automation/event_deduplication.py` already uses for automation events (`f"{event_type}:{source}"`, confirmed in the Phase 7 architecture audit): the underlying idea (identity = type + origin, deliberately excluding the free-text explanation/payload) is reused; the frontend has its own separate implementation because `event_deduplication.py` dedups internal `AutomationEvent`s feeding the orchestrator, not user-facing alerts — no such alert-identity abstraction existed anywhere in the codebase before this phase (confirmed by the audit).

Never random: no `crypto.randomUUID()`, no timestamp component in the id. The exact same underlying condition (same category, same type, same source) always produces the exact same id, on every independent fetch, forever — this is what makes deduplication possible without persisting anything.

## Deduplication window

There is **no persisted alert store** in this phase (a deliberate choice — see `SMART_PHASE7_ARCHITECTURE_AUDIT.md` §5: no new backend state was added). Every alert is re-derived fresh, on every render, from whatever the currently-fetched authoritative responses contain. Consequently:

- **Within one aggregation pass**, `dedupeAlerts()` collapses any duplicate ids (first occurrence wins) via a `Map` keyed by id — this handles the case where, in principle, the same condition could be represented in two different fields of the same or a related response.
- **Across time**, the "window" is simply each source's own existing TanStack Query cadence — `outstanding-intelligence`/`stock-intelligence` (5-minute `staleTime`), `quotation-intelligence-summary` (30s `staleTime`), `automation-status`/`approvals` (15–20s `refetchInterval`). There is no separate, invented dedup timer — the alert list is exactly as fresh as the page's own existing polling already makes it, and no faster.
- Because identity is deterministic and nothing is appended to a growing list, **the same recurring real condition can never spawn an unlimited number of alert entries** — every fetch that still contains that condition produces the same single id, which collapses to the same single card. Verified in `tests/alert-center.test.ts` ("never produces unlimited duplicates for the same recurring condition across repeated calls").

## When an alert becomes active again

An alert "reactivates" simply by reappearing in a subsequent fetch of its source, because the real underlying condition still exists (e.g., a customer's outstanding balance is still critical, a circuit breaker is still open). There is no separate "acknowledge" or "snooze" state in this phase — every alert shown is a live reflection of current authoritative data, never a historical log a human must clear. If the underlying source stops reporting the condition (e.g. the customer pays down their balance and `OutstandingAgent` no longer flags them), the alert simply disappears from the next fetch — honestly, because it is no longer true, not because it was dismissed.

## What this deliberately does NOT do

- Does not hide a genuinely recurring issue — an alert that is still true every time it's fetched is shown every time, exactly as Part 3 requires ("Do not hide real recurring issues").
- Does not suppress an alert for a cool-down period after a human views it — there is no "seen" state; every viewer sees the current real condition.
- Does not merge alerts from different sources into one entry even if their explanations look similar — identity is scoped to `category:type:source`, so an outstanding alert and a stock alert about the same customer/product name remain two distinct entries, correctly, since they come from two different authoritative pipelines.
