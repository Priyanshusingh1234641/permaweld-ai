"""Tally's own Balance Sheet group totals, synced and persisted.

Owner instruction, 2026-12-07: the HEADLINE outstanding figure is now the
Tally Balance Sheet ledger balance (Sundry Debtors / Sundry Creditors).
That promotes this number from an occasional cross-check to the figure on
the dashboard, the Outstanding page, PermaBot and the daily report — so
it can no longer be a bare live Tally call made on every page load.

Three things change with that promotion:

* **It must survive Tally being unreachable.** A dashboard that blanks
  out because TallyPrime is closed for the evening is not acceptable for
  a headline figure. The last successfully fetched value is persisted and
  served with its own timestamp, exactly like every other synced figure
  in this app.
* **It must carry a freshness date.** A persisted number with no "as of"
  is worse than no number. Every read returns `synced_at`.
* **It must refresh on the scheduled sync**, not only when someone
  happens to open a page.

Deliberately a small JSON file rather than an entity type in the
historical store: these are two numbers per company, not business
records, and `list_all()`/`count()` on the historical store should keep
meaning "how many real records do we hold".
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "tally_history"
DEFAULT_STORE_FILE = "balance_sheet_totals.json"

SUNDRY_DEBTORS = "Sundry Debtors"
SUNDRY_CREDITORS = "Sundry Creditors"

# The groups this module keeps. Narrow on purpose — these are the two the
# outstanding headline needs; adding more is a deliberate act, not a side
# effect of a wider Balance Sheet fetch.
TRACKED_GROUPS: tuple[str, ...] = (SUNDRY_DEBTORS, SUNDRY_CREDITORS)

# How old a persisted value may be before a read tries a live refresh of
# its own. The scheduled sync is the normal refresh path; this is the
# safety net for an app that has been running since before the last sync.
MAX_AGE_HOURS_BEFORE_LIVE_REFRESH = 12


@dataclass(frozen=True)
class BalanceSheetTotal:
    group: str
    amount: float | None
    source_company: str | None
    synced_at: str | None
    available: bool
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "group": self.group,
            "amount": self.amount,
            "source_company": self.source_company,
            "synced_at": self.synced_at,
            "available": self.available,
            "reason": self.reason,
            "source": "tally_balance_sheet",
        }


_LOCK = threading.Lock()


def _path(store_dir: Path | str | None = None) -> Path:
    return Path(store_dir or DEFAULT_STORE_DIR) / DEFAULT_STORE_FILE


def _read(store_dir: Path | str | None = None) -> dict[str, Any]:
    path = _path(store_dir)
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 — a corrupt file reads as "nothing persisted yet"
        return {}


def _write(payload: dict[str, Any], store_dir: Path | str | None = None) -> None:
    path = _path(store_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.replace(tmp, path)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _current_company() -> str | None:
    try:
        from utils.tally_company import get_target_companies

        companies = get_target_companies()
        return companies[-1]["name"] if companies else None
    except Exception:  # noqa: BLE001
        return None


def fetch_and_store(store_dir: Path | str | None = None) -> dict[str, Any]:
    """Fetches the tracked group totals LIVE from Tally and persists them.
    Called by the scheduled sync. Returns a small result dict; never
    raises, so a Tally hiccup cannot fail an otherwise-successful sync.

    A failed fetch leaves the previously persisted values untouched —
    stale-but-real beats blank, as long as the staleness is visible, and
    `synced_at` makes it visible."""
    company = _current_company()
    try:
        from datetime import date as _date

        import tally_mcp

        today = _date.today()
        fy_start_year = today.year if today.month >= 4 else today.year - 1
        result = tally_mcp.get_balance_sheet_group_totals(f"{fy_start_year}-04-01", today.strftime("%Y-%m-%d"))
        if result.get("status") != "success":
            return {"status": "FAILED", "reason": f"Tally returned status {result.get('status')!r}", "company": company}
        groups = result.get("groups") or {}
    except Exception as exc:  # noqa: BLE001
        return {"status": "FAILED", "reason": f"{type(exc).__name__}: {exc}", "company": company}

    synced_at = datetime.now(timezone.utc).isoformat()
    with _LOCK:
        payload = _read(store_dir)
        companies = payload.setdefault("companies", {})
        entry = companies.setdefault(company or "", {})
        stored = 0
        missing: list[str] = []
        for group in TRACKED_GROUPS:
            found = groups.get(group)
            if not found:
                missing.append(group)
                continue
            entry[group] = {"amount": found["amount"], "synced_at": synced_at}
            stored += 1
        payload["last_attempt_at"] = synced_at
        _write(payload, store_dir)

    # A Balance Sheet that parsed fine but contained NONE of the tracked
    # groups is a failure, not a success with nothing to do.
    #
    # Real incident, 2026-12-09: Tally intermittently answers
    # get_company_name() with "Unknown Company" (reproduced live on this
    # machine shortly after a restart, while the restored company was
    # still settling). In that state the Balance Sheet request still
    # returns a well-formed report with status "success" — just not this
    # company's, so neither "Sundry Debtors" nor "Sundry Creditors"
    # appears in it. The old code counted that as {"status": "OK",
    # "groups_stored": 0}; ingestion.py only records an error when
    # status != "OK", so the run reported success, stored nothing, and
    # left the previous day's receivables HEADLINE in place — ₹1.23 Cr
    # persisted while Tally's live figure was ₹1.39 Cr, with no error
    # anywhere in the sync result, the logs, or the UI.
    #
    # Keeping the stale amounts is still right (stale-but-real beats
    # blank, as the docstring says) — what was wrong is calling it OK.
    # The caller now gets a reason it can surface.
    if stored == 0:
        return {
            "status": "FAILED",
            "reason": (
                f"Tally's Balance Sheet parsed but contained none of the tracked groups "
                f"({', '.join(missing)}) — {len(groups)} other group(s) were returned, which "
                f"means the report was not for these books (Tally can answer as "
                f"'Unknown Company' while a company is still loading). Previously stored "
                f"values were left untouched and are now stale."
            ),
            "company": company,
            "groups_stored": 0,
            "synced_at": synced_at,
        }
    return {
        "status": "OK",
        "company": company,
        "groups_stored": stored,
        "groups_missing": missing,
        "synced_at": synced_at,
    }


def get_group_total(group: str, store_dir: Path | str | None = None, allow_live_refresh: bool = True) -> BalanceSheetTotal:
    """The persisted total for one group, refreshing live first if it is
    missing or older than MAX_AGE_HOURS_BEFORE_LIVE_REFRESH.

    `allow_live_refresh=False` makes this purely a read — used by tests
    and by any caller that must not make a network call."""
    company = _current_company()
    if not company:
        return BalanceSheetTotal(group, None, None, None, False,
                                 "No Tally company is configured, so the Balance Sheet total cannot be scoped to one set of books.")

    def _load() -> dict[str, Any] | None:
        entry = ((_read(store_dir).get("companies") or {}).get(company) or {}).get(group)
        return entry if isinstance(entry, dict) and entry.get("amount") is not None else None

    entry = _load()
    if allow_live_refresh and _needs_refresh(entry):
        fetch_and_store(store_dir)
        entry = _load() or entry

    if not entry:
        return BalanceSheetTotal(
            group, None, company, None, False,
            f"Tally's Balance Sheet '{group}' total has never been synced for {company}. Run a Tally sync to populate it.",
        )
    return BalanceSheetTotal(group, float(entry["amount"]), company, entry.get("synced_at"), True)


def _needs_refresh(entry: dict[str, Any] | None) -> bool:
    if not entry:
        return True
    synced_at = entry.get("synced_at")
    if not synced_at:
        return True
    try:
        when = datetime.fromisoformat(synced_at)
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return True
    age_hours = (datetime.now(timezone.utc) - when).total_seconds() / 3600
    return age_hours > MAX_AGE_HOURS_BEFORE_LIVE_REFRESH


def receivables_total(**kwargs) -> BalanceSheetTotal:
    return get_group_total(SUNDRY_DEBTORS, **kwargs)


def payables_total(**kwargs) -> BalanceSheetTotal:
    return get_group_total(SUNDRY_CREDITORS, **kwargs)
