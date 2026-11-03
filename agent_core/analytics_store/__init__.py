"""MASTER TASK v3, Part 2 — the analytics store.

A DuckDB-backed, fully rebuildable PROJECTION, not a second independently
synced store. Every table here is derived from durable sources that already
exist (agent_core.tally_history's append-only JSON store for everything
Tally holds; the app's own existing Excel/JSON files for dispatch/tenders/
quotations, which Tally does not hold) — truncate-and-reload on every
rebuild, never incrementally synced on its own. This avoids a whole new
class of sync bugs: if this file is ever deleted or corrupted, calling
rebuild_analytics_store() regenerates it completely from the sources that
remain authoritative.

Deliberately not a dependency of anything else in this codebase yet, so a
later PostgreSQL migration (Part 9's own plan) only ever touches this one
module — callers should go through build.rebuild_analytics_store() and
query the resulting DuckDB file, never duckdb directly against a different
path.
"""
