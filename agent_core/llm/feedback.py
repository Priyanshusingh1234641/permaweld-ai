"""Ask Business AI — operational user-acceptance feedback, Phase 46
Section 5; extended Phase 48 Sections 2/3/19.

A lightweight, append-only-by-default, persistent record of real user
feedback on individual AI chat interactions: question, tool(s) used,
grounded-answer status, a controlled quality category (Phase 48's 9-value
taxonomy — CORRECT is one of them, replacing Phase 46's narrower
accept/reject-only shape), an optional free-text explanation, and (Phase
48 Section 2) request_id/latency/tool-call-count/token metadata already
available on the client's own AiChatResult — nothing new is computed here,
these are just carried through from data the caller already has.

This is deliberately NOT the Learning/Evidence system
(agent_core.learning.*) — Phase 46 explicitly forbade feeding this into ML
training labels or altering Learning system semantics, and Phase 48
Section 1 reaffirms the same boundary explicitly: "The Phase 46
operational feedback store is NOT automatically the same thing as the
formal Learning Evidence system. Preserve that distinction unless there is
a proven reason to bridge them." No such reason exists yet, so none is
made here. It is a separate, simple, durable JSON store, following the
exact same load-lazily/rewrite-atomically convention every other
agent_core store already uses (customer_identity/store.py,
approval_store.py, action_store.py, etc.) — not a new persistence
mechanism.

DEFAULT_STORE_DIR is anchored to this file's own location rather than a
bare relative path — Phase 45/46/47 all found and fixed the exact
"Path('data') / ..." pattern silently breaking when the real app runs
with a different cwd; this store started out correct in Phase 46 and
stays that way.

Idempotency (Phase 48 Section 19): when a caller supplies request_id (the
real per-conversation-turn id agent_core.llm.client.ChatResult already
generates), record() UPSERTS by (request_id, username) — a browser retry
or a user changing their mind and re-submitting feedback for the exact
same answer updates the existing record rather than creating a duplicate.
Legacy/manual callers with no request_id (including every real record
written before this phase) keep the original random-id, always-append
behavior unchanged.

Phase 51 additions (Sections 10-12): `question_category` (derived once,
deterministically, from the real tools_used list —
classify_question_category() below), `canonical_customer_id`/
`customer_scope_status` (imported verbatim from
agent_core.learning.evidence_store's own CUSTOMER_SCOPED/GENERIC/
UNRESOLVED vocabulary — never a second, incompatible definition), and
`is_synthetic` (defaults False; only test/regression fixtures ever pass
True — see agent_core/llm/dataset.py, which excludes synthetic records
from real-evidence counts).
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Phase 51 Section 11 — imported, never redefined: guarantees
# customer_scope_status on an AI feedback record means EXACTLY the same
# thing as the identical field on a agent_core.learning.evidence_store
# LearningEvidenceRecord, so a future reader never has to reconcile two
# incompatible vocabularies for the same concept.
from agent_core.learning.evidence_store import CUSTOMER_SCOPED, GENERIC, UNRESOLVED, VALID_CUSTOMER_SCOPE_STATUSES

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "ai_feedback"
DEFAULT_STORE_FILE = "ai_chat_feedback.json"

# Phase 48 Section 3 — the controlled taxonomy. CORRECT is a real member
# (not merely implied by `accepted=True`) so a reviewer/summary can treat
# "why was this rated the way it was rated" uniformly across the positive
# and negative cases. Kept deliberately small (9 values, matching the
# phase's own suggested list exactly) — "do not create dozens of
# categories".
CORRECT = "CORRECT"
NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
INCORRECT_FACT = "INCORRECT_FACT"
WRONG_CUSTOMER = "WRONG_CUSTOMER"
MISSING_DATA = "MISSING_DATA"
WRONG_TOOL = "WRONG_TOOL"
UNHELPFUL_REASONING = "UNHELPFUL_REASONING"
SYSTEM_ERROR = "SYSTEM_ERROR"
OTHER = "OTHER"

# Phase 49 Section 15 — five additional categories specifically for
# multi-tool/cross-domain complex questions, added to (never replacing)
# Phase 48's original 9. A single-tool interaction never needs these; a
# multi-tool interaction can use them alongside the original 9 (e.g. a
# multi-tool answer that also happened to name the wrong customer is
# still WRONG_CUSTOMER, not a separate concept) — MULTI_TOOL_SUCCESS is
# the multi-tool-specific analogue of CORRECT, used only when a reviewer
# wants to specifically credit correct cross-domain synthesis rather than
# just "correct" in general.
MULTI_TOOL_SUCCESS = "MULTI_TOOL_SUCCESS"
MULTI_TOOL_MISSED_DATA = "MULTI_TOOL_MISSED_DATA"
MULTI_TOOL_WRONG_TOOL = "MULTI_TOOL_WRONG_TOOL"
CROSS_DOMAIN_IDENTITY_ERROR = "CROSS_DOMAIN_IDENTITY_ERROR"
UNSUPPORTED_INFERENCE = "UNSUPPORTED_INFERENCE"

VALID_ISSUE_CATEGORIES = frozenset(
    {
        CORRECT,
        NEEDS_CLARIFICATION,
        INCORRECT_FACT,
        WRONG_CUSTOMER,
        MISSING_DATA,
        WRONG_TOOL,
        UNHELPFUL_REASONING,
        SYSTEM_ERROR,
        OTHER,
        MULTI_TOOL_SUCCESS,
        MULTI_TOOL_MISSED_DATA,
        MULTI_TOOL_WRONG_TOOL,
        CROSS_DOMAIN_IDENTITY_ERROR,
        UNSUPPORTED_INFERENCE,
    }
)

_MAX_QUESTION_CHARS = 500
_MAX_EXPLANATION_CHARS = 1000
_MAX_ANSWER_CHARS = 4000  # MASTER TASK v3, Item 9 — generous cap; a real JARVIS answer can run long

# Phase 51 Section 10 — the 8 categories the phase asks to track coverage
# for. "quotations" is deliberately NOT separately detectable from tool
# signature alone: there is no dedicated quotation tool (Phase 42/45
# already established quotation data is embedded in get_customer_360's
# own response, not a separate tool call) — a question about quotations
# and a general customer question are indistinguishable from tools_used
# alone. Rather than guess from question text (which Section 10 does not
# ask for and this project's own "never guess" convention forbids),
# quotation questions are honestly folded into "customer_360" here; this
# limitation is disclosed in the Phase 51 report rather than papered over
# with a text-matching heuristic.
QUESTION_CATEGORY_CUSTOMER_360 = "customer_360"
QUESTION_CATEGORY_SALES = "sales"
QUESTION_CATEGORY_OUTSTANDING = "outstanding"
QUESTION_CATEGORY_STOCK = "stock"
QUESTION_CATEGORY_BUSINESS_INTELLIGENCE = "business_intelligence"
QUESTION_CATEGORY_RECOMMENDATIONS = "recommendations"
QUESTION_CATEGORY_TALLY = "tally"
QUESTION_CATEGORY_MULTI_TOOL = "multi_tool"
QUESTION_CATEGORY_NO_TOOL = "no_tool"

QUESTION_CATEGORIES = frozenset(
    {
        QUESTION_CATEGORY_CUSTOMER_360,
        QUESTION_CATEGORY_SALES,
        QUESTION_CATEGORY_OUTSTANDING,
        QUESTION_CATEGORY_STOCK,
        QUESTION_CATEGORY_BUSINESS_INTELLIGENCE,
        QUESTION_CATEGORY_RECOMMENDATIONS,
        QUESTION_CATEGORY_TALLY,
        QUESTION_CATEGORY_MULTI_TOOL,
        QUESTION_CATEGORY_NO_TOOL,
    }
)

_TOOL_TO_CATEGORY = {
    "get_customer_360": QUESTION_CATEGORY_CUSTOMER_360,
    "get_sales_intelligence": QUESTION_CATEGORY_SALES,
    "get_outstanding_intelligence": QUESTION_CATEGORY_OUTSTANDING,
    "get_inventory_intelligence": QUESTION_CATEGORY_STOCK,
    "get_business_intelligence": QUESTION_CATEGORY_BUSINESS_INTELLIGENCE,
    "get_recommendations": QUESTION_CATEGORY_RECOMMENDATIONS,
    "get_tally_intelligence": QUESTION_CATEGORY_TALLY,
}


def classify_question_category(tools_used: list[str]) -> str:
    """Deterministic, tool-signature-only classification — never inspects
    question text. More than one DISTINCT real tool name -> multi_tool
    (matches Phase 49's own multi-tool definition); exactly one distinct
    tool -> that tool's category; no tool at all -> no_tool (e.g. an
    `invalid_request`/`unavailable` turn that never reached a tool call)."""
    distinct = set(tools_used or [])
    if not distinct:
        return QUESTION_CATEGORY_NO_TOOL
    if len(distinct) > 1:
        return QUESTION_CATEGORY_MULTI_TOOL
    return _TOOL_TO_CATEGORY.get(next(iter(distinct)), QUESTION_CATEGORY_NO_TOOL)


def make_feedback_id(request_id: str, username: str) -> str:
    """Deterministic — the same (request_id, username) pair always
    resolves to the same feedback_id, which is exactly what makes
    record()'s upsert behavior possible."""
    raw = f"{request_id}|{username}"
    return "fb_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class FeedbackRecord:
    feedback_id: str
    created_at: str
    username: str
    role: str
    question: str
    tools_used: list[str]
    grounded_answer_status: str
    accepted: bool
    issue_category: str | None = None
    explanation: str | None = None
    # Phase 48 additions — all optional/additive so every pre-existing
    # record (written before this phase, with none of these fields on
    # disk) still loads correctly via from_dict's .get() defaults below.
    request_id: str | None = None
    updated_at: str | None = None
    latency_ms: float | None = None
    tool_call_count: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    # Phase 48 Section 8 — set only via record_insufficient_data_review();
    # None means "not reviewed for this specific question", never a
    # default verdict.
    insufficient_data_verdict: str | None = None
    # Phase 51 additions — all optional/additive, same backward-compat
    # guarantee as the Phase 48 fields above.
    #
    # Section 12 — REAL vs SYNTHETIC. Defaults to False (real) because
    # every record write site in this codebase (the live feedback
    # endpoint) is real user/operator activity; a caller must explicitly
    # pass True to mark a record synthetic (test fixtures, adversarial
    # regression cases — see agent_core/llm/dataset.py, which refuses to
    # count a synthetic record as real evidence).
    is_synthetic: bool = False
    # Section 11 — mirrors agent_core.learning.evidence_store's own
    # canonical_customer_id/customer_scope_status fields EXACTLY (same
    # semantics, same three customer_scope_status values, imported not
    # redefined — see CUSTOMER_SCOPE_STATUSES below). None/None means "no
    # safe single-customer attribution exists for this interaction" —
    # never fabricated, never guessed from question text.
    canonical_customer_id: str | None = None
    customer_scope_status: str | None = None
    # Section 10 — one of QUESTION_CATEGORIES below, derived once at
    # write time from the real tools_used list (see
    # classify_question_category()) — never guessed from question text,
    # never re-derived differently later.
    question_category: str | None = None
    # MASTER TASK v3, Item 9 (2026-11-10) — the 👍/👎 widget stores the
    # real answer text verbatim (never re-generated or summarized) so a
    # reviewer can actually read what was rated, and the real data-as-of
    # date when the chat turn's own tool result(s) carry one unambiguous
    # value. Both additive/optional, same backward-compat guarantee as
    # every other field in this dataclass — every pre-existing record on
    # disk has neither and loads correctly via from_dict's .get() default.
    # data_as_of is None, not fabricated, whenever the turn used no tool,
    # mixed tools with different as-of dates, or the UI simply has no
    # single date to report for this answer — never guessed.
    answer: str = ""
    data_as_of: str | None = None
    # Multi-person accounts — the real person who submitted this (a
    # shared login like "md" can be several people); optional/additive,
    # same backward-compat guarantee as every other field above.
    person_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FeedbackRecord":
        return cls(
            feedback_id=data["feedback_id"],
            created_at=data["created_at"],
            username=data["username"],
            role=data["role"],
            question=data["question"],
            tools_used=list(data.get("tools_used") or []),
            grounded_answer_status=data["grounded_answer_status"],
            accepted=bool(data["accepted"]),
            issue_category=data.get("issue_category"),
            explanation=data.get("explanation"),
            request_id=data.get("request_id"),
            updated_at=data.get("updated_at"),
            latency_ms=data.get("latency_ms"),
            tool_call_count=data.get("tool_call_count"),
            input_tokens=data.get("input_tokens"),
            output_tokens=data.get("output_tokens"),
            insufficient_data_verdict=data.get("insufficient_data_verdict"),
            is_synthetic=bool(data.get("is_synthetic", False)),
            canonical_customer_id=data.get("canonical_customer_id"),
            customer_scope_status=data.get("customer_scope_status"),
            question_category=data.get("question_category"),
            answer=data.get("answer") or "",
            data_as_of=data.get("data_as_of"),
            person_name=data.get("person_name"),
        )


# Phase 48 Section 8 — the three-way differentiation the phase asks for.
CORRECTLY_REPORTED = "CORRECTLY_REPORTED"
INCORRECTLY_CLAIMED_UNAVAILABLE = "INCORRECTLY_CLAIMED_UNAVAILABLE"
FABRICATED_DESPITE_MISSING = "FABRICATED_DESPITE_MISSING"
VALID_INSUFFICIENT_DATA_VERDICTS = frozenset(
    {CORRECTLY_REPORTED, INCORRECTLY_CLAIMED_UNAVAILABLE, FABRICATED_DESPITE_MISSING}
)


class AiFeedbackStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: list[FeedbackRecord] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._records is not None:
            return
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = [FeedbackRecord.from_dict(r) for r in raw]
            except (json.JSONDecodeError, OSError, KeyError):
                self._records = []
        else:
            self._records = []

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump([r.to_dict() for r in self._records], f, indent=2, ensure_ascii=False)

    def record(
        self,
        username: str,
        role: str,
        question: str,
        tools_used: list[str],
        grounded_answer_status: str,
        accepted: bool,
        issue_category: str | None = None,
        explanation: str | None = None,
        request_id: str | None = None,
        latency_ms: float | None = None,
        tool_call_count: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        canonical_customer_id: str | None = None,
        customer_scope_status: str | None = None,
        is_synthetic: bool = False,
        answer: str = "",
        data_as_of: str | None = None,
        person_name: str | None = None,
    ) -> FeedbackRecord:
        normalized_category = issue_category if issue_category in VALID_ISSUE_CATEGORIES else ("OTHER" if issue_category else None)
        if customer_scope_status is not None and customer_scope_status not in VALID_CUSTOMER_SCOPE_STATUSES:
            raise ValueError(f"Invalid customer_scope_status: {customer_scope_status!r}")
        if customer_scope_status == CUSTOMER_SCOPED and not canonical_customer_id:
            raise ValueError("CUSTOMER_SCOPED requires a non-empty canonical_customer_id")
        if customer_scope_status in (GENERIC, UNRESOLVED, None) and canonical_customer_id:
            raise ValueError(f"canonical_customer_id must be omitted when customer_scope_status is {customer_scope_status!r}")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._load()

            if request_id:
                feedback_id = make_feedback_id(request_id, username)
                existing_idx = next((i for i, r in enumerate(self._records) if r.feedback_id == feedback_id), None)
            else:
                feedback_id = f"fb_{uuid.uuid4().hex[:16]}"
                existing_idx = None

            entry = FeedbackRecord(
                feedback_id=feedback_id,
                created_at=self._records[existing_idx].created_at if existing_idx is not None else now,
                username=username,
                role=role,
                question=(question or "")[:_MAX_QUESTION_CHARS],
                tools_used=list(tools_used or []),
                grounded_answer_status=grounded_answer_status,
                accepted=bool(accepted),
                issue_category=normalized_category,
                explanation=((explanation or "")[:_MAX_EXPLANATION_CHARS]) or None,
                request_id=request_id,
                updated_at=now if existing_idx is not None else None,
                latency_ms=latency_ms,
                tool_call_count=tool_call_count,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                insufficient_data_verdict=self._records[existing_idx].insufficient_data_verdict if existing_idx is not None else None,
                is_synthetic=bool(is_synthetic),
                canonical_customer_id=canonical_customer_id,
                customer_scope_status=customer_scope_status,
                question_category=classify_question_category(tools_used),
                answer=(answer or "")[:_MAX_ANSWER_CHARS],
                data_as_of=data_as_of,
                person_name=person_name,
            )

            if existing_idx is not None:
                self._records[existing_idx] = entry
            else:
                self._records.append(entry)
            self._persist()
            return entry

    def record_insufficient_data_review(self, feedback_id: str, verdict: str, reviewer_username: str, reviewer_role: str) -> FeedbackRecord:
        """Phase 48 Section 8 — a human (MD) reviewer's judgment on whether
        an "insufficient data" answer was genuinely correct, an incorrect
        overclaim of unavailability, or (worst case) the answer actually
        fabricated content despite missing data. Never auto-computed —
        requires a real MD review, same authorization gate every other
        production-facing judgment in this codebase uses."""
        from agent_core.approval.approval_rules import APPROVER_ROLES

        if reviewer_role not in APPROVER_ROLES:
            raise PermissionError(f"role {reviewer_role!r} is not authorized to record an insufficient-data review")
        if verdict not in VALID_INSUFFICIENT_DATA_VERDICTS:
            raise ValueError(f"Invalid insufficient_data_verdict: {verdict!r}")
        with self._lock:
            self._load()
            record = next((r for r in self._records if r.feedback_id == feedback_id), None)
            if record is None:
                raise KeyError(f"Unknown feedback_id: {feedback_id}")
            record.insufficient_data_verdict = verdict
            record.updated_at = datetime.now(timezone.utc).isoformat()
            self._persist()
            return record

    def list_all(self) -> list[FeedbackRecord]:
        with self._lock:
            self._load()
            return list(self._records)

    def list_recent(self, limit: int = 50) -> list[FeedbackRecord]:
        """MASTER TASK v3, Item 9 (2026-11-10) — the MD-only review list's
        own backing call. Deliberately DOES return raw question/answer/
        explanation text (unlike summary() above, which never returns
        bulk raw text) — this is a new, explicitly-requested capability,
        not an accidental reuse of that boundary. Newest first, capped at
        `limit` (never unbounded)."""
        with self._lock:
            self._load()
            return list(reversed(self._records))[:limit]

    def summary(self) -> dict[str, Any]:
        """Aggregate counts only — never returns raw question text or
        explanations in bulk (matches the same aggregate-only convention
        agent_core.llm.telemetry already uses for AI chat operational
        data)."""
        with self._lock:
            self._load()
            total = len(self._records)
            accepted = sum(1 for r in self._records if r.accepted)
            by_category: dict[str, int] = {}
            for r in self._records:
                if not r.accepted and r.issue_category:
                    by_category[r.issue_category] = by_category.get(r.issue_category, 0) + 1
            return {
                "total_feedback": total,
                "accepted": accepted,
                "needs_correction": total - accepted,
                "needs_correction_by_category": by_category,
            }

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only, matching
        every other agent_core store's own test convention."""
        self._records = None


_STORE: AiFeedbackStore | None = None


def get_ai_feedback_store() -> AiFeedbackStore:
    global _STORE
    if _STORE is None:
        _STORE = AiFeedbackStore()
    return _STORE
