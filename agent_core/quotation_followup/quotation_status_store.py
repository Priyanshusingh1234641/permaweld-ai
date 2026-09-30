"""Quotation Follow-up — status overlay, Phase 58 Section 1/4.

quote_log.json (the real, authoritative quotation record — see
quotation_source.py's own docstring) has no status field at all. Rather
than add one to that file (which would mean writing into
`fastapi_service/routers/quotation.py`'s own exclusive write path — a
module this phase's own instructions say not to duplicate or refactor),
this is a separate, foreign-keyed overlay: one record per real quote_no,
holding only the *workflow* state (status, notes, an optional order
reference for a real conversion) that quote_log.json was never designed
to carry. Mirrors the exact pattern `agent_core/llm/outcomes.py`'s
`OutcomeRecord` already established for the same reason (a real source
record with no built-in outcome field).

Status vocabulary (Section 1's own list, honestly narrowed to what this
system can actually know): a quotation is only ever logged AFTER its PDF
is generated (no draft-save step exists — quotation.py's own
`intelligence_summary()` docstring already establishes this), so every
real quotation starts at PENDING — never fabricated as "already accepted"
or "already rejected" just because it exists. A human (or the documented
automatic expiry sweep, attributed to "system:expiry_sweep") is the only
way a quotation ever leaves PENDING.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "quotation_followup"
DEFAULT_STORE_FILE = "quotation_status.json"

PENDING = "PENDING"
ACCEPTED = "ACCEPTED"
REJECTED = "REJECTED"
EXPIRED = "EXPIRED"
CONVERTED = "CONVERTED"
VALID_STATUSES = frozenset({PENDING, ACCEPTED, REJECTED, EXPIRED, CONVERTED})

# A human can move a PENDING quotation to any resolved state, or correct a
# resolved state to another one (a real correction — e.g. "accepted" was
# recorded in error, it was actually rejected). CONVERTED is only ever
# reached via conversion_service.py's own dedicated, validated path — not
# a bare status-set call — so it is deliberately excluded from the plain
# transition set below (Section 4: "do not create an order automatically").
_PLAIN_TRANSITIONS = frozenset({PENDING, ACCEPTED, REJECTED, EXPIRED})

# Roles allowed to touch quotation follow-up state — mirrors
# server/src/routes/quotation.routes.ts's own real RBAC gate
# (requireRole("md","desk1","desk2")) exactly, never broadened.
ALLOWED_ROLES = frozenset({"md", "desk1", "desk2"})


class UnauthorizedFollowUpChangeError(Exception):
    pass


class InvalidQuotationStatusError(Exception):
    pass


def _check_role(role: str) -> None:
    if role not in ALLOWED_ROLES:
        raise UnauthorizedFollowUpChangeError(f"role {role!r} is not authorized to change quotation follow-up status")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class QuotationStatusRecord:
    quote_no: str
    status: str
    order_reference: str | None
    notes: str
    updated_by: str
    updated_role: str
    created_at: str
    updated_at: str
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "QuotationStatusRecord":
        return cls(
            quote_no=data["quote_no"],
            status=data.get("status", PENDING),
            order_reference=data.get("order_reference"),
            notes=data.get("notes", ""),
            updated_by=data.get("updated_by", ""),
            updated_role=data.get("updated_role", ""),
            created_at=data["created_at"],
            updated_at=data["updated_at"],
            history=list(data.get("history") or []),
        )


class QuotationStatusStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: dict[str, QuotationStatusRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, QuotationStatusRecord]:
        if self._records is not None:
            return self._records
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: QuotationStatusRecord.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError):
                self._records = {}
        else:
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in records.items()}, f, indent=2, ensure_ascii=False)

    def get(self, quote_no: str) -> QuotationStatusRecord | None:
        with self._lock:
            return self._load().get(quote_no)

    def list_all(self) -> list[QuotationStatusRecord]:
        with self._lock:
            return list(self._load().values())

    def set_status(
        self, quote_no: str, status: str, username: str, role: str, notes: str = "",
    ) -> QuotationStatusRecord:
        """The plain status-transition path — never reaches CONVERTED (see
        module docstring); conversion_service.py owns that transition."""
        _check_role(role)
        if status not in _PLAIN_TRANSITIONS:
            raise InvalidQuotationStatusError(
                f"Invalid or disallowed status via this path: {status!r} (use conversion_service for CONVERTED)"
            )
        return self._write(quote_no, status, username, role, notes, order_reference=None)

    def mark_converted(self, quote_no: str, order_reference: str, username: str, role: str, notes: str = "") -> QuotationStatusRecord:
        """Internal — called only by conversion_service.py after its own
        validation (Section 4). Never called directly by the API layer."""
        _check_role(role)
        return self._write(quote_no, CONVERTED, username, role, notes, order_reference=order_reference)

    def mark_expired_by_system(self, quote_no: str) -> QuotationStatusRecord:
        """The one automatic transition this store allows — a quotation
        still PENDING past its implied validity date. Attributed to
        'system:expiry_sweep', never presented as a human decision, and
        only ever applied to a quotation still PENDING (never overwrites a
        human's ACCEPTED/REJECTED/CONVERTED decision)."""
        with self._lock:
            records = self._load()
            existing = records.get(quote_no)
            if existing is not None and existing.status != PENDING:
                return existing  # a human decision already exists — never overwritten
            return self._write_locked(records, quote_no, EXPIRED, "system", "system", "Automatically marked expired — past implied validity date with no recorded response.", None)

    def _write(self, quote_no: str, status: str, username: str, role: str, notes: str, order_reference: str | None) -> QuotationStatusRecord:
        with self._lock:
            records = self._load()
            return self._write_locked(records, quote_no, status, username, role, notes, order_reference)

    def _write_locked(self, records: dict[str, QuotationStatusRecord], quote_no: str, status: str, username: str, role: str, notes: str, order_reference: str | None) -> QuotationStatusRecord:
        now = _now()
        existing = records.get(quote_no)
        event = {
            "timestamp": now, "status": status, "username": username, "role": role,
            "notes": notes, "previous_status": existing.status if existing else None,
            "order_reference": order_reference,
        }
        history = (existing.history if existing else []) + [event]
        record = QuotationStatusRecord(
            quote_no=quote_no, status=status, order_reference=order_reference or (existing.order_reference if existing else None),
            notes=notes or (existing.notes if existing else ""), updated_by=username, updated_role=role,
            created_at=existing.created_at if existing else now, updated_at=now, history=history,
        )
        records[quote_no] = record
        self._persist()
        return record

    def reset(self) -> None:
        self._records = None


_STORE: QuotationStatusStore | None = None


def get_quotation_status_store() -> QuotationStatusStore:
    global _STORE
    if _STORE is None:
        _STORE = QuotationStatusStore()
    return _STORE
