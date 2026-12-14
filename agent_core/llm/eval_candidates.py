"""Eval candidates from real thumbs-down feedback — PermaBot upgrade,
Phase 1 (2026-12-14).

Owner requirement: "👍/👎 feedback per answer (stored; wrong answers
become eval candidates for my review)."

WHAT WAS ALREADY THERE, AND WHAT WAS MISSING. The 👍/👎 widget, the
`AiFeedbackStore` behind it and the md-only review list all exist (MASTER
TASK v3 Item 9, 2026-11-10). What did NOT exist is the second half of the
sentence: a thumbs-down went into the feedback store and stopped there.
`agent_core.llm.quality.generate_improvement_candidates()` is the closest
existing thing and it is a different object — it aggregates feedback into
*category-level prompt-improvement suggestions* ("3 interaction(s)
reported as INCORRECT_FACT"), which is not a question anyone can add to
the golden eval. The golden eval is per-QUESTION, and nothing turned a
specific wrong answer into a specific candidate question.

This module is that missing step, and only that step.

WHY IT DOES NOT WRITE questions.yaml ITSELF. A golden-eval case is not
just a question: it needs `sql` (the canonical query) and `check` (an
independent recomputation over the raw tables), and the whole value of
the suite is that those two are written deliberately and disagree when
something is wrong. Generating them automatically from a complaint would
produce cases that pass by construction — the exact tautology
reference/CUSTOMER_IDENTITY_MAPPING_FIX.md mutation-tested against. So a
candidate here is a REVIEW ITEM: the real question, the real answer that
was rated wrong, what the rater said was wrong with it, and the tools and
as-of date of that turn. The owner reads it and decides whether it earns
a case — and `to_yaml_stub()` writes the skeleton with `sql` and `check`
left as explicit TODOs, so the figures are never fabricated.

The candidate store is therefore advisory and additive. Nothing in this
module edits the eval suite, the prompt, any tool, or any business
record, and nothing calls a model.

Lifecycle, deliberately the smallest one that works:

    PENDING_REVIEW -> ACCEPTED   (the owner wants a case for this)
                   -> DISMISSED  (not a real accuracy problem)

`ACCEPTED` records the owner's decision. It does NOT add anything to
questions.yaml — a human writes the `sql`/`check` for an accepted
candidate, exactly as `improvement_candidates.py`'s own DEPLOYED state
records a decision rather than performing an edit.
"""
from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Same anchored-to-this-file convention every other agent_core store uses
# — a bare relative Path("data") silently breaks when the real app runs
# with a different cwd (found and fixed three times in Phases 45-47).
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "ai_eval_candidates"
DEFAULT_STORE_FILE = "candidates.json"

PENDING_REVIEW = "PENDING_REVIEW"
ACCEPTED = "ACCEPTED"
DISMISSED = "DISMISSED"

VALID_STATUSES = frozenset({PENDING_REVIEW, ACCEPTED, DISMISSED})
_TERMINAL = frozenset({ACCEPTED, DISMISSED})

# Only the roles that may approve anything else in this codebase may
# resolve a candidate. Imported rather than redefined so there is one
# definition of "who approves" (same stance improvement_candidates.py
# takes on APPROVER_ROLES).
def _approver_roles() -> frozenset[str]:
    try:
        from agent_core.approval.approval_rules import APPROVER_ROLES

        return frozenset(APPROVER_ROLES)
    except Exception:  # noqa: BLE001 — a missing module must not silently widen access
        return frozenset({"md"})


# A thumbs-down whose category is one of these is not an accuracy problem
# with the ANSWER, so it never becomes an eval candidate: the eval suite
# can only ever pin "this question should produce this number", and
# neither a system error nor a request for clarification is that.
NON_ACCURACY_CATEGORIES = frozenset({"SYSTEM_ERROR", "NEEDS_CLARIFICATION"})


def make_candidate_id(question: str, request_id: str | None) -> str:
    """Deterministic, so the same rated turn never produces two
    candidates — a browser retry or a rater changing 👎 reason upserts.
    Falls back to the question text alone for a legacy record with no
    request_id, which is the best available stable key for it."""
    basis = f"{request_id or ''}|{question.strip().lower()}"
    return "evalc_" + hashlib.sha256(basis.encode("utf-8")).hexdigest()[:16]


@dataclass
class EvalCandidate:
    candidate_id: str
    created_at: str
    status: str
    # The real turn, verbatim — never re-generated, never summarized, so
    # the owner reviews what was actually said and rated.
    question: str
    answer: str
    language: str
    issue_category: str | None
    explanation: str | None
    tools_used: list[str]
    data_as_of: str | None
    # Who rated it. role/username are the shared-login account;
    # person_name is the real person when the UI knew one.
    reported_by: str
    reported_by_role: str
    person_name: str | None = None
    request_id: str | None = None
    updated_at: str | None = None
    resolved_by: str | None = None
    resolution_note: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvalCandidate":
        return cls(
            candidate_id=data["candidate_id"],
            created_at=data["created_at"],
            status=data.get("status", PENDING_REVIEW),
            question=data.get("question", ""),
            answer=data.get("answer", ""),
            language=data.get("language", "en"),
            issue_category=data.get("issue_category"),
            explanation=data.get("explanation"),
            tools_used=list(data.get("tools_used") or []),
            data_as_of=data.get("data_as_of"),
            reported_by=data.get("reported_by", ""),
            reported_by_role=data.get("reported_by_role", ""),
            person_name=data.get("person_name"),
            request_id=data.get("request_id"),
            updated_at=data.get("updated_at"),
            resolved_by=data.get("resolved_by"),
            resolution_note=data.get("resolution_note"),
            history=list(data.get("history") or []),
        )

    def to_yaml_stub(self) -> str:
        """The skeleton of a golden-eval case for this candidate, with
        `sql` and `check` left as explicit TODOs.

        Deliberately NOT a runnable case. See the module docstring: a
        generated `sql`/`check` pair would agree with itself by
        construction and pin nothing. The owner fills both in.
        """
        safe_question = self.question.replace('"', '\\"')
        lines = [
            f"  # From real {self.issue_category or 'thumbs-down'} feedback on {self.created_at[:10]}",
            f"  # Answer that was rated wrong is in data/ai_eval_candidates/candidates.json ({self.candidate_id}).",
        ]
        if self.explanation:
            lines.append(f"  # Rater said: {self.explanation.strip()[:200]}")
        lines += [
            f"  - id: {self.candidate_id}",
            f"    language: {self.language}",
            f'    question: "{safe_question}"',
            "    sql: TODO            # the canonical query that answers this",
            "    check: TODO         # independent recomputation over the RAW tables",
        ]
        return "\n".join(lines)


def should_become_candidate(accepted: bool, issue_category: str | None) -> bool:
    """A 👎 becomes an eval candidate only when it is a complaint about
    the ANSWER being wrong. A 👍 never does, and neither does a
    SYSTEM_ERROR or NEEDS_CLARIFICATION — see NON_ACCURACY_CATEGORIES."""
    if accepted:
        return False
    if issue_category in NON_ACCURACY_CATEGORIES:
        return False
    return True


class EvalCandidateStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._lock = threading.Lock()
        self._records: list[EvalCandidate] | None = None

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
                self._records = [EvalCandidate.from_dict(r) for r in raw]
            except (json.JSONDecodeError, OSError, KeyError):
                self._records = []
        else:
            self._records = []

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        with open(self._path, "w", encoding="utf-8") as f:
            json.dump([r.to_dict() for r in self._records], f, indent=2, ensure_ascii=False)

    def register_from_feedback(
        self,
        question: str,
        answer: str,
        issue_category: str | None,
        explanation: str | None,
        tools_used: list[str],
        reported_by: str,
        reported_by_role: str,
        language: str = "en",
        data_as_of: str | None = None,
        request_id: str | None = None,
        person_name: str | None = None,
    ) -> EvalCandidate | None:
        """Idempotent by candidate_id. Returns the candidate, or None when
        there is no question text to pin (nothing useful can be reviewed).

        An existing candidate is UPDATED with the latest complaint rather
        than duplicated — but one the owner has already resolved is left
        exactly as it is, so a later re-rating cannot silently reopen a
        decision that was already made.
        """
        if not (question or "").strip():
            return None
        candidate_id = make_candidate_id(question, request_id)
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._load()
            existing = next((r for r in self._records if r.candidate_id == candidate_id), None)
            if existing is not None:
                if existing.status in _TERMINAL:
                    return existing
                existing.answer = answer or existing.answer
                existing.issue_category = issue_category or existing.issue_category
                existing.explanation = explanation or existing.explanation
                existing.tools_used = list(tools_used or existing.tools_used)
                existing.data_as_of = data_as_of or existing.data_as_of
                existing.updated_at = now
                existing.history.append({"event": "resubmitted", "timestamp": now, "issue_category": issue_category})
                self._persist()
                return existing
            record = EvalCandidate(
                candidate_id=candidate_id,
                created_at=now,
                status=PENDING_REVIEW,
                question=question,
                answer=answer or "",
                language=language if language in ("en", "hi", "hinglish") else "en",
                issue_category=issue_category,
                explanation=explanation,
                tools_used=list(tools_used or []),
                data_as_of=data_as_of,
                reported_by=reported_by,
                reported_by_role=reported_by_role,
                person_name=person_name,
                request_id=request_id,
                history=[{"event": "created", "timestamp": now, "issue_category": issue_category}],
            )
            self._records.append(record)
            self._persist()
            return record

    def resolve(self, candidate_id: str, status: str, resolved_by: str, role: str, note: str | None = None) -> EvalCandidate:
        """Owner decision. Raises PermissionError for a non-approver role
        — the gate is here in the store, not only at the HTTP layer, so
        there is no unguarded path to a resolution."""
        if role not in _approver_roles():
            raise PermissionError(f"Role '{role}' may not resolve an eval candidate.")
        if status not in (ACCEPTED, DISMISSED):
            raise ValueError(f"Invalid resolution status: {status!r}")
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._load()
            record = next((r for r in self._records if r.candidate_id == candidate_id), None)
            if record is None:
                raise KeyError(f"No eval candidate {candidate_id!r}")
            if record.status in _TERMINAL:
                raise ValueError(f"Candidate {candidate_id!r} is already {record.status}")
            record.status = status
            record.resolved_by = resolved_by
            record.resolution_note = note
            record.updated_at = now
            record.history.append({"event": status.lower(), "timestamp": now, "by": resolved_by, "note": note})
            self._persist()
            return record

    def list_candidates(self, status: str | None = None, limit: int = 100) -> list[EvalCandidate]:
        with self._lock:
            self._load()
            records = list(self._records)
        if status is not None:
            if status not in VALID_STATUSES:
                raise ValueError(f"Invalid status filter: {status!r}")
            records = [r for r in records if r.status == status]
        records.sort(key=lambda r: r.created_at, reverse=True)
        return records[: max(1, limit)]

    def pending_count(self) -> int:
        return len(self.list_candidates(status=PENDING_REVIEW, limit=10_000))


_store: EvalCandidateStore | None = None


def get_eval_candidate_store() -> EvalCandidateStore:
    global _store
    if _store is None:
        _store = EvalCandidateStore()
    return _store
