"""Business-unit classification — Complete TallyPrime Data Extraction phase.

Classifies sales/purchase INVENTORY LINES (not whole vouchers — a single
voucher can carry multiple stock items from different business units,
confirmed in earlier Excel-import work on this same business) into
OMEGA, MAGNA, VALVE, TLV, or SERVICES using the REAL, Tally-verified
Stock Group master (agent_core.tally_history entity_type "stock_group",
see utils.tally_connector.fetch_stock_groups_live()) as the evidence —
never a guessed keyword match on the product name string itself.

Real stock groups found live this phase (11 total, under "Primary"):
OMEGA, MAGNA, VALVES, TLV Traps, Services, CORIUM, CTRL, Finalloy,
COATING PAINT, VELPLEX, ZETA LUBE. The five named in the directive's
initial analytical focus map directly:
  OMEGA group      -> "OMEGA"
  MAGNA group      -> "MAGNA"
  VALVES group     -> "VALVE"   (the directive's "VALVTECHNILOGIES / Valve business")
  TLV Traps group  -> "TLV"     (the directive's "TLC" — almost certainly means
                                  this group; TLV Traps is this company's real,
                                  only steam-trap product line. Flagged for the
                                  user to confirm, never silently assumed.)
  Services group   -> "SERVICES"
Every OTHER real stock group (CORIUM, CTRL, Finalloy, COATING PAINT,
VELPLEX, ZETA LUBE) has equally strong, real evidence — just not one of
the five named categories — so it is classified by its OWN real group
name, never dumped into "Unclassified" (the directive: "do not force
every record into one of these categories" cuts both ways — it also
means don't under-classify data that genuinely has good evidence).

"Unclassified / Needs Review" is reserved for exactly one case: the
voucher's inventory line names a stock item with NO match at all in the
real stock_item_master index (e.g. a since-renamed/deleted item, or a
free-text line never backed by a stock item master) — never guessed.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

UNCLASSIFIED = "Unclassified / Needs Review"

# MASTER TASK v3, Item 6 (2026-11-10): reference/SERVICE_ITEMS.json names
# real stock items that are service/labour charges (surveys, audits, demo,
# maintenance) but sit under Tally's real "Primary"/"CTRL" stock groups
# instead of the dedicated "Services" group. Owner-reviewable, override-
# only — never a keyword guess, only ever this explicit list. Cached at
# module scope (reset via reset_service_item_override_cache() — same
# explicit-reset convention this codebase already uses for every other
# module-level cache) since classify_stock_item() is called per inventory
# line, potentially thousands of times per classification run.
_SERVICE_ITEMS_OVERRIDE_PATH = Path(__file__).resolve().parent.parent.parent / "reference" / "SERVICE_ITEMS.json"
_service_item_override_cache: frozenset[str] | None = None


def _load_service_item_overrides() -> frozenset[str]:
    global _service_item_override_cache
    if _service_item_override_cache is not None:
        return _service_item_override_cache
    try:
        with open(_SERVICE_ITEMS_OVERRIDE_PATH, encoding="utf-8") as f:
            data = json.load(f)
        _service_item_override_cache = frozenset(item["stock_item_name"] for item in data.get("items", []))
    except (OSError, ValueError, KeyError):
        _service_item_override_cache = frozenset()
    return _service_item_override_cache


def reset_service_item_override_cache() -> None:
    """Tests only — forces the next classify_stock_item() call to re-read
    reference/SERVICE_ITEMS.json from disk."""
    global _service_item_override_cache
    _service_item_override_cache = None

# stock_group name (exact, case-sensitive — Tally's own real names) ->
# the directive's requested canonical business-unit label. Every OTHER
# real stock_group not listed here is classified by its own name (see
# classify_stock_item() below) — this dict is only the five priority
# relabelings, not an allowlist.
_PRIORITY_GROUP_LABELS: dict[str, str] = {
    "OMEGA": "OMEGA",
    "MAGNA": "MAGNA",
    "VALVES": "VALVE",
    "TLV Traps": "TLV",
    "Services": "SERVICES",
}


def build_stock_item_group_index(stock_item_master_records: list[dict[str, Any]]) -> dict[str, str]:
    """{stock item name (exact, as Tally has it) -> its real $Parent stock
    group name}. `stock_item_master_records` is exactly
    TallyHistoricalStore.list_all("stock_item_master")'s own shape."""
    index: dict[str, str] = {}
    for r in stock_item_master_records:
        data = r.get("data") or {}
        name = data.get("name")
        parent = data.get("parent")
        if name:
            index[name] = parent
    return index


def classify_stock_item(stock_item_name: str | None, stock_item_group_index: dict[str, str]) -> dict[str, Any]:
    """Returns {"business_unit", "confidence", "evidence"} for one
    inventory line's stock item name. Never mutates anything — pure
    lookup against the already-extracted, real master-data index."""
    if not stock_item_name:
        return {"business_unit": UNCLASSIFIED, "confidence": "none", "evidence": "No stock item name on this line."}

    if stock_item_name in _load_service_item_overrides():
        real_group = stock_item_group_index.get(stock_item_name, "unknown")
        return {
            "business_unit": "SERVICES",
            "confidence": "high",
            "evidence": (
                f"Manual override — reference/SERVICE_ITEMS.json (MASTER TASK v3 Item 6, "
                f"pending accountant confirmation per Item 4's question sheet): "
                f"'{stock_item_name}' is a service/labour charge, overriding its real Tally "
                f"stock group '{real_group}'."
            ),
            "override_applied": True,
        }

    group = stock_item_group_index.get(stock_item_name)
    if group is None:
        return {
            "business_unit": UNCLASSIFIED,
            "confidence": "none",
            "evidence": f"Stock item '{stock_item_name}' has no match in the real stock_item_master index.",
        }

    label = _PRIORITY_GROUP_LABELS.get(group, group)
    result = {
        "business_unit": label,
        "confidence": "high",
        "evidence": f"Tally stock group '{group}' (from the real stock_item_master/stock_group collections, not a keyword guess).",
    }
    if label == "TLV":
        # Explicit, never-silent flag: the directive named "TLC" as the
        # priority category; this classifier maps the real Tally group
        # "TLV Traps" to "TLV" instead, on the belief they're the same
        # business line — but that belief has NOT been confirmed by the
        # user. Every TLV classification carries this flag so nothing
        # downstream can treat it as a settled fact.
        result["mapping_pending_confirmation"] = (
            "Directive named this business unit 'TLC'; classified here as 'TLV' "
            "from the real Tally stock group 'TLV Traps' — awaiting user confirmation "
            "that TLV Traps is what 'TLC' refers to."
        )
    return result


def classify_voucher_detail_record(record_data: dict[str, Any], stock_item_group_index: dict[str, str]) -> dict[str, Any]:
    """Classifies every inventory line of one sales_detail/purchase_detail
    record (see agent_core.tally_history.voucher_detail_ingestion). Never
    mutates `record_data` — returns a NEW dict with per-line
    classifications plus a voucher-level `business_units_touched` set,
    so a multi-product voucher spanning e.g. OMEGA and MAGNA in the same
    invoice is never forced into one bucket."""
    line_classifications = []
    units_touched: set[str] = set()
    for line in record_data.get("inventory_entries") or []:
        cls = classify_stock_item(line.get("stock_item_name"), stock_item_group_index)
        line_classifications.append({"stock_item_name": line.get("stock_item_name"), **cls})
        units_touched.add(cls["business_unit"])

    return {
        "date": record_data.get("date"),
        "voucher_no": record_data.get("voucher_no"),
        "vch_type": record_data.get("vch_type"),
        "party": record_data.get("party"),
        "line_classifications": line_classifications,
        "business_units_touched": sorted(units_touched),
    }


def run_classification_for_detail_entities(entity_types: tuple[str, ...] = (
    "sales_detail", "purchase_detail", "sales_return_detail", "purchase_return_detail",
)) -> dict[str, Any]:
    """Classifies every already-extracted record in the given detail
    entity types and persists each result as its OWN record, entity_type
    "business_unit_classification", keyed by the source record's stable
    key (see keys.STABLE_FIELDS) — the raw sales_detail/purchase_detail/
    etc. record is never touched. Append-only + idempotent via the SAME
    TallyHistoricalStore every other entity type uses; re-running against
    unchanged source data and an unchanged stock_item_master index always
    produces the same keys (all duplicates, zero new)."""
    from agent_core.tally_history.keys import compute_stable_key
    from agent_core.tally_history.store import get_tally_historical_store

    store = get_tally_historical_store()
    index = build_stock_item_group_index(store.list_all("stock_item_master"))

    normalized_records = []
    for entity_type in entity_types:
        for r in store.list_all(entity_type):
            cls = classify_voucher_detail_record(r["data"], index)
            cls["source_entity_type"] = entity_type
            cls["source_stable_key"] = r["stable_record_key"]
            normalized_records.append(cls)

    stable_keys = [compute_stable_key("business_unit_classification", r) for r in normalized_records]
    result = store.append_records("business_unit_classification", normalized_records, stable_keys, source="classification")
    return result.to_dict()
