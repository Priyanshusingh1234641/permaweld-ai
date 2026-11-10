"""Smart Stock alert notifier — MASTER TASK v3, Part 4.

Turns `smart_stock_calculator`'s per-item plan into WATCH/CRITICAL/
OUT_OF_STOCK notifications, queued ONLY through `agent_core.notifications.
test_mode_outbox` — never a real send (see that module's own docstring for
why this is structural, not a flag).

Deliberately NOT wired into `agent_core/alerts/alert_observation.py`'s
`_OBSERVERS`/`observe_current_alerts()` pipeline in this part. Real finding
from reading `alert_lifecycle_service.py` before writing this module:
`run_observation()` calls `_notify_new_critical_alerts()` automatically on
every newly-new/reactivated record with `severity == "CRITICAL"`, which
sends a REAL email via `AlertAgent.send_email()` (Gmail SMTP, Phase 61),
gated only by the Automation Kill Switch — not by TEST MODE. Feeding this
part's CRITICAL stock findings into that pipeline would silently violate
the owner's own hard safety rule ("NOTHING is sent... No live SMTP
sending"). So Smart Stock alerts stay on this dedicated, test-mode-only
path for now; wiring a (non-CRITICAL-labelled, or otherwise guarded)
version into the general Alert Center is left to Part 5 ("Alerts revamp"),
which is explicitly about that UI/routing integration — not silently done
here.

Dedupe: one notification per (item, status) per calendar day, tracked in a
small local JSON store (`data/stock_alert_dedupe.json`) — running the check
more than once on the same day (e.g. a manual re-trigger) never re-queues
the same alert.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_core.notifications.test_mode_outbox import send_test_mode
from agent_core.stock_intelligence.smart_stock_calculator import (
    STATUS_CRITICAL,
    STATUS_OUT_OF_STOCK,
    STATUS_WATCH,
)

# Role identifiers, NOT real email addresses — this app has no per-role
# contact-email lookup for desk4 anywhere (confirmed by grep; only MD has
# one, ALERT_TO_EMAIL, used by the separate legacy/run_daily_alerts.py).
# Since every send here is TEST MODE only (local outbox, never dispatched),
# using the role name itself is honest; wire to real addresses once the
# owner provides them for both roles.
DEFAULT_RECIPIENTS = ("md", "desk4")

_ALERT_STATUSES = (STATUS_WATCH, STATUS_CRITICAL, STATUS_OUT_OF_STOCK)

DEFAULT_DEDUPE_PATH = Path(__file__).resolve().parents[2] / "data" / "stock_alert_dedupe.json"


def _dedupe_path(path: str | Path | None) -> Path:
    return Path(path) if path else DEFAULT_DEDUPE_PATH


def _load_dedupe(path: Path) -> dict[str, list[str]]:
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_dedupe(path: Path, data: dict[str, list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    tmp.replace(path)


def _explanation_for(item: dict[str, Any]) -> str:
    status = item["status"]
    name = item["product_name"]
    if status == STATUS_OUT_OF_STOCK:
        return f"{name}: OUT OF STOCK (current stock {item['current_stock']}). What to do: place a reorder now."
    cover = item.get("days_of_cover")
    cover_text = f"{cover:.1f} days" if isinstance(cover, (int, float)) else "unknown (no recent movement)"
    confidence = item.get("confidence")
    reorder_qty = item.get("reorder_qty")
    reorder_text = f" Suggested reorder quantity: {reorder_qty:.0f}." if isinstance(reorder_qty, (int, float)) else ""
    what_to_do = "Place a reorder soon." if status == STATUS_CRITICAL else "Plan a reorder in the next few days."
    return (
        f"{name}: {status} — {cover_text} of cover left (confidence: {confidence}). "
        f"{what_to_do}{reorder_text}"
    )


def build_and_queue_stock_alerts(
    plan: dict[str, Any],
    recipients: tuple[str, ...] = DEFAULT_RECIPIENTS,
    dedupe_path: str | Path | None = None,
    outbox_dir: str | Path | None = None,
) -> dict[str, Any]:
    """`plan` is `smart_stock_calculator.build_smart_stock_plan()`'s own
    return value. Returns a summary of what was queued vs. skipped
    (deduped) this call — never raises on a plan with status != "OK"
    (reports DATA_NOT_AVAILABLE honestly instead)."""
    if plan.get("status") != "OK":
        return {"status": plan.get("status", "DATA_NOT_AVAILABLE"), "reason": plan.get("reason"), "queued": [], "skipped_duplicate": []}

    data_as_of = plan["data_as_of"]
    path = _dedupe_path(dedupe_path)
    dedupe = _load_dedupe(path)
    already_sent_today = set(dedupe.get(data_as_of, []))

    queued: list[dict[str, Any]] = []
    skipped: list[str] = []

    alertable = [item for item in plan["items"] if item["status"] in _ALERT_STATUSES]
    # Critical/out-of-stock first — if a caller caps how many get sent
    # per run, the most urgent ones go out first.
    alertable.sort(key=lambda i: _ALERT_STATUSES.index(i["status"]), reverse=True)

    for item in alertable:
        dedupe_key = f"{item['product_name']}::{item['status']}"
        if dedupe_key in already_sent_today:
            skipped.append(dedupe_key)
            continue

        severity = "CRITICAL" if item["status"] in (STATUS_CRITICAL, STATUS_OUT_OF_STOCK) else "WATCH"
        record = send_test_mode(
            channel="email",
            to=list(recipients),
            subject=f"[Permaweld Stock Alert — {severity}] {item['product_name']}",
            body=_explanation_for(item),
            source="smart_stock_calculator",
            outbox_dir=outbox_dir,
        )
        queued.append({"dedupe_key": dedupe_key, "outbox_id": record["id"], "severity": severity})
        already_sent_today.add(dedupe_key)
        skipped_local = dedupe.setdefault(data_as_of, [])
        if dedupe_key not in skipped_local:
            skipped_local.append(dedupe_key)

    _save_dedupe(path, dedupe)

    return {
        "status": "OK",
        "data_as_of": data_as_of,
        "queued": queued,
        "skipped_duplicate": skipped,
        "watch_count": plan.get("watch_count"),
        "critical_count": plan.get("critical_count"),
        "out_of_stock_count": plan.get("out_of_stock_count"),
    }
