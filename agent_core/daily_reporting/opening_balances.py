"""Daily Business Reporting — Opening Balance Setup, Phase 57 Section 2.

The verified starting point for the daily outstanding/stock rollforward:
total + customer-wise outstanding, product-wise stock, an effective date,
a source description, and a verified flag. MD-only — the same
authorization gate (`agent_core.approval.approval_rules.APPROVER_ROLES`)
every other production-facing judgment call in this codebase already
uses (`outcomes.record_manual_outcome()`, `population.run_population()`,
`model_registry.activate()`).

Never invents a figure: every value here is exactly what a human MD
typed in or confirmed from an import — nothing is computed, estimated,
or defaulted to zero. An accidental overwrite of an already-VERIFIED
record is refused unless the caller explicitly passes
`confirm_overwrite=True` (mirrors the same "explicit confirmation to
replace an existing outcome" pattern `agent_core/learning/evidence_store.py`
already uses for recommendation outcomes). Every write — the very first
one and every correction after it — is appended to an immutable,
append-only `history` list; nothing here ever rewrites history, only adds
to it (same convention `agent_core/llm/outcomes.py`'s `OutcomeRecord`
already established).
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "daily_reporting"
DEFAULT_STORE_FILE = "opening_balances.json"


class UnauthorizedOpeningBalanceChangeError(Exception):
    pass


class OpeningBalanceOverwriteRequiresConfirmationError(Exception):
    pass


def _check_role(role: str) -> None:
    from agent_core.approval.approval_rules import APPROVER_ROLES

    if role not in APPROVER_ROLES:
        raise UnauthorizedOpeningBalanceChangeError(f"role {role!r} is not authorized to set opening balances (md only)")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class OpeningBalanceRecord:
    effective_date: str  # YYYY-MM-DD, the real calendar date this opening balance is "as of"
    outstanding_total: float
    outstanding_by_customer: dict[str, float]
    stock_by_product: dict[str, float]
    source: str  # human-entered: e.g. "Tally export 2026-09-28", "manual count"
    verified: bool
    verified_by: str
    verified_role: str
    notes: str
    created_at: str
    updated_at: str
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OpeningBalanceRecord":
        return cls(
            effective_date=data["effective_date"],
            outstanding_total=data["outstanding_total"],
            outstanding_by_customer=dict(data.get("outstanding_by_customer") or {}),
            stock_by_product=dict(data.get("stock_by_product") or {}),
            source=data["source"],
            verified=bool(data.get("verified", False)),
            verified_by=data.get("verified_by", ""),
            verified_role=data.get("verified_role", ""),
            notes=data.get("notes", ""),
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            history=list(data.get("history") or []),
        )


class OpeningBalanceStore:
    """A single current opening-balance record — this is the ONE real
    starting point the daily rollforward is anchored to. Re-setting it
    (a correction) is allowed but is treated as a real, audited event, not
    a silent overwrite (Section 2: "Prevent accidental overwrites... Keep
    an audit trail for initial setup and every correction")."""

    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._record: OpeningBalanceRecord | None = None
        self._loaded = False

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> OpeningBalanceRecord | None:
        if self._loaded:
            return self._record
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._record = OpeningBalanceRecord.from_dict(raw)
            except (json.JSONDecodeError, OSError, KeyError):
                self._record = None
        self._loaded = True
        return self._record

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump(self._record.to_dict(), f, indent=2, ensure_ascii=False)

    def get(self) -> OpeningBalanceRecord | None:
        with self._lock:
            return self._load()

    def set_opening_balances(
        self,
        *,
        effective_date: str,
        outstanding_total: float,
        outstanding_by_customer: dict[str, float],
        stock_by_product: dict[str, float],
        source: str,
        verified: bool,
        username: str,
        role: str,
        notes: str = "",
        confirm_overwrite: bool = False,
    ) -> OpeningBalanceRecord:
        _check_role(role)
        if not source or not source.strip():
            raise ValueError("A real source description is required (e.g. 'Tally export 2026-09-28', 'manual physical count') — never left blank.")

        now = _now()
        with self._lock:
            existing = self._load()
            if existing is not None and existing.verified and not confirm_overwrite:
                raise OpeningBalanceOverwriteRequiresConfirmationError(
                    "An existing, verified opening balance record already exists "
                    f"(effective_date={existing.effective_date}, verified_by={existing.verified_by!r}). "
                    "Pass confirm_overwrite=True to replace it — this is never done silently."
                )

            event = {
                "event": "correction" if existing is not None else "initial_setup",
                "effective_date": effective_date,
                "outstanding_total": outstanding_total,
                "source": source,
                "verified": verified,
                "username": username,
                "role": role,
                "notes": notes,
                "timestamp": now,
                "previous_effective_date": existing.effective_date if existing is not None else None,
                "previous_outstanding_total": existing.outstanding_total if existing is not None else None,
            }
            history = (existing.history if existing is not None else []) + [event]

            record = OpeningBalanceRecord(
                effective_date=effective_date,
                outstanding_total=outstanding_total,
                outstanding_by_customer=dict(outstanding_by_customer or {}),
                stock_by_product=dict(stock_by_product or {}),
                source=source,
                verified=verified,
                verified_by=username if verified else (existing.verified_by if existing else ""),
                verified_role=role if verified else (existing.verified_role if existing else ""),
                notes=notes,
                created_at=existing.created_at if existing is not None else now,
                updated_at=now,
                history=history,
            )
            self._record = record
            self._persist()
            return record

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._record = None
        self._loaded = False


_STORE: OpeningBalanceStore | None = None


def get_opening_balance_store() -> OpeningBalanceStore:
    global _STORE
    if _STORE is None:
        _STORE = OpeningBalanceStore()
    return _STORE
