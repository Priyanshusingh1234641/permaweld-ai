# PERFORMANCE_READINESS.md — Part 17

No destructive or synthetic load testing was performed — every finding
below comes from reading actual code and observing real request behavior
during this and prior phases' live testing.

## Caching — inconsistent across loaders (evidence-based finding)

| Loader | In-process cache? | TTL | Observed behavior |
|---|---|---|---|
| `utils/stock_loader.py` | Yes (`_cache` dict) | None (until `reset_cache()`/explicit invalidation) | Loads once, reused |
| `utils/outstanding_loader.py` | Yes (`_outstanding_cache`) | None | Loads once, reused |
| `utils/tender_loader.py` | Yes (`_cache` dict, keyed) | None | Loads once, reused |
| `utils/sales_loader.py` | **No caching at all** | N/A | **Re-reads the 5-sheet, 3,309-record Excel workbook from disk on every single call** |

This is a real, observable performance asymmetry — confirmed by watching
this session's own test-suite output: `load_register_by_year()`'s `[OK]
<year>: <n> records | Rs <total>` print line repeats identically, once per
call, throughout a single test run (visible dozens of times in this
session's backend test logs) — every `SalesIntelligenceAgent` dispatch, every
`/api/sales/*` request, and every workflow that touches sales re-parses
the workbook from scratch. Not a correctness bug (the data is still
correct every time), but the clearest, most evidence-backed performance
recommendation this audit can make: **add the same in-process caching
`sales_loader.py`'s sibling loaders already use.** Not fixed this phase —
adding a cache changes runtime behavior beyond a "confirmed bug, minimal
fix" (Part 19's bar), so it is a recommendation, not an action taken.

## Express/FastAPI double-layer caching

Many routers cache at **both** the FastAPI layer (`services/cache.py::
get_or_set`, TTL-based) and the Express layer (`services/cache.ts::
getOrSet`, TTL-based) — e.g. `overview`, `sales`, `stock`, `tally`,
`accounts`. This is redundant but not harmful: Express's own cache means
most repeated requests never even reach FastAPI, and the redundancy is a
safety margin, not a bug. Both caches are **in-memory, single-process** —
documented limitation, not a new finding (consistent with every other
in-memory store this project already documents, e.g.
`agent_core/automation/event_deduplication.py`'s own precedent) — neither
would be shared across horizontally-scaled instances.

## Agent Core execution time

No agent caches its own result — every `agent_core` agent dispatch
re-invokes the underlying loader functions above fresh each time (by
design — `AgentDispatcher` is "deliberately simple," per its own
docstring, Phase 1). Combined with `sales_loader.py`'s lack of caching,
`SalesIntelligenceAgent` and anything that includes it in a workflow
(`SALES_DROP` events, the `sales_intelligence_agent`+`forecasting_agent`+
`financial_agent` chain) is the single slowest real workflow path in this
system today, though not measured with formal timing this session (no
load test was run, per instructions) — this is a code-structure
observation, not a benchmark result.

## Frontend — TanStack Query behavior (`next-app/`, Phase 8)

`app/providers.tsx`: 30s default `staleTime`, `refetchOnWindowFocus: false`
(deliberate — avoids a refetch storm every time a user tabs back in),
2-retry default except on 401/403 (never retries an auth failure — correct,
retrying a permission denial wastes a request and cannot succeed).
Per-hook overrides: `useAutomationStatus`/`useApprovals` poll every
15-20s (appropriate for an operations dashboard); `useOverview`/
`useOverviewYears` use a longer 60s/5min `staleTime` (appropriate — this
data changes at most daily). No API waterfall found in the Dashboard page
— `useOverviewHistory` uses `useQueries` (parallel, not sequential) for
the multi-year revenue chart, confirmed by source read this session.

## Large Excel reads

`sales_data.xlsx` (5 sheets, 3,309 rows total) and `outstanding_data.xlsx`
(75 rows, 2 sheets) are both small by any real database standard —
neither is a "large" read in absolute terms. The performance concern
above is about **frequency** (no caching), not **size**.

## Recommendations (only where evidence exists, per instruction)

1. Add the same in-process caching pattern `stock_loader.py`/
   `outstanding_loader.py`/`tender_loader.py` already use to
   `sales_loader.py` — the single clearest, evidence-backed improvement
   this audit found.
2. Consider whether the Express-layer and FastAPI-layer caches for the
   same endpoint should be consolidated to one layer — not urgent (no
   observed problem), but worth a future cleanup pass given the
   duplication is confirmed real.
3. No other performance risk was found with sufficient evidence to
   recommend a specific change.
