"""Real Customer Identity Population — Phase 33.

Connects the REAL, already-trusted business data sources
agent_core.customer_history.timeline already reads — utils.sales_loader,
agents.accounts_agent._load_billing, utils.outstanding_loader,
data/quotations/quote_log.json, utils.tender_loader, visit_tracker — to the
EXISTING resolve_or_create_canonical_customer() identity engine. This is
NOT a second identity/matching system: every name extracted here is the
exact same customer-name field agent_core.customer_history.timeline's own
per-source event builder already reads and matches on
(_sales_events/_invoice_events/_outstanding_events/_quotation_events/
_tender_events/_visit_events all key off "client_name" / "Client Name" /
"client" — the same fields read below), and every match/merge decision is
made entirely inside agent_core.customer_identity.matcher/service — no
threshold, no fuzzy logic, no merge decision lives in this module.

Each source loader is wrapped in try/except, mirroring the exact pattern
agent_core.customer_history.timeline._tender_events() etc. already use —
a source that is temporarily broken/unavailable (e.g. a Windows console
encoding issue in a loader's own debug prints) degrades to "zero names
from that source" rather than aborting the whole population run.

Never writes to any authoritative source file. Only ever calls the real,
existing identity engine (match_customer() for a read-only preview,
resolve_or_create_canonical_customer() for a real run) — this module holds
no store-mutation logic of its own beyond calling those two functions.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Callable

from agent_core.customer_history.keys import normalize_customer_name
from agent_core.customer_identity.matcher import match_customer
from agent_core.customer_identity.service import resolve_or_create_canonical_customer
from agent_core.customer_identity.store import CustomerIdentityStore, get_customer_identity_store

# Same defense-in-depth pattern agent_core.customer_identity.review.py
# already uses for review resolution (APPROVER_ROLES) and
# agent_core.pattern_intelligence.service uses for Pattern Intelligence —
# enforced again here even though the Express layer already gates md-only.
ALLOWED_ROLES = ("md",)


class UnauthorizedPopulationError(Exception):
    pass


def _check_role(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedPopulationError(f"role {role!r} is not permitted to run customer identity population (md only)")


def _sales_names() -> list[str]:
    try:
        from utils.sales_loader import get_available_years, load_register_by_year

        names: list[str] = []
        for year in get_available_years():
            df = load_register_by_year(year)
            if df is None or df.empty or "client_name" not in df.columns:
                continue
            names.extend(str(n) for n in df["client_name"].dropna().tolist())
        return names
    except Exception:
        return []


def _billing_names() -> list[str]:
    try:
        from agents.accounts_agent import _load_billing

        df = _load_billing()
        if df is None or df.empty or "client_name" not in df.columns:
            return []
        return [str(n) for n in df["client_name"].dropna().tolist()]
    except Exception:
        return []


def _outstanding_names() -> list[str]:
    try:
        import pandas as pd

        from utils.outstanding_loader import load_outstanding

        data = load_outstanding()
        df = data.get("sheet1", pd.DataFrame()) if isinstance(data, dict) else pd.DataFrame()
        if df is None or df.empty or "client_name" not in df.columns:
            return []
        return [str(n) for n in df["client_name"].dropna().tolist()]
    except Exception:
        return []


def _quotation_names() -> list[str]:
    try:
        import json
        from pathlib import Path

        # Phase 46 — same bare-relative-path defect class Phase 45 fixed in
        # customer_identity/store.py and this phase fixed in
        # customer_history/timeline.py's _quotation_events(): anchored to
        # this file's own location so a future population run started with
        # cwd=fastapi_service/ does not silently lose every
        # quotation-sourced customer name.
        quote_log = Path(__file__).resolve().parents[2] / "data" / "quotations" / "quote_log.json"
        if not quote_log.exists():
            return []
        with open(quote_log, encoding="utf-8") as f:
            rows = json.load(f)
        return [str(r["client"]) for r in rows if r.get("client")]
    except Exception:
        return []


def _tender_names() -> list[str]:
    try:
        from utils.tender_loader import get_combined_tender_df

        df = get_combined_tender_df()
        if df is None or df.empty or "client_name" not in df.columns:
            return []
        return [str(n) for n in df["client_name"].dropna().tolist()]
    except Exception:
        return []


def _visit_names() -> list[str]:
    try:
        from visit_tracker import load_visits

        df = load_visits()
        if df is None or df.empty or "Client Name" not in df.columns:
            return []
        return [str(n) for n in df["Client Name"].dropna().tolist()]
    except Exception:
        return []


# Every entry reuses an existing, already-trusted loader and the exact
# field name agent_core.customer_history.timeline already matches events
# on for that same source — no new parser.
SOURCE_LOADERS: dict[str, Callable[[], list[str]]] = {
    "sales_data.xlsx": _sales_names,
    "billing_data.xlsx": _billing_names,
    "outstanding_data.xlsx": _outstanding_names,
    "quote_log.json": _quotation_names,
    "tender": _tender_names,
    "client_visits.xlsx": _visit_names,
}


def collect_source_names(source_systems: list[str] | None = None) -> dict[str, list[str]]:
    """{source_system: [raw_name, ...]} — every real row's name, duplicates
    included (deduped by normalized name inside preview/run below, but kept
    raw here so row counts in the report are accurate)."""
    sources = source_systems or list(SOURCE_LOADERS)
    return {s: SOURCE_LOADERS[s]() for s in sources if s in SOURCE_LOADERS}


def _unique_by_normalized(raw_names: list[str], non_customer_ledger_names: set[str] | None = None) -> dict[str, str]:
    """Added 2026-12-04 (TASK BATCH item 1) — this module's own pathway
    into resolve_or_create_canonical_customer() never consulted
    agent_core.tally_history.non_customer_ledgers at all, a second,
    independent way (besides the Tally ingestion pathway already fixed)
    for our own bank/cash/internal ledgers to end up as "customers" if a
    desk sheet or quote log happens to record one by its real ledger
    name. Same exact-string match against the live ledger_master-derived
    set as ingestion.py's _attach_canonical_identity() uses, for the same
    reason — never a keyword guess on the name text."""
    if non_customer_ledger_names is None:
        from agent_core.tally_history.non_customer_ledgers import load_non_customer_ledger_names_from_store

        non_customer_ledger_names = load_non_customer_ledger_names_from_store()
    unique: dict[str, str] = {}
    for raw in raw_names:
        if raw in non_customer_ledger_names:
            continue
        norm = normalize_customer_name(raw)
        if norm and norm not in unique:
            unique[norm] = raw
    return unique


def preview_population(source_systems: list[str] | None = None, store: CustomerIdentityStore | None = None, role: str = "md") -> dict[str, Any]:
    """READ-ONLY dry run. Calls match_customer() — never
    resolve_or_create_canonical_customer() — so the identity store is never
    mutated. Reports exactly what a real run would do, per Part 13."""
    _check_role(role)
    store = store or get_customer_identity_store()
    by_source = collect_source_names(source_systems)

    from agent_core.tally_history.non_customer_ledgers import load_non_customer_ledger_names_from_store

    non_customer_ledger_names = load_non_customer_ledger_names_from_store()

    combined_counts: Counter[str] = Counter()
    combined_unique_names: set[str] = set()
    per_source: dict[str, dict[str, Any]] = {}

    for source, raw_names in by_source.items():
        unique = _unique_by_normalized(raw_names, non_customer_ledger_names)
        source_counts: Counter[str] = Counter()
        for norm, raw in unique.items():
            combined_unique_names.add(norm)
            result = match_customer(raw, store)
            source_counts[result.status] += 1
        per_source[source] = {
            "total_rows": len(raw_names),
            "unique_customer_names": len(unique),
            "would_be_verified": source_counts.get("VERIFIED", 0),
            "would_be_match_review_required": source_counts.get("MATCH_REVIEW_REQUIRED", 0),
            "would_be_conflict": source_counts.get("CONFLICT", 0),
            "would_be_unmatched_new": source_counts.get("UNMATCHED", 0),
        }
        combined_counts.update(source_counts)

    return {
        "mutates_store": False,
        "combined_unique_customer_names": len(combined_unique_names),
        "combined_counts": {
            "would_be_verified": combined_counts.get("VERIFIED", 0),
            "would_be_match_review_required": combined_counts.get("MATCH_REVIEW_REQUIRED", 0),
            "would_be_conflict": combined_counts.get("CONFLICT", 0),
            "would_be_unmatched_new": combined_counts.get("UNMATCHED", 0),
        },
        "by_source": per_source,
    }


def run_population(source_systems: list[str] | None = None, store: CustomerIdentityStore | None = None, role: str = "md") -> dict[str, Any]:
    """REAL — calls resolve_or_create_canonical_customer() for every real,
    unique (by normalized name) customer name found in the given real
    sources. Idempotent by construction (not by any new logic here):

    - A name that already exact/alias-matches an existing canonical
      customer (service.py's EXACT branch) just appends/updates that
      customer's source_records — never a duplicate canonical customer.
    - A name already pending review reuses the SAME review_id
      (service.py's find_pending_review dedup) — never a duplicate review.
    - A genuinely new name gets a canonical_customer_id deterministically
      hashed from its normalized name (service.py's _new_canonical_id) —
      running this twice never produces two ids for the same name.

    So a second identical call always reports newly_created_canonical_
    customers == 0 and identical combined_counts to the first call's
    ending state."""
    _check_role(role)
    store = store or get_customer_identity_store()
    by_source = collect_source_names(source_systems)

    from agent_core.tally_history.non_customer_ledgers import load_non_customer_ledger_names_from_store

    non_customer_ledger_names = load_non_customer_ledger_names_from_store()

    combined_counts: Counter[str] = Counter()
    newly_created_total = 0
    per_source: dict[str, dict[str, Any]] = {}

    for source, raw_names in by_source.items():
        unique = _unique_by_normalized(raw_names, non_customer_ledger_names)
        source_counts: Counter[str] = Counter()
        source_new = 0
        for raw in unique.values():
            result = resolve_or_create_canonical_customer(raw, source, store)
            source_counts[result["status"]] += 1
            if result.get("newly_created"):
                source_new += 1
        per_source[source] = {
            "unique_customer_names": len(unique),
            "verified": source_counts.get("VERIFIED", 0),
            "match_review_required": source_counts.get("MATCH_REVIEW_REQUIRED", 0),
            "conflict": source_counts.get("CONFLICT", 0),
            "unmatched": source_counts.get("UNMATCHED", 0),
            "newly_created_canonical_customers": source_new,
        }
        combined_counts.update(source_counts)
        newly_created_total += source_new

    return {
        "mutates_store": True,
        "combined_counts": {
            "verified": combined_counts.get("VERIFIED", 0),
            "match_review_required": combined_counts.get("MATCH_REVIEW_REQUIRED", 0),
            "conflict": combined_counts.get("CONFLICT", 0),
            "unmatched": combined_counts.get("UNMATCHED", 0),
        },
        "newly_created_canonical_customers": newly_created_total,
        "by_source": per_source,
    }
