# Alert History — Data Model

## Storage

`data/agent_reports/alert_lifecycle.json` (relative to the FastAPI process's cwd, i.e. `fastapi_service/data/agent_reports/` in the real deployment — see `ALERT_LIFECYCLE_ARCHITECTURE.md`'s bug note). A single JSON object:

```json
{
  "records": { "<alert_id>": { ... LifecycleRecord ... } },
  "meta": { "activation_date": "<iso>|null", "run_log": [{"observed_at": "<iso>", "observed_count": <int>}, ...] }
}
```

## `LifecycleRecord` (per alert_id)

| Field | Type | Meaning |
|---|---|---|
| `alert_id` | string | Deterministic `category:type:source` identity — same formula the live UI uses |
| `category` | string | One of `outstanding`, `stock`, `quotation`, `sales`, `automation` (never `data_quality` — excluded, see Decision 2) |
| `type` | string | The real alert type from its source (e.g. `clients_at_critical_risk`) |
| `source` | string | The real originating entity/pipeline label |
| `severity` | `CRITICAL\|HIGH\|MEDIUM\|LOW` | The most recent real severity observed |
| `explanation` | string | The most recent real explanation text observed |
| `first_seen_at` | ISO timestamp | Set once, on the first-ever observation of this `alert_id` |
| `last_seen_at` | ISO timestamp | Updated on every observation that still finds this alert present |
| `status` | `ACTIVE\|RESOLVED` | `RESOLVED` when a genuine observation no longer includes this id |
| `history` | array | `{event, timestamp}` entries: `first_seen`, `resolved`, `reactivated` — capped at the most recent 100 |

## API response shape (`GET /api/alert-history/list`)

```json
{
  "records": [ /* LifecycleRecord, each with two extra fields added by the join below */ ],
  "meta": { "activation_date": "<iso>|null", "last_run_at": "<iso>|null", "run_count": <int> },
  "observation_gaps": [ { "gap_start": "<iso>", "gap_end": "<iso>", "missed_minutes": <float> }, ... ]
}
```

Each record additionally carries, joined at the API layer from the SEPARATE, unmodified Phase 8 acknowledgement store:

| Field | Type | Meaning |
|---|---|---|
| `acknowledgement_status` | `ACTIVE\|ACKNOWLEDGED` | `ACKNOWLEDGED` only if a stored acknowledgement's `explanation` still exactly matches this record's current `explanation` (Phase 8's existing reactivation-safety rule, unchanged) |
| `acknowledgement` | `{acknowledged_by, role, acknowledged_at}` \| `null` | Present only when `acknowledgement_status === "ACKNOWLEDGED"` |

## Role-based visibility

`records` only ever contains categories the requesting role is authorized for (`agent_core/alerts/alert_categories.py::ALERT_CATEGORY_ROLES` — the identical mapping every other alert-related endpoint already uses): `outstanding`→md/desk3, `stock`→md/desk4, `quotation`→md/desk1/desk2, `sales`/`automation`→md only. This filtering happens server-side, before the response is ever sent — a desk role's response body genuinely never contains a category it isn't authorized for (not merely hidden by the frontend). Verified by test and live HTTP calls — see `SMART_PHASE9_TEST_REPORT.md`.

## The "HISTORY STARTS FROM..." boundary

`meta.activation_date` is `null` until the scheduled observation job (`ALERT_OBSERVATION_SCHEDULER.md`) completes its first real run — ever, in this environment. The frontend (`/alert-history`, Command Center's Historical Intelligence card) renders an explicit "History is currently being collected" state whenever this is `null`, and never fabricates or backfills a prior date. Once set, it is never changed again (the store only sets it `if self._meta.get("activation_date") is None`).

## Filters exposed on `/alert-history` (only genuinely stored fields)

- **Category** — checkboxes, restricted at render time to categories actually present in the current response (never a category with zero real records, per "no fake filtering").
- **Severity** — checkboxes over the real, stored `severity` values.
- **Status** — `all | active | resolved`, over the real, stored `status` field.
- **Acknowledgement** — `all | acknowledged | unacknowledged`, over the real, joined `acknowledgement_status`.
- **Date range** — "First seen since / until", over the real, stored `first_seen_at` field. No other date field is exposed as a filter (e.g. no fabricated "last activity" range beyond what `last_seen_at` genuinely is).

## Sections shown (only when genuinely supported)

Active, Acknowledged, Recently Reactivated, Resolved — each section is simply omitted (not shown as an empty, confusing box) when there are zero matching records, distinct from the page-level "nothing observed yet" / "history is being collected" states, which are shown explicitly rather than presenting an empty page as if something were broken.
