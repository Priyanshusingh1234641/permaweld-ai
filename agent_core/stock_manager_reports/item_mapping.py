"""Maps a stock manager Excel stock-row to its real Tally stock_item_
master name — STEP 1's own finding: ~63% match automatically once
normalized; the rest need a human-reviewed override. See
reference/stock_manager_item_mapping.json (the one reviewable mapping
file this module reads) and reference/STOCK_MANAGER_INGESTION_
PROGRESS.md for the full analysis this matching logic comes from.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from agent_core.stock_manager_reports.parser import StockReportItem

DEFAULT_MAPPING_PATH = Path(__file__).resolve().parents[2] / "reference" / "stock_manager_item_mapping.json"


def build_candidate_labels(item: StockReportItem) -> list[str]:
    """The group+code+pack combinations worth trying, most specific
    first — the SAME candidates STEP 1's own analysis script tried,
    promoted here so the mapping file's own keys line up with what a
    human reviewed. The first (most specific) label is also this
    item's stable, reviewable identity in the mapping file."""
    pack_bits = " ".join(str(b) for b in (item.pack, item.grade, item.size) if b)
    labels = []
    for group in (item.sub_group, item.top_group):
        if group:
            labels.append(f"{group} {item.code} {pack_bits}".strip())
            labels.append(f"{group} {item.code}".strip())
    labels.append(f"{item.code} {pack_bits}".strip())
    # de-dup, keep order
    seen: set[str] = set()
    out = []
    for label in labels:
        if label not in seen:
            seen.add(label)
            out.append(label)
    return out


def _normalize(name: str) -> str:
    name = name.upper()
    name = re.sub(r"[^A-Z0-9]+", " ", name)
    return re.sub(r"\s+", " ", name).strip()


def _squash(name: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", name.upper())


def load_overrides(path: Path | str | None = None) -> dict[str, str]:
    """{excel_label: real_tally_item_name}. Each entry in the real file
    is either a plain string (owner-confirmed) or an object
    `{"tally_item_name": "...", "confirmed": bool, ...}` — both forms
    are applied here regardless of `confirmed` (an unconfirmed entry
    still improves real coverage today; `confirmed` is for a human
    reviewer's visibility, read directly from the file by whoever's
    reviewing it, not enforced here as a gate). Missing/empty/corrupt
    file -> {} (every item then falls back to automatic matching
    only), never an exception reaching a caller."""
    target = Path(path) if path is not None else DEFAULT_MAPPING_PATH
    if not target.exists():
        return {}
    try:
        with open(target, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}
    overrides = data.get("overrides") if isinstance(data, dict) else None
    if not isinstance(overrides, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in overrides.items():
        if isinstance(v, str):
            out[str(k)] = v
        elif isinstance(v, dict) and isinstance(v.get("tally_item_name"), str):
            out[str(k)] = v["tally_item_name"]
    return out


def resolve_tally_item_name(
    item: StockReportItem,
    tally_item_names: list[str],
    overrides: dict[str, str] | None = None,
) -> tuple[str | None, str]:
    """Returns (resolved_tally_name_or_None, excel_label) — excel_label
    is this item's stable identity, always returned so an unresolved
    item can be written straight into the mapping file's "overrides"
    for the owner to fill in, under the exact key this function itself
    will look up next time. Never guesses past a real string match —
    an item that doesn't match anything returns None, not a fabricated
    best-guess name."""
    overrides = overrides or {}
    labels = build_candidate_labels(item)
    excel_label = labels[0] if labels else item.code

    for label in labels:
        if label in overrides:
            return overrides[label], excel_label

    norm_index = {_normalize(n): n for n in tally_item_names}
    for label in labels:
        norm = _normalize(label)
        if norm in norm_index:
            return norm_index[norm], excel_label

    squash_index = {_squash(n): n for n in tally_item_names}
    for label in labels:
        sq = _squash(label)
        if sq and sq in squash_index:
            return squash_index[sq], excel_label

    for label in labels:
        norm = _normalize(label)
        if not norm:
            continue
        for tn, orig in norm_index.items():
            if norm in tn or tn in norm:
                return orig, excel_label

    for label in labels:
        sq = _squash(label)
        if not sq or len(sq) < 4:
            continue
        for ts, orig in squash_index.items():
            if sq in ts:
                return orig, excel_label

    return None, excel_label


def resolve_all(
    items: list[StockReportItem],
    tally_item_names: list[str],
    overrides: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Convenience batch wrapper — one dict per item with the item's own
    fields plus `tally_item_name` (None if unresolved) and `excel_label`."""
    overrides = overrides if overrides is not None else load_overrides()
    out = []
    for item in items:
        tally_name, label = resolve_tally_item_name(item, tally_item_names, overrides)
        out.append({
            "top_group": item.top_group,
            "sub_group": item.sub_group,
            "code": item.code,
            "pack": item.pack,
            "size": item.size,
            "grade": item.grade,
            "opening_qty": item.opening_qty,
            "dispatched_qty": item.dispatched_qty,
            "current_qty": item.current_qty,
            "tally_item_name": tally_name,
            "excel_label": label,
        })
    return out
