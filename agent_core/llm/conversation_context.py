"""Phase 83B — lightweight, structured, per-conversation entity context.

Closes the Phase 83 audit's "no structured currently-referenced entity
state" gap (Part 10, item 4): today, resolving "its"/"that customer" relies
entirely on Claude re-reading raw conversation prose every turn. This gives
each conversation a small, server-side, IN-MEMORY structure recording what
customer/document a tool call ALREADY, authoritatively resolved earlier in
THIS SAME conversation — so a follow-up's entity reference is looked up
deterministically, not re-guessed from text.

This is NOT a second memory system. It is deliberately distinct from, and
has no relationship to, agent_core/memory/conversation_memory_store.py
(the Phase 66 OPT-IN, persisted, cross-conversation chat-history store for
the AI Memory & Privacy page) — that one stores TEXT a user explicitly
consented to save, forever (until deleted), across conversations. This one
never persists to disk, holds no raw text, exists only in this process's
memory, and disappears on an idle timeout or a service restart — exactly
the same lifetime/isolation contract agent_core.communication.
send_confirmation.SendConfirmationStore already established for its own
per-pending-action state (see that module's own docstring for the
precedent this mirrors).

Security (Phase 83B Section 14): entries are keyed by (username,
conversation_id) — never conversation_id alone — so two different users
can never collide onto the same entry even if their frontends happened to
generate the same opaque id (mirrors agent_core.communication.
send_confirmation's own f"{role}|{username}" composite-key precedent).
Only canonical_customer_id/display_name/document_reference are ever
stored — the exact same fields already surfaced to the frontend via an
OPEN_CUSTOMER/OPEN_INVOICE/OPEN_QUOTATION ui_action, never a raw business
record, never a confirmation token, never anything not already RBAC-gated
by the tool call that produced it.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

# A whole conversation's context is useful for much longer than a single
# pending confirmation (SendConfirmationStore's 10 minutes) — a real
# multi-question conversation can easily pause for several minutes between
# turns. 2 hours of inactivity is generous without being unbounded.
CONTEXT_TTL_SECONDS = 2 * 60 * 60
# Simple bound so an abandoned process can never grow this dict without
# limit — oldest-touched entries are evicted first once this is exceeded.
MAX_STORED_CONTEXTS = 2000

# Phase 83B Section 2 — purely informational "what page/area does this
# action correspond to" lookup, used ONLY to populate active_view/
# last_action for an optional frontend indicator and honest "what did we
# just open" answers. Mirrors next-app/lib/actions/action-registry.ts's
# own buildNavigationHref() routes exactly (kept in sync by inspection, not
# imported — the frontend file is TypeScript) — never drives any
# resolution decision itself.
ACTION_TYPE_TO_VIEW: dict[str, str] = {
    "OPEN_CUSTOMER": "customer_lookup",
    "OPEN_QUOTATION": "quotations",
    "OPEN_INVOICE": "invoices",
    "OPEN_OUTSTANDING": "outstanding",
    "OPEN_SALES": "sales_intelligence",
    "OPEN_STOCK": "stock_intelligence",
    "OPEN_AUTOMATION_CENTER": "automation",
    "OPEN_PURCHASE_HISTORY": "purchase_history",
    "OPEN_RECOMMENDATIONS": "recommendations",
    "OPEN_COMMAND_CENTER": "command_center",
    "OPEN_TALLY": "tally",
    "OPEN_FORECASTING": "forecasting",
    "OPEN_AI_MEMORY": "ai_memory",
}

# Phase 92 — JARVIS Task Memory & Recovery. A closed, small set of step
# statuses, enforced here (defense in depth — agent_core/llm/tools.py's
# tool_record_task_progress validates the exact same set BEFORE calling
# apply_update(), so this is the second, independent gate, same
# double-checked convention agent_core/llm/system_prompt.py's
# _SCREEN_CONTEXT_PATTERN already follows for Phase 90's screen context).
TASK_STEP_STATUSES: tuple[str, ...] = ("pending", "completed", "blocked", "failed")
# Data minimization + abuse-bounding (Section 4's "avoid storing
# unnecessary sensitive business data in task summaries," mirrored from
# every other free-text field already accepted into this store) — a short
# plain-language label/note, never a business figure or raw record.
MAX_TASK_TEXT_LENGTH = 300
# A real multi-step plan rarely needs more than a handful of steps; this
# is a defensive cap, not a design target, matching MAX_STORED_CONTEXTS's
# own "never grow without limit" reasoning.
MAX_TASK_STEPS = 20


@dataclass
class ActiveCustomer:
    customer_name: str
    canonical_customer_id: str
    confidence: str  # always "VERIFIED" — the only resolution _resolve_customer_identity() ever lets through
    source: str  # the tool name that resolved it

    def to_dict(self) -> dict[str, Any]:
        return {"customer_name": self.customer_name, "canonical_customer_id": self.canonical_customer_id, "confidence": self.confidence, "source": self.source}


@dataclass
class ActiveDocument:
    document_type: str  # "invoice" | "quotation"
    document_reference: str
    customer_name: str | None
    canonical_customer_id: str | None
    confidence: str
    source: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "document_type": self.document_type,
            "document_reference": self.document_reference,
            "customer_name": self.customer_name,
            "canonical_customer_id": self.canonical_customer_id,
            "confidence": self.confidence,
            "source": self.source,
        }


@dataclass
class TaskStep:
    """Phase 92 — one step of a multi-step task's plan, as Claude itself
    last reported it via record_task_progress. `status` is validated
    against TASK_STEP_STATUSES before this object is ever constructed
    (see apply_update() below) — this dataclass itself never re-checks,
    mirroring ActiveCustomer/ActiveDocument's own "the caller already
    validated" convention."""

    description: str
    status: str  # one of TASK_STEP_STATUSES
    note: str | None = None  # e.g. why a step is blocked/failed — optional, short

    def to_dict(self) -> dict[str, Any]:
        return {"description": self.description, "status": self.status, "note": self.note}


@dataclass
class TaskProgress:
    """Phase 92 — the CURRENT, single tracked task for this conversation
    (replaced wholesale on each record_task_progress call, never
    incrementally patched — see that tool's own docstring for why). Never
    itself proof that a step happened: this is Claude's own self-reported
    bookkeeping, not a structural guarantee — the REAL guarantee that a
    step is honest still comes from the tool result that step is based
    on, exactly like every other claim Claude makes in this system."""

    goal: str
    steps: list[TaskStep] = field(default_factory=list)
    needs_clarification: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"goal": self.goal, "steps": [s.to_dict() for s in self.steps], "needs_clarification": self.needs_clarification}


@dataclass
class ConversationContext:
    active_customer: ActiveCustomer | None = None
    active_document: ActiveDocument | None = None
    # Lightweight, derived, informational bookkeeping (Section 2) — never
    # used to drive resolution logic itself, only for an optional frontend
    # indicator and for honest "what did we last do" answers.
    active_view: str | None = None
    last_action: dict[str, Any] | None = None
    last_tool_result: dict[str, Any] | None = None
    # Phase 92 — see TaskProgress above. Same lifetime/scoping as every
    # other field on this SAME dataclass: this process's memory only,
    # keyed by (username, conversation_id), subject to the SAME
    # CONTEXT_TTL_SECONDS/MAX_STORED_CONTEXTS eviction as everything else
    # here — no separate store, no new persistence.
    task_progress: TaskProgress | None = None
    touched_at: float = field(default_factory=time.monotonic)

    def snapshot(self) -> dict[str, Any]:
        """A minimal, already-safe-to-return-to-the-frontend shape — IDs
        and references only, never a full business record (Section 2)."""
        return {
            "active_customer": self.active_customer.to_dict() if self.active_customer else None,
            "active_document": self.active_document.to_dict() if self.active_document else None,
            "active_view": self.active_view,
            "task_progress": self.task_progress.to_dict() if self.task_progress else None,
        }


class ConversationContextStore:
    """In-memory, per-process store. Never persisted to disk, never shared
    across processes — the same documented limitation
    send_confirmation.SendConfirmationStore already carries (a restart
    clears it; a brand-new conversation_id always starts clean, per
    Section 13)."""

    def __init__(self) -> None:
        self._contexts: dict[str, ConversationContext] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(username: str, conversation_id: str) -> str:
        return f"{username}|{conversation_id}"

    def _evict_expired_and_oldest_locked(self) -> None:
        now = time.monotonic()
        expired = [k for k, ctx in self._contexts.items() if now - ctx.touched_at > CONTEXT_TTL_SECONDS]
        for k in expired:
            del self._contexts[k]
        if len(self._contexts) > MAX_STORED_CONTEXTS:
            oldest_first = sorted(self._contexts.items(), key=lambda kv: kv[1].touched_at)
            for k, _ in oldest_first[: len(self._contexts) - MAX_STORED_CONTEXTS]:
                del self._contexts[k]

    def get(self, username: str, conversation_id: str | None) -> ConversationContext | None:
        """Returns None when there is nothing to resolve against yet (a
        brand-new conversation, or no conversation_id supplied at all) —
        callers must treat None exactly like an empty context, never crash
        on it."""
        if not conversation_id or not username:
            return None
        with self._lock:
            self._evict_expired_and_oldest_locked()
            ctx = self._contexts.get(self._key(username, conversation_id))
            if ctx is not None and time.monotonic() - ctx.touched_at > CONTEXT_TTL_SECONDS:
                return None
            return ctx

    def apply_update(self, username: str, conversation_id: str | None, update: dict[str, Any]) -> None:
        """The ONE place a context entry is ever mutated. `update` is the
        exact shape a tool's own `_context_update` payload carries (see
        agent_core/llm/client.py's run_chat(), which pops it the same way
        it already pops `ui_action`) — this function never re-derives or
        re-resolves anything itself, it only stores what a trusted,
        already-RBAC-checked tool call already resolved. A missing/absent
        key in `update` leaves that part of the context untouched —
        callers never pass a key to mean "clear this", satisfying Section
        6's "failed/ambiguous resolution must never erase valid existing
        context" by construction (a failed tool call never produces an
        update at all)."""
        if not conversation_id or not username or not isinstance(update, dict):
            return
        with self._lock:
            self._evict_expired_and_oldest_locked()
            key = self._key(username, conversation_id)
            ctx = self._contexts.get(key)
            if ctx is None:
                ctx = ConversationContext()
                self._contexts[key] = ctx

            customer = update.get("active_customer")
            if isinstance(customer, dict) and customer.get("canonical_customer_id") and customer.get("customer_name"):
                ctx.active_customer = ActiveCustomer(
                    customer_name=str(customer["customer_name"]),
                    canonical_customer_id=str(customer["canonical_customer_id"]),
                    confidence=str(customer.get("confidence") or "VERIFIED"),
                    source=str(customer.get("source") or ""),
                )

            document = update.get("active_document")
            if isinstance(document, dict) and document.get("document_type") and document.get("document_reference"):
                ctx.active_document = ActiveDocument(
                    document_type=str(document["document_type"]),
                    document_reference=str(document["document_reference"]),
                    customer_name=document.get("customer_name"),
                    canonical_customer_id=document.get("canonical_customer_id"),
                    confidence=str(document.get("confidence") or "VERIFIED"),
                    source=str(document.get("source") or ""),
                )

            view = update.get("active_view")
            if isinstance(view, str) and view:
                ctx.active_view = view

            action = update.get("last_action")
            if isinstance(action, dict):
                ctx.last_action = action

            tool_result = update.get("last_tool_result")
            if isinstance(tool_result, dict):
                ctx.last_tool_result = tool_result

            # Phase 92 — replaced WHOLESALE on a valid update, never
            # incrementally merged (see TaskProgress's own docstring for
            # why) — matches active_customer/active_document's own
            # "a new valid value replaces the old one outright" pattern
            # above. A malformed/invalid update (missing goal, a step
            # with a bad status) is silently ignored in full — this is
            # the SECOND, independent validation gate (defense in depth;
            # tool_record_task_progress in agent_core/llm/tools.py already
            # validates before ever reaching here) — never raises, never
            # partially applies a broken value.
            task_progress = update.get("task_progress")
            if isinstance(task_progress, dict) and task_progress.get("goal"):
                raw_steps = task_progress.get("steps")
                steps: list[TaskStep] = []
                if isinstance(raw_steps, list):
                    valid = True
                    for raw_step in raw_steps[:MAX_TASK_STEPS]:
                        if not isinstance(raw_step, dict):
                            valid = False
                            break
                        description = raw_step.get("description")
                        status = raw_step.get("status")
                        if not isinstance(description, str) or not description.strip() or status not in TASK_STEP_STATUSES:
                            valid = False
                            break
                        note = raw_step.get("note")
                        steps.append(TaskStep(
                            description=description.strip()[:MAX_TASK_TEXT_LENGTH],
                            status=status,
                            note=note.strip()[:MAX_TASK_TEXT_LENGTH] if isinstance(note, str) and note.strip() else None,
                        ))
                    if not valid:
                        steps = []
                        task_progress = None
                if task_progress is not None:
                    needs_clarification = task_progress.get("needs_clarification")
                    ctx.task_progress = TaskProgress(
                        goal=str(task_progress["goal"]).strip()[:MAX_TASK_TEXT_LENGTH],
                        steps=steps,
                        needs_clarification=(
                            str(needs_clarification).strip()[:MAX_TASK_TEXT_LENGTH]
                            if isinstance(needs_clarification, str) and needs_clarification.strip()
                            else None
                        ),
                    )

            ctx.touched_at = time.monotonic()

    def clear(self, username: str, conversation_id: str) -> None:
        """Test/debug convenience — not required by any production code
        path (a new conversation_id already starts clean by construction)."""
        with self._lock:
            self._contexts.pop(self._key(username, conversation_id), None)


_store: ConversationContextStore | None = None
_store_lock = threading.Lock()


def get_conversation_context_store() -> ConversationContextStore:
    global _store
    if _store is None:
        with _store_lock:
            if _store is None:
                _store = ConversationContextStore()
    return _store
