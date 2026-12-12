"""Removing vouchers Tally no longer has — ALTERED and DELETED.

Written 2026-12-12, for the "restored Tally backup" case.

The historical store is append-only and deduplicating, which is exactly
right for a voucher register where a record once written never changes.
A restored backup breaks that assumption in two specific ways, and
neither was handled anywhere before this module:

* **ALTERED.** A voucher's stable key includes `amount`, `party` and
  (since 2026-12-12) `source_company` — keys.py's
  `_VOUCHER_STABLE_FIELDS` — so a voucher edited in Tally hashes to a
  DIFFERENT key and `append_records()` writes a SECOND record beside
  the old one. The store then holds two states of the
  same voucher and any consumer that sums both double-counts it.
  `cross_company_dedup.dedupe_cross_company_voucher_records()` does
  collapse that pair at READ time (its Tier-1 pass groups by date +
  voucher_no + vch_type and keeps the current company's / most recently
  ingested member), but only for the consumers that call it — the raw
  store, `count()`, and anything reading `list_all()` directly still see
  both.

* **DELETED.** A voucher removed in Tally simply stops appearing in the
  register. Nothing in an append-only store ever marks it gone, so it
  lingers and keeps being counted forever. No read-time dedup helps
  here at all: there is no duplicate to collapse, just a record whose
  real-world counterpart no longer exists.

This module closes both, at WRITE time, using the only evidence that can
settle it: a full-window re-fetch of the entity straight from Tally's
own Voucher Register. The register is genuinely date-scoped and
trustworthy even in TallyPrime EDU (unlike every "as on" report — see
reference/TALLY_TRUTH_2026-12-09.md), so for a window Tally has just
answered in full, "every stable key the fetch returned" IS the complete
truth for that window. Any stored record for the SAME entity type and
the SAME source company, dated inside that window, whose key is not in
that set, is stale — an altered voucher's superseded copy, or a voucher
that no longer exists.

Four deliberate narrowings, because this deletes real rows:

1. **Same source company only.** A record tagged to a different company
   is never touched. `company_merge.resolve_voucher_overlap()` owns that
   case and deliberately leaves the ones with no current-company
   counterpart alone. Deleting data because the CURRENT company file
   lacks it is a different decision and is not made here.

   **This guard used to be a severe coverage limit, and no longer is.**
   Until 2026-12-12 a voucher's stable key omitted `source_company`, so
   a voucher carried forward across a company split could never be
   re-tagged by a re-ingestion (`append_records()` skipped it as a
   duplicate) — measured live, Tally returned 436 FY2026-27 sales
   vouchers while only 132 stored records carried the current company,
   so this guard was skipping the other ~70% and an altered or deleted
   voucher among them went unreconciled. With `source_company` now in
   the key (see keys.py), a re-ingestion files its own current-company
   record for every voucher Tally returns, so the in-window set this
   guard admits is the full current-company picture rather than a
   frozen fraction of it.

2. **Inside the fetched window only.** A record dated outside
   [from_date, to_date] was never in scope of the fetch, so the fetch
   says nothing about it.

3. **An empty fetch removes nothing.** A fetch that returned zero
   records is indistinguishable from a silently-failed one (exactly the
   `balance_sheet_totals` "reported OK while storing nothing" failure of
   2026-12-09), and treating it as authoritative would wipe the window.

4. **A bulk-removal ceiling.** If the plan would remove more than
   `max_removal_fraction` of the in-window, same-company records, it
   refuses and reports why. A genuine restore alters or deletes a
   handful of vouchers; removing half the window means the fetch, the
   window or the company tag is wrong, not that the business deleted
   half its history. The guard triggers strictly ABOVE the fraction, so
   `max_removal_fraction=1.0` disables it entirely — a deliberate,
   explicit opt-out, never the default.

Each guard produces a `refused_reason` and an EMPTY `stale_keys` — never
a partial removal, never a silent no-op.

`plan_voucher_reconciliation()` is pure (no I/O) so the decision is
testable without Tally or the store; `reconcile_voucher_entity()` is the
thin impure wrapper that applies a plan.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# Default ceiling for guard 4 above. 0.5 is deliberately loose — it is a
# backstop against a broken fetch/window/company tag, not a business
# rule about how much a restore may legitimately change.
DEFAULT_MAX_REMOVAL_FRACTION = 0.5


@dataclass(frozen=True)
class ReconciliationPlan:
    """What reconciling one entity type would do. `stale_keys` is empty
    whenever `refused_reason` is set — a refusal never removes a subset."""

    entity_type: str
    source_company: str | None
    from_date: str
    to_date: str
    stale_keys: tuple[str, ...] = ()
    in_window_count: int = 0
    fetched_key_count: int = 0
    skipped_other_company: int = 0
    skipped_out_of_window: int = 0
    refused_reason: str | None = None
    stale_samples: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    @property
    def would_remove(self) -> int:
        return len(self.stale_keys)

    def to_dict(self) -> dict[str, Any]:
        return {
            "entity_type": self.entity_type,
            "source_company": self.source_company,
            "from_date": self.from_date,
            "to_date": self.to_date,
            "would_remove": self.would_remove,
            "in_window_count": self.in_window_count,
            "fetched_key_count": self.fetched_key_count,
            "skipped_other_company": self.skipped_other_company,
            "skipped_out_of_window": self.skipped_out_of_window,
            "refused_reason": self.refused_reason,
            "stale_samples": list(self.stale_samples),
        }


def _iso(date_text: str) -> str:
    """YYYYMMDD or YYYY-MM-DD -> YYYY-MM-DD. Raises on anything else —
    a malformed window boundary must never be guessed at, since every
    in-window decision below depends on it."""
    text = str(date_text).strip()
    for fmt in ("%Y%m%d", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"Not a YYYYMMDD or YYYY-MM-DD date: {date_text!r}")


def _record_date(data: dict[str, Any]) -> str | None:
    raw = data.get("date")
    if not raw:
        return None
    try:
        return _iso(str(raw)[:10])
    except ValueError:
        return None


def plan_voucher_reconciliation(
    entity_type: str,
    stored_records: list[dict[str, Any]],
    fetched_stable_keys: set[str] | list[str],
    source_company: str | None,
    from_date: str,
    to_date: str,
    max_removal_fraction: float = DEFAULT_MAX_REMOVAL_FRACTION,
) -> ReconciliationPlan:
    """Pure. `stored_records` is exactly `TallyHistoricalStore.list_all(
    entity_type)`'s shape (top-level stable_record_key + data).
    `fetched_stable_keys` is the key set a full [from_date, to_date]
    re-fetch of this entity actually returned — compute it with the SAME
    `keys.compute_stable_key()` the ingestion used, or the sets cannot
    be compared at all.

    Returns the plan; applies nothing. See this module's header for the
    four guards and why each exists."""
    from_iso = _iso(from_date)
    to_iso = _iso(to_date)
    if from_iso > to_iso:
        raise ValueError(f"from_date {from_iso} is after to_date {to_iso}")

    fetched = set(fetched_stable_keys)

    in_window: list[dict[str, Any]] = []
    skipped_other_company = 0
    skipped_out_of_window = 0
    for record in stored_records:
        data = record.get("data") or {}
        if data.get("source_company") != source_company:
            skipped_other_company += 1
            continue
        record_date = _record_date(data)
        if record_date is None or not (from_iso <= record_date <= to_iso):
            skipped_out_of_window += 1
            continue
        in_window.append(record)

    base = {
        "entity_type": entity_type,
        "source_company": source_company,
        "from_date": from_iso,
        "to_date": to_iso,
        "in_window_count": len(in_window),
        "fetched_key_count": len(fetched),
        "skipped_other_company": skipped_other_company,
        "skipped_out_of_window": skipped_out_of_window,
    }

    # Guard 3 — an empty fetch is never authoritative.
    if not fetched:
        return ReconciliationPlan(
            **base,
            refused_reason=(
                "The authoritative re-fetch returned zero records for this window, which is "
                "indistinguishable from a silently-failed fetch — nothing was removed."
            ),
        )

    stale = [r for r in in_window if r.get("stable_record_key") not in fetched]

    # Guard 4 — bulk-removal ceiling. len(in_window) is non-zero whenever
    # `stale` is, so the division is safe.
    if stale and (len(stale) / len(in_window)) > max_removal_fraction:
        return ReconciliationPlan(
            **base,
            refused_reason=(
                f"Would remove {len(stale)} of {len(in_window)} in-window records "
                f"({len(stale) / len(in_window):.0%}), above the {max_removal_fraction:.0%} ceiling — "
                "that points at a wrong window, a wrong company tag or a bad fetch, not at a real "
                "restore. Nothing was removed."
            ),
        )

    samples = tuple(
        {
            "stable_record_key": r.get("stable_record_key"),
            "date": (r.get("data") or {}).get("date"),
            "voucher_no": (r.get("data") or {}).get("voucher_no"),
            "vch_type": (r.get("data") or {}).get("vch_type"),
            "party": (r.get("data") or {}).get("party"),
            "amount": (r.get("data") or {}).get("amount"),
        }
        for r in stale[:10]
    )
    return ReconciliationPlan(
        **base,
        stale_keys=tuple(r["stable_record_key"] for r in stale),
        stale_samples=samples,
    )


def reconcile_voucher_entity(
    entity_type: str,
    fetched_stable_keys: set[str] | list[str],
    source_company: str | None,
    from_date: str,
    to_date: str,
    store: Any = None,
    apply: bool = True,
    max_removal_fraction: float = DEFAULT_MAX_REMOVAL_FRACTION,
) -> dict[str, Any]:
    """Plans (via `plan_voucher_reconciliation()`) and, unless
    `apply=False`, removes the stale keys from the store. `apply=False`
    is a real dry run: it reports exactly what WOULD go, touching
    nothing — use it to inspect a restore before committing to it.

    Returns the plan's own dict plus `records_removed` (0 on a refusal
    or a dry run)."""
    if store is None:
        from agent_core.tally_history.store import get_tally_historical_store

        store = get_tally_historical_store()

    plan = plan_voucher_reconciliation(
        entity_type=entity_type,
        stored_records=store.list_all(entity_type),
        fetched_stable_keys=fetched_stable_keys,
        source_company=source_company,
        from_date=from_date,
        to_date=to_date,
        max_removal_fraction=max_removal_fraction,
    )

    removed = 0
    if apply and plan.stale_keys:
        removed = store.remove_records(list(plan.stale_keys))

    result = plan.to_dict()
    result["applied"] = bool(apply)
    result["records_removed"] = removed
    return result
