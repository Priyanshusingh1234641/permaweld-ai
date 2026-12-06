"""Continuous Business Data Ingestion & Freshness — Phase 55.

Orchestrates change detection + safe refresh for the authoritative Excel/
JSON sources agent_core/fastapi_service already read via existing, trusted
loaders (utils.sales_loader, utils.billing_loader, utils.outstanding_loader,
utils.stock_loader, utils.tender_loader, and data/quotations/quote_log.json,
read directly by several agent_core modules). This module is deliberately
NOT a second copy of any loader's parsing logic — it only decides WHEN to
call the real loader again, validates the result minimally, invalidates
the right services.cache entries, and (for sources that carry customer
names) calls the existing, unmodified
agent_core.customer_identity.population.run_population() so newly
appearing customers become resolvable through the same VERIFIED/
MATCH_REVIEW_REQUIRED/CONFLICT/UNMATCHED rules every other identity path
already uses.

Lives in fastapi_service (not agent_core) because it composes
services.cache — agent_core never imports fastapi_service, a standing rule
this module respects (see e.g. agent_core/llm/service.py, business_intelligence.py's
own docstrings for the same boundary).

Scope discipline (Section 18 — "do not redesign working architecture"):
several OTHER, independent loader copies of billing/outstanding/sales data
exist in this codebase's older layers (smart_accounts.py's own
_billing_cache/_outstanding_cache/_sales_cache, used only by the legacy
/api/accounts PNL/Working-Capital/GST/Salary calculators; login_dashboard.py,
the pre-Next.js Streamlit app). Those are NOT touched by this phase — they
sit outside the Customer 360 / Business Intelligence / Sales / Outstanding
/ Inventory Intelligence path Section 6 names, and unifying them would be
an architecture redesign, not a "genuine defect or missing functionality"
fix. This is a disclosed limitation (see the Phase 55 report), not a
silently-ignored gap.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from agent_core.data_ingestion.freshness import (
    FAILED,
    NOT_AVAILABLE,
    compute_file_hash,
    get_source_status_store,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# Section 11 — never expose an absolute filesystem path to the frontend;
# only a repo-relative one, and never any raw row/cell content.
def _rel(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


class MalformedSourceError(Exception):
    """Raised internally when a reload produces a suspicious, likely-
    malformed result (Section 9) — never propagated past this module as a
    raw exception; always converted into a recorded FAILED status."""


@dataclass
class SourceDefinition:
    source_id: str
    display_name: str
    paths: tuple[Path, ...]
    kind: str  # "excel" | "json"
    # Cache prefixes (services.cache.invalidate) to clear after a real,
    # successful reload — same prefixes the existing manual data-entry
    # endpoints already invalidate after their own writes (see
    # fastapi_service/routers/data_entry.py).
    cache_prefixes: tuple[str, ...]
    # agent_core.customer_identity.population.SOURCE_LOADERS key, if this
    # source carries customer names — None if it does not (e.g. stock).
    population_source_key: str | None
    # (validate_and_reload, restore) — validate_and_reload() forces a real
    # reload through the existing trusted loader and returns a record
    # count; restore(snapshot) puts a previously-saved in-memory cache
    # snapshot back if the reload turns out malformed. snapshot() captures
    # the current in-memory cache before a reload is attempted, so it can
    # be restored — None/None for sources with no in-memory cache to
    # protect (sales/billing-via-utils/quote_log all read fresh every
    # call; nothing to snapshot or restore).
    snapshot_fn: Callable[[], Any] | None
    restore_fn: Callable[[Any], None] | None
    reload_fn: Callable[[], int]
    # Phase 56 — additional, independent in-memory caches that also depend
    # on this exact source file but are NOT the primary reload_fn/validator
    # above (smart_accounts.py's own separate _billing_cache/
    # _outstanding_cache/_sales_cache, used only by the legacy P&L/GST/
    # Salary/Outstanding/Working-Capital/Cashflow endpoints). Each is a
    # bare, parameterless reset — no snapshot/restore needed, because these
    # are only ever called from refresh_source()'s SUCCESS branch, after
    # this source's own primary reload has already been validated; on any
    # failure this tuple is never touched, so a bad refresh can never
    # replace a legacy page's valid cached data (Section 2). Defaults to
    # empty so every source that has no secondary cache is unaffected.
    secondary_reset_fns: tuple[Callable[[], None], ...] = ()


_lock = threading.Lock()


def _combined_hash(paths: tuple[Path, ...]) -> str | None:
    """A source can span more than one file (tender's two registers).
    Missing files are represented explicitly rather than silently
    skipped, so a source going from "2 files present" to "1 file present"
    is itself a detected change, not invisible."""
    parts = []
    any_present = False
    for p in sorted(paths, key=str):
        h = compute_file_hash(p)
        if h is not None:
            any_present = True
        parts.append(f"{_rel(p)}:{h or 'MISSING'}")
    if not any_present:
        return None
    import hashlib

    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _run_population_for(source_key: str) -> dict[str, Any] | None:
    """Section 4 — reuse the EXISTING identity engine, never a second one.
    Scoped to only the source that actually changed (never a full
    re-population sweep on every refresh, which would be wasted work for
    sources that carry no new names)."""
    try:
        from agent_core.customer_identity.population import run_population

        return run_population(source_systems=[source_key], role="md")
    except Exception as exc:  # noqa: BLE001 — population failing must never abort the refresh itself
        return {"error": str(exc)}


def _collect_names_count(source_key: str) -> int:
    from agent_core.customer_identity.population import collect_source_names

    names = collect_source_names([source_key]).get(source_key, [])
    return len(names)


# ---------------------------------------------------------------------------
# Per-source reload implementations — each wraps an EXISTING trusted loader.
# ---------------------------------------------------------------------------










def _reload_quote_log() -> int:
    return _collect_names_count("quote_log.json")


def _reload_tender() -> int:
    from utils import tender_loader

    tender_loader.reset_cache()
    df = tender_loader.get_combined_tender_df()
    return int(len(df))


def _snapshot_tender() -> Any:
    from utils import tender_loader

    return dict(tender_loader._cache)


def _restore_tender(snapshot: Any) -> None:
    from utils import tender_loader

    tender_loader._cache = snapshot





# Removed 2026-12-06 along with their registry entries: _reload_sales,
# _reset_smart_accounts_sales, _reload_billing, _snapshot_billing,
# _restore_billing, _reset_smart_accounts_billing, _reload_outstanding,
# _snapshot_outstanding, _restore_outstanding,
# _reset_smart_accounts_outstanding, _reload_stock, _snapshot_stock and
# _restore_stock. Each existed only to reload or snapshot one of the four
# archived Excel registers; with those sources gone (see _build_registry()
# below and reference/EXCEL_REMOVAL_INVENTORY.md) every one was
# unreachable — verified zero references before removal.


def _build_registry() -> dict[str, SourceDefinition]:
    """The sources the Data Freshness panel monitors and can refresh.

    SHRUNK 2026-12-06. Owner instruction: "Allowed data sources from now
    on, nothing else: (1) live Tally sync, (2) Manju's daily stock/
    dispatch Excel email report." The Sales Register, Billing Register,
    Outstanding Register and Stock Register entries were removed with the
    files themselves (archived outside the repo — see
    reference/EXCEL_REMOVAL_INVENTORY.md).

    Leaving them listed was not harmless: the panel kept advertising them
    as real monitored sources, showing "NOT AVAILABLE — Source file not
    found" with a "last successful refresh" date months old, and offering
    a Refresh button that could never succeed. Confirmed live on the
    Command Center on 2026-12-06, where the Sales Register row still read
    "data/desk1_sales/sales_data.xlsx · 1811 record(s) · last successful
    refresh 09 Nov 2026". A source that may no longer be read must not
    appear here at all.

    What remains are the sources that ARE allowed: this app's own
    quotation log and tender registers (data Tally does not hold — see
    the owner's 2026-12-06 decision to keep those desk input surfaces),
    plus anything else genuinely still in use. Outstanding, sales and
    stock freshness now come from the Tally sync itself — see
    agent_core/llm/tools.py's _outstanding_freshness()/_sales_freshness()/
    _stock_freshness()."""
    d = REPO_ROOT / "data"
    return {
        "quote_log.json": SourceDefinition(
            source_id="quote_log.json",
            display_name="Quotation Log",
            paths=(d / "quotations" / "quote_log.json",),
            kind="json",
            cache_prefixes=("overview:",),
            population_source_key="quote_log.json",
            snapshot_fn=None,
            restore_fn=None,
            reload_fn=_reload_quote_log,
        ),
        "tender": SourceDefinition(
            source_id="tender",
            display_name="Tender Registers",
            paths=(d / "desk2_tender" / "tender_data.xlsx", d / "desk2_tender" / "tender_data2024-25.xlsx"),
            kind="excel",
            cache_prefixes=("tender:", "overview:"),
            population_source_key="tender",
            snapshot_fn=_snapshot_tender,
            restore_fn=_restore_tender,
            reload_fn=_reload_tender,
        ),
    }


SOURCE_REGISTRY: dict[str, SourceDefinition] = _build_registry()


def _display(record, definition: SourceDefinition) -> dict[str, Any]:
    d = record.to_dict()
    d["display_name"] = definition.display_name
    d["path"] = "; ".join(_rel(p) for p in definition.paths)
    d["population_linked"] = definition.population_source_key is not None
    # Phase 56 Section 5 — so the Data Freshness UI never implies a source
    # is fully current when a real, still-dependent legacy cache (P&L/GST/
    # Salary/Outstanding/Working-Capital/Cashflow) exists for it; true only
    # for sources with at least one secondary_reset_fn wired (§2).
    d["accounts_cache_linked"] = len(definition.secondary_reset_fns) > 0
    return d


def check_status(source_id: str, registry: dict[str, SourceDefinition] | None = None, store=None) -> dict[str, Any]:
    """Read-only — computes the current hash and compares it against the
    last successfully refreshed hash. Never reloads data, never touches a
    loader's cache, never calls population. Safe to call on every status
    page view.

    `registry`/`store` are optional dependency-injection points (default
    to the real production SOURCE_REGISTRY / get_source_status_store())
    used only by tests, so a test can exercise this exact function against
    isolated tmp fixtures — never against real production files or the
    real status store."""
    registry = registry if registry is not None else SOURCE_REGISTRY
    store = store if store is not None else get_source_status_store()
    definition = registry[source_id]
    current_hash = _combined_hash(definition.paths)
    record = store.record_check(source_id, _rel(definition.paths[0]) if len(definition.paths) == 1 else "; ".join(_rel(p) for p in definition.paths), current_hash)
    return _display(record, definition)


def check_status_all(registry: dict[str, SourceDefinition] | None = None, store=None) -> list[dict[str, Any]]:
    registry = registry if registry is not None else SOURCE_REGISTRY
    return [check_status(sid, registry=registry, store=store) for sid in registry]


def refresh_source(source_id: str, registry: dict[str, SourceDefinition] | None = None, store=None) -> dict[str, Any]:
    """Section 3 — the real, heavier refresh action. Idempotent: if the
    current hash already equals the last successfully refreshed hash, this
    is a cheap no-op (no reload, no cache invalidation, no population run)
    — a repeated refresh of an unchanged source never duplicates anything
    because nothing is done. See check_status() above for what
    `registry`/`store` are for (test-only dependency injection)."""
    registry = registry if registry is not None else SOURCE_REGISTRY
    store = store if store is not None else get_source_status_store()
    if source_id not in registry:
        raise KeyError(f"Unknown data source: {source_id!r}")
    definition = registry[source_id]
    path_label = "; ".join(_rel(p) for p in definition.paths)

    with _lock:  # one refresh at a time — Section 16's "concurrent refresh" safety
        current_hash = _combined_hash(definition.paths)
        existing = store.get(source_id)

        if current_hash is None:
            record = store.record_refresh_result(source_id, path_label, None, success=False, error="Source file not found")
            return _display(record, definition)

        if existing is not None and existing.last_successful_hash == current_hash:
            # Idempotent no-op — nothing changed since the last real refresh.
            record = store.record_check(source_id, path_label, current_hash)
            return _display(record, definition)

        previous_count = existing.last_record_count if existing is not None else None
        snapshot = definition.snapshot_fn() if definition.snapshot_fn else None
        try:
            new_count = definition.reload_fn()
            # Section 9 — the one general, honest malformation signal every
            # loader's own defensive try/except cannot itself distinguish
            # from "legitimately empty": a real business file that
            # previously had real rows and now, after being replaced,
            # parses to zero. A brand-new source with previous_count in
            # (None, 0) is never flagged this way (nothing to regress from).
            if new_count == 0 and (previous_count or 0) > 0:
                raise MalformedSourceError(
                    f"Reload produced 0 records though {previous_count} were previously present — "
                    "treating as malformed rather than a real data change."
                )
        except Exception as exc:  # noqa: BLE001 — any reload failure is handled uniformly
            if definition.restore_fn and snapshot is not None:
                definition.restore_fn(snapshot)
            record = store.record_refresh_result(source_id, path_label, current_hash, success=False, error=str(exc))
            return _display(record, definition)

        # Successful, validated reload — now, and only now, invalidate the
        # derived caches and (for identity-bearing sources) run population.
        from services.cache import invalidate

        for prefix in definition.cache_prefixes:
            invalidate(prefix)

        # Phase 56 — the same success-only commit point resets any
        # secondary (legacy) in-memory caches for this source. Never
        # reached on failure (the except block above returns first), so a
        # bad refresh can never clear a legacy page's valid cached data.
        for reset_fn in definition.secondary_reset_fns:
            reset_fn()

        population_result = None
        if definition.population_source_key:
            population_result = _run_population_for(definition.population_source_key)

        record = store.record_refresh_result(source_id, path_label, current_hash, success=True, record_count=new_count)
        result = _display(record, definition)
        result["newly_changed"] = True
        if population_result is not None:
            result["population_result"] = population_result
        return result


def refresh_all(registry: dict[str, SourceDefinition] | None = None, store=None) -> dict[str, Any]:
    registry = registry if registry is not None else SOURCE_REGISTRY
    results = [refresh_source(sid, registry=registry, store=store) for sid in registry]
    return {
        "sources": results,
        "changed_count": sum(1 for r in results if r.get("newly_changed")),
        "failed_count": sum(1 for r in results if r["status"] == FAILED),
        "not_available_count": sum(1 for r in results if r["status"] == NOT_AVAILABLE),
    }
