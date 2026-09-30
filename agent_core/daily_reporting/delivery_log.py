"""Daily Business Reporting — delivery history & idempotency, Phase 57
Section 7/10.

The append-only record of every generation/delivery ATTEMPT — real
successes, real failures, and real skips (kill switch active, reporting
disabled, stale data) are all recorded, never silently dropped. This is
also the idempotency key store: `already_delivered()` is checked BEFORE
a real send is attempted, keyed on (report_date, channel, a stable hash
of the recipient list) — the same (date, recipients) pair can be
re-attempted safely after a failure (a retry), but a channel that already
recorded a real "sent" status for that exact (date, recipients) pair is
never sent to again automatically (Section 7: "Prevent duplicate reports
for the same date and recipient... use idempotent retries").
"""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "daily_reporting"
DEFAULT_STORE_FILE = "delivery_log.json"

MAX_ENTRIES_KEPT = 1000

STATUS_SENT = "SENT"
STATUS_FAILED = "FAILED"
STATUS_SKIPPED = "SKIPPED"
VALID_STATUSES = frozenset({STATUS_SENT, STATUS_FAILED, STATUS_SKIPPED})


def recipients_key(recipients: list[str]) -> str:
    """A stable, order-independent fingerprint of a recipient list — never
    the raw recipient addresses themselves in the dict KEY (the addresses
    are still stored in the record's own `recipients` field, but the key
    used for idempotency lookups doesn't require reconstructing the exact
    original ordering/casing)."""
    normalized = sorted(r.strip().lower() for r in recipients if r.strip())
    raw = "|".join(normalized)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class DeliveryRecord:
    delivery_id: str
    report_date: str
    channel: str  # "email" | "whatsapp"
    recipients: list[str]
    status: str
    reason: str | None
    attempted_at: str
    attempted_by: str  # "scheduler" or a real username for a manual/test send
    is_test: bool = False
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DeliveryRecord":
        return cls(
            delivery_id=data["delivery_id"],
            report_date=data["report_date"],
            channel=data["channel"],
            recipients=list(data.get("recipients") or []),
            status=data["status"],
            reason=data.get("reason"),
            attempted_at=data["attempted_at"],
            attempted_by=data.get("attempted_by", ""),
            is_test=bool(data.get("is_test", False)),
            history=list(data.get("history") or []),
        )


def _make_delivery_id(report_date: str, channel: str, recip_key: str, is_test: bool) -> str:
    suffix = "test" if is_test else "live"
    return f"delivery_{report_date}_{channel}_{recip_key}_{suffix}"


class DeliveryLogStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, DeliveryRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, DeliveryRecord]:
        if self._records is not None:
            return self._records
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: DeliveryRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError):
                self._records = {}
        else:
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        if len(records) > MAX_ENTRIES_KEPT:
            keep_ids = sorted(records.keys(), key=lambda k: records[k].attempted_at)[-MAX_ENTRIES_KEPT:]
            records = {k: records[k] for k in keep_ids}
            self._records = records
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in records.items()}, f, indent=2, ensure_ascii=False)

    def already_delivered(self, report_date: str, channel: str, recipients: list[str], is_test: bool = False) -> bool:
        """True only if a real SENT record already exists for this exact
        (date, channel, recipient set, test-vs-live). A prior FAILED or
        SKIPPED attempt never blocks a retry."""
        recip_key = recipients_key(recipients)
        delivery_id = _make_delivery_id(report_date, channel, recip_key, is_test)
        with self._lock:
            rec = self._load().get(delivery_id)
            return rec is not None and rec.status == STATUS_SENT

    def record(
        self,
        report_date: str,
        channel: str,
        recipients: list[str],
        status: str,
        reason: str | None,
        attempted_by: str,
        is_test: bool = False,
    ) -> DeliveryRecord:
        if status not in VALID_STATUSES:
            raise ValueError(f"Invalid delivery status: {status!r}")
        recip_key = recipients_key(recipients)
        delivery_id = _make_delivery_id(report_date, channel, recip_key, is_test)
        now = datetime.now(timezone.utc).isoformat()
        event = {"timestamp": now, "status": status, "reason": reason, "attempted_by": attempted_by}
        with self._lock:
            records = self._load()
            existing = records.get(delivery_id)
            history = (existing.history if existing else []) + [event]
            record = DeliveryRecord(
                delivery_id=delivery_id,
                report_date=report_date,
                channel=channel,
                recipients=list(recipients),
                status=status,
                reason=reason,
                attempted_at=now,
                attempted_by=attempted_by,
                is_test=is_test,
                history=history,
            )
            records[delivery_id] = record
            self._persist()
            return record

    def list_for_date(self, report_date: str) -> list[DeliveryRecord]:
        with self._lock:
            return [r for r in self._load().values() if r.report_date == report_date]

    def list_recent(self, limit: int = 50) -> list[DeliveryRecord]:
        with self._lock:
            records = sorted(self._load().values(), key=lambda r: r.attempted_at, reverse=True)
            return records[:limit]

    def reset(self) -> None:
        self._records = None


_STORE: DeliveryLogStore | None = None


def get_delivery_log_store() -> DeliveryLogStore:
    global _STORE
    if _STORE is None:
        _STORE = DeliveryLogStore()
    return _STORE
