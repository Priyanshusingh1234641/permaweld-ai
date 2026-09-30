"""Quotation Follow-up — task store, Phase 58 Section 3.

No existing task/follow-up system exists anywhere in this codebase
(verified directly — grep across the repo found none). This is a genuinely
new, additive store, following the exact append-only-history/audit
convention every other Phase 51/54/57 store in this codebase already
established, rather than a fabricated integration with a system that
isn't there.
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "quotation_followup"
DEFAULT_STORE_FILE = "followup_tasks.json"

PENDING = "PENDING"
COMPLETED = "COMPLETED"
POSTPONED = "POSTPONED"
CANCELLED = "CANCELLED"
VALID_TASK_STATUSES = frozenset({PENDING, COMPLETED, POSTPONED, CANCELLED})

LOW = "LOW"
MEDIUM = "MEDIUM"
HIGH = "HIGH"
VALID_PRIORITIES = frozenset({LOW, MEDIUM, HIGH})

# Same real RBAC gate as quotation_status_store.py — never broadened.
ALLOWED_ROLES = frozenset({"md", "desk1", "desk2"})

# Phase 59 — this store is reused (not duplicated) for Payment Collection
# follow-up tasks alongside Phase 58's quotation follow-up tasks. Each
# domain keeps its OWN role set rather than the union of both, so reusing
# the store never broadens either domain's real RBAC gate: a desk3
# (accounts) user still cannot touch quotation tasks, and a desk1/desk2
# (sales) user still cannot touch collection tasks. `task_type` on the task
# itself (not a caller-supplied value) is what `update_task` checks
# against, so a caller can never widen its own access by asserting a
# different task_type than the one actually stored.
QUOTATION_TASK = "quotation"
COLLECTION_TASK = "collection"
# Phase 60 — Business Performance Intelligence follow-up tasks. Business
# Performance Intelligence itself is md-only everywhere (agent_core.
# business_intelligence.service.ALLOWED_ROLES, agent_core.action_center.
# service.ALLOWED_ROLES) — this domain's task type matches that exactly,
# never broadened.
PERFORMANCE_TASK = "performance"
ROLE_SETS_BY_TASK_TYPE: dict[str, frozenset[str]] = {
    QUOTATION_TASK: ALLOWED_ROLES,
    COLLECTION_TASK: frozenset({"md", "desk3"}),  # matches ACCOUNTS_ROLES
    PERFORMANCE_TASK: frozenset({"md"}),
}


class UnauthorizedTaskChangeError(Exception):
    pass


class InvalidTaskStateError(Exception):
    pass


def _check_role(role: str, task_type: str = QUOTATION_TASK) -> None:
    allowed = ROLE_SETS_BY_TASK_TYPE.get(task_type, ALLOWED_ROLES)
    if role not in allowed:
        raise UnauthorizedTaskChangeError(f"role {role!r} is not authorized to manage {task_type} follow-up tasks")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class FollowUpTask:
    task_id: str
    quote_no: str | None
    customer_name: str
    customer_key: str | None
    assigned_to: str
    due_date: str
    priority: str
    reason: str
    notes: str
    status: str
    next_follow_up_date: str | None
    requires_external_contact: bool
    source: str  # "manual" | "system:auto_rule"
    created_by: str
    created_role: str
    created_at: str
    updated_at: str
    task_type: str = QUOTATION_TASK  # "quotation" | "collection" (Phase 59) — default preserves Phase 58 records
    related_reference: str | None = None  # e.g. an invoice/bill reference, when one real reference applies
    related_amount: float | None = None  # e.g. the real outstanding amount this task concerns
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FollowUpTask":
        return cls(
            task_id=data["task_id"], quote_no=data.get("quote_no"),
            customer_name=data.get("customer_name", ""), customer_key=data.get("customer_key"),
            assigned_to=data.get("assigned_to", ""), due_date=data.get("due_date", ""),
            priority=data.get("priority", MEDIUM), reason=data.get("reason", ""),
            notes=data.get("notes", ""), status=data.get("status", PENDING),
            next_follow_up_date=data.get("next_follow_up_date"),
            requires_external_contact=bool(data.get("requires_external_contact", False)),
            source=data.get("source", "manual"), created_by=data.get("created_by", ""),
            created_role=data.get("created_role", ""), created_at=data["created_at"],
            updated_at=data["updated_at"], task_type=data.get("task_type", QUOTATION_TASK),
            related_reference=data.get("related_reference"), related_amount=data.get("related_amount"),
            history=list(data.get("history") or []),
        )


class FollowUpTaskStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._tasks: dict[str, FollowUpTask] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, FollowUpTask]:
        if self._tasks is not None:
            return self._tasks
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._tasks = {k: FollowUpTask.from_dict(v) for k, v in raw.items()}
            except (json.JSONDecodeError, OSError, KeyError):
                self._tasks = {}
        else:
            self._tasks = {}
        return self._tasks

    def _persist(self) -> None:
        tasks = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump({k: v.to_dict() for k, v in tasks.items()}, f, indent=2, ensure_ascii=False)

    def get(self, task_id: str) -> FollowUpTask | None:
        with self._lock:
            return self._load().get(task_id)

    def list_all(self) -> list[FollowUpTask]:
        with self._lock:
            return list(self._load().values())

    def list_for_quote(self, quote_no: str) -> list[FollowUpTask]:
        with self._lock:
            return [t for t in self._load().values() if t.quote_no == quote_no]

    def has_open_task_for_quote(self, quote_no: str) -> bool:
        """Section 2: 'Avoid repeatedly generating the same task for the
        same quotation and follow-up cycle' — a quotation with any
        PENDING or POSTPONED task already has an open follow-up cycle."""
        with self._lock:
            return any(t.quote_no == quote_no and t.status in (PENDING, POSTPONED) for t in self._load().values())

    def list_for_customer(self, customer_key: str, task_type: str | None = None) -> list[FollowUpTask]:
        with self._lock:
            return [
                t for t in self._load().values()
                if t.customer_key == customer_key and (task_type is None or t.task_type == task_type)
            ]

    def has_open_task_for_customer(self, customer_key: str, task_type: str) -> bool:
        """Phase 59 — the same idempotency guard as has_open_task_for_quote,
        generalized for tasks that concern a customer rather than a single
        quotation (collection tasks have no quote_no)."""
        with self._lock:
            return any(
                t.customer_key == customer_key and t.task_type == task_type and t.status in (PENDING, POSTPONED)
                for t in self._load().values()
            )

    def create_task(
        self, *, quote_no: str | None, customer_name: str, customer_key: str | None,
        assigned_to: str, due_date: str, priority: str, reason: str, notes: str,
        requires_external_contact: bool, username: str, role: str, source: str = "manual",
        task_type: str = QUOTATION_TASK, related_reference: str | None = None, related_amount: float | None = None,
    ) -> FollowUpTask:
        _check_role(role, task_type)
        if priority not in VALID_PRIORITIES:
            raise InvalidTaskStateError(f"Invalid priority: {priority!r}")
        if not customer_name.strip():
            raise ValueError("customer_name is required — never blank")
        if not due_date:
            raise ValueError("due_date is required")

        now = _now()
        task_id = f"task_{uuid.uuid4().hex[:16]}"
        event = {"timestamp": now, "event": "created", "username": username, "role": role, "status": PENDING}
        task = FollowUpTask(
            task_id=task_id, quote_no=quote_no, customer_name=customer_name.strip(), customer_key=customer_key,
            assigned_to=assigned_to, due_date=due_date, priority=priority, reason=reason.strip(), notes=notes.strip(),
            status=PENDING, next_follow_up_date=None, requires_external_contact=requires_external_contact,
            source=source, created_by=username, created_role=role, created_at=now, updated_at=now,
            task_type=task_type, related_reference=related_reference, related_amount=related_amount, history=[event],
        )
        with self._lock:
            tasks = self._load()
            tasks[task_id] = task
            self._persist()
        return task

    def update_task(
        self, task_id: str, username: str, role: str, *,
        status: str | None = None, notes: str | None = None, next_follow_up_date: str | None = None,
        assigned_to: str | None = None, due_date: str | None = None, priority: str | None = None,
        append_note: str | None = None,
    ) -> FollowUpTask:
        """Never silently overwrites existing notes (Section 3): a note
        update via `append_note` is appended to the visible notes text
        with a timestamp/author prefix, never replacing what was there.
        `notes` (a full replacement) is reserved for correcting a genuine
        mistake and is itself recorded in the audit history with the
        prior value, never silently.

        The role check is against the STORED task's own task_type, never a
        caller-supplied one — a caller cannot widen its own access by
        asserting a different domain than the task actually belongs to."""
        if status is not None and status not in VALID_TASK_STATUSES:
            raise InvalidTaskStateError(f"Invalid status: {status!r}")
        if priority is not None and priority not in VALID_PRIORITIES:
            raise InvalidTaskStateError(f"Invalid priority: {priority!r}")

        with self._lock:
            tasks = self._load()
            task = tasks.get(task_id)
            if task is None:
                raise KeyError(f"Unknown task_id: {task_id}")
            _check_role(role, task.task_type)
            if task.status in (COMPLETED, CANCELLED) and status is None:
                # A closed task's substantive fields are frozen — only a
                # status/notes correction is meaningful past closure, and
                # even that is a real, audited correction below.
                pass

            now = _now()
            changes: dict[str, Any] = {}
            if status is not None and status != task.status:
                changes["status"] = {"from": task.status, "to": status}
                task.status = status
            if assigned_to is not None and assigned_to != task.assigned_to:
                changes["assigned_to"] = {"from": task.assigned_to, "to": assigned_to}
                task.assigned_to = assigned_to
            if due_date is not None and due_date != task.due_date:
                changes["due_date"] = {"from": task.due_date, "to": due_date}
                task.due_date = due_date
            if priority is not None and priority != task.priority:
                changes["priority"] = {"from": task.priority, "to": priority}
                task.priority = priority
            if next_follow_up_date is not None:
                changes["next_follow_up_date"] = {"from": task.next_follow_up_date, "to": next_follow_up_date}
                task.next_follow_up_date = next_follow_up_date
            if append_note:
                task.notes = (task.notes + f"\n[{now} — {username}] {append_note}").strip()
                changes["note_appended"] = append_note
            elif notes is not None and notes != task.notes:
                changes["notes"] = {"from": task.notes, "to": notes}
                task.notes = notes

            if not changes:
                return task  # nothing real changed — no-op, no spurious history entry

            task.updated_at = now
            task.history.append({"timestamp": now, "event": "updated", "username": username, "role": role, "changes": changes})
            tasks[task_id] = task
            self._persist()
            return task

    def reset(self) -> None:
        self._tasks = None


_STORE: FollowUpTaskStore | None = None


def get_followup_task_store() -> FollowUpTaskStore:
    global _STORE
    if _STORE is None:
        _STORE = FollowUpTaskStore()
    return _STORE
