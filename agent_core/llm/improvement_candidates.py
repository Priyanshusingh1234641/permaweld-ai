"""AI Improvement Candidate Registry — Phase 48 Sections 11-13, extended
Phase 51 Sections 13, 16-17.

Persisted storage for deterministic improvement candidates
(agent_core.llm.quality.generate_improvement_candidates()'s output) and
their human-approval lifecycle. Reuses the exact append-only-registration/
explicit-separate-transition pattern agent_core/learning/model_registry.py
already established for model versions, and the exact same MD-only
authorization gate (agent_core.approval.approval_rules.APPROVER_ROLES) —
not a new permission concept.

Lifecycle (Section 13): IDENTIFIED -> UNDER_REVIEW -> TESTED -> APPROVED
-> DEPLOYED, or REJECTED from any non-terminal state. "DEPLOYED" here
records a human's decision that a change was made — it is NEVER a trigger
for this module (or anything it calls) to actually edit a prompt, tool
description, or model configuration. No code path in this file writes to
agent_core/llm/system_prompt.py, tools.py, or config.py. A human makes
that edit themselves, separately, exactly like every other
production-facing change in this codebase.

Phase 51 Section 17 — versioning, the "smallest compatible mechanism"
the phase asks for: rather than building a second model-registry-style
store, DEPLOYED transitions optionally carry a `version_info` payload
(version_id, previous_version, change_reason, evaluation_results) that is
stored directly on the candidate record itself, alongside its own
already-existing append-only history. Rollback is "re-deploy the
previous_version's own change" — a human decision recorded the same way,
not an automated code path.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "ai_improvement_candidates"
DEFAULT_STORE_FILE = "candidates.json"

IDENTIFIED = "IDENTIFIED"
UNDER_REVIEW = "UNDER_REVIEW"
TESTED = "TESTED"
APPROVED = "APPROVED"
DEPLOYED = "DEPLOYED"
REJECTED = "REJECTED"

_VALID_STATUSES = frozenset({IDENTIFIED, UNDER_REVIEW, TESTED, APPROVED, DEPLOYED, REJECTED})

# Explicit allowed-transition graph — nothing may skip a stage (e.g.
# IDENTIFIED -> APPROVED directly is refused) except moving to REJECTED,
# which is reachable from any non-terminal state (a human may reject at
# any point in the review). REJECTED is terminal.
#
# DEPLOYED -> DEPLOYED (Phase 51 Section 17): a self-transition, always
# requiring a fresh version_info — this is how BOTH "deploy the next
# approved change on top of this one" and "roll back to a previous
# version" are represented: a rollback is simply a new deployment whose
# version_id happens to match an earlier one, with change_reason stating
# it is a rollback. The full deployment history (every version_id ever
# deployed, by whom, when) stays in candidate.history, append-only, so
# "what was deployed before this" is always answerable — "ensure rollback
# is possible" per Section 17, without a second store.
_ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    IDENTIFIED: frozenset({UNDER_REVIEW, REJECTED}),
    UNDER_REVIEW: frozenset({TESTED, REJECTED}),
    TESTED: frozenset({APPROVED, REJECTED}),
    APPROVED: frozenset({DEPLOYED, REJECTED}),
    DEPLOYED: frozenset({DEPLOYED}),
    REJECTED: frozenset(),
}


# Phase 51 Section 16 — the closed set of candidate types. Anything a
# human could approve that changes AI *behavior* without touching the
# model provider or model itself (explicitly forbidden — Section 16:
# "Do not change the model provider or model automatically", and no code
# path here does so even manually).
CANDIDATE_TYPE_PROMPT = "PROMPT"
CANDIDATE_TYPE_TOOL_DESCRIPTION = "TOOL_DESCRIPTION"
CANDIDATE_TYPE_TOOL_SELECTION_POLICY = "TOOL_SELECTION_POLICY"
CANDIDATE_TYPE_RESPONSE_POLICY = "RESPONSE_POLICY"
CANDIDATE_TYPE_DATA_PRESENTATION = "DATA_PRESENTATION"
CANDIDATE_TYPE_GUARDRAIL = "GUARDRAIL"

VALID_CANDIDATE_TYPES = frozenset(
    {
        CANDIDATE_TYPE_PROMPT,
        CANDIDATE_TYPE_TOOL_DESCRIPTION,
        CANDIDATE_TYPE_TOOL_SELECTION_POLICY,
        CANDIDATE_TYPE_RESPONSE_POLICY,
        CANDIDATE_TYPE_DATA_PRESENTATION,
        CANDIDATE_TYPE_GUARDRAIL,
    }
)


class UnauthorizedCandidateTransitionError(Exception):
    pass


class InvalidCandidateTransitionError(Exception):
    pass


class InvalidVersionInfoError(Exception):
    pass


def make_candidate_id(affected_category: str, affected_tool_area: str | None) -> str:
    """Deterministic — the same (category, tool area) pair always resolves
    to the same candidate_id, so re-running candidate generation over a
    growing evidence base updates the existing candidate's evidence_count
    rather than creating a duplicate for the same underlying issue."""
    raw = f"{affected_category}|{affected_tool_area or ''}"
    return "cand_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass
class ImprovementCandidate:
    candidate_id: str
    issue: str
    evidence_count: int
    affected_category: str
    affected_tool_area: str | None
    severity: str
    confidence: str
    recommended_change: str
    status: str = IDENTIFIED
    created_at: str = ""
    updated_at: str = ""
    history: list[dict[str, Any]] = field(default_factory=list)
    before_after_test: dict[str, Any] | None = None
    # Phase 51 Section 13 — the richer evidence fields the phase asks
    # every candidate to carry. All optional/additive so every one of
    # Phase 48's 3 real pre-existing candidates still loads correctly
    # (None/0 defaults, never fabricated).
    real_evidence_count: int = 0
    synthetic_evidence_count: int = 0
    affected_query_type: str | None = None
    likely_root_cause: str | None = None
    proposed_change: str | None = None
    expected_benefit: str | None = None
    risk: str | None = None
    test_plan: str | None = None
    # Section 16 — one of VALID_CANDIDATE_TYPES; None means "not yet
    # classified" (e.g. a candidate carried over from Phase 48 before
    # this field existed) rather than a guessed default.
    candidate_type: str | None = None
    # Section 17 — set only on a real transition to DEPLOYED that
    # supplies version_info (see deploy_version_info validation in
    # transition()); None for every non-deployed candidate.
    deployment_version: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ImprovementCandidate":
        return cls(
            candidate_id=data["candidate_id"],
            issue=data["issue"],
            evidence_count=int(data["evidence_count"]),
            affected_category=data["affected_category"],
            affected_tool_area=data.get("affected_tool_area"),
            severity=data["severity"],
            confidence=data["confidence"],
            recommended_change=data["recommended_change"],
            status=data.get("status", IDENTIFIED),
            created_at=data.get("created_at", ""),
            updated_at=data.get("updated_at", ""),
            history=list(data.get("history") or []),
            before_after_test=data.get("before_after_test"),
            real_evidence_count=int(data.get("real_evidence_count") or 0),
            synthetic_evidence_count=int(data.get("synthetic_evidence_count") or 0),
            affected_query_type=data.get("affected_query_type"),
            likely_root_cause=data.get("likely_root_cause"),
            proposed_change=data.get("proposed_change"),
            expected_benefit=data.get("expected_benefit"),
            risk=data.get("risk"),
            test_plan=data.get("test_plan"),
            candidate_type=data.get("candidate_type"),
            deployment_version=data.get("deployment_version"),
        )


class ImprovementCandidateStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, ImprovementCandidate] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, ImprovementCandidate]:
        if self._records is not None:
            return self._records
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._records = {k: ImprovementCandidate.from_dict(v) for k, v in raw.items()}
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

    def upsert_identified(self, candidate_data: dict[str, Any]) -> ImprovementCandidate:
        """Register a freshly-generated candidate (from
        agent_core.llm.quality.generate_improvement_candidates()) as
        IDENTIFIED. If a candidate for the same underlying issue already
        exists, its evidence_count/issue/severity/confidence are
        refreshed in place (real evidence grew or shrank) WITHOUT
        resetting its review status — a candidate already UNDER_REVIEW
        stays UNDER_REVIEW even as more evidence accumulates."""
        records = self._load()
        candidate_id = make_candidate_id(candidate_data["affected_category"], candidate_data.get("affected_tool_area"))
        now = datetime.now(timezone.utc).isoformat()
        existing = records.get(candidate_id)
        if existing is not None:
            existing.issue = candidate_data["issue"]
            existing.evidence_count = candidate_data["evidence_count"]
            existing.severity = candidate_data["severity"]
            existing.confidence = candidate_data["confidence"]
            existing.recommended_change = candidate_data["recommended_change"]
            existing.real_evidence_count = candidate_data.get("real_evidence_count", existing.real_evidence_count)
            existing.synthetic_evidence_count = candidate_data.get("synthetic_evidence_count", existing.synthetic_evidence_count)
            existing.affected_query_type = candidate_data.get("affected_query_type", existing.affected_query_type)
            existing.likely_root_cause = candidate_data.get("likely_root_cause", existing.likely_root_cause)
            existing.proposed_change = candidate_data.get("proposed_change", existing.proposed_change)
            existing.expected_benefit = candidate_data.get("expected_benefit", existing.expected_benefit)
            existing.risk = candidate_data.get("risk", existing.risk)
            existing.test_plan = candidate_data.get("test_plan", existing.test_plan)
            existing.candidate_type = candidate_data.get("candidate_type", existing.candidate_type)
            existing.updated_at = now
            self._persist()
            return existing
        candidate_type = candidate_data.get("candidate_type")
        if candidate_type is not None and candidate_type not in VALID_CANDIDATE_TYPES:
            raise ValueError(f"Invalid candidate_type: {candidate_type!r}")
        candidate = ImprovementCandidate(
            candidate_id=candidate_id,
            issue=candidate_data["issue"],
            evidence_count=candidate_data["evidence_count"],
            affected_category=candidate_data["affected_category"],
            affected_tool_area=candidate_data.get("affected_tool_area"),
            severity=candidate_data["severity"],
            confidence=candidate_data["confidence"],
            recommended_change=candidate_data["recommended_change"],
            status=IDENTIFIED,
            created_at=now,
            updated_at=now,
            history=[{"status": IDENTIFIED, "username": "system:quality_pipeline", "role": "system", "timestamp": now}],
            real_evidence_count=candidate_data.get("real_evidence_count", 0),
            synthetic_evidence_count=candidate_data.get("synthetic_evidence_count", 0),
            affected_query_type=candidate_data.get("affected_query_type"),
            likely_root_cause=candidate_data.get("likely_root_cause"),
            proposed_change=candidate_data.get("proposed_change"),
            expected_benefit=candidate_data.get("expected_benefit"),
            risk=candidate_data.get("risk"),
            test_plan=candidate_data.get("test_plan"),
            candidate_type=candidate_type,
        )
        records[candidate_id] = candidate
        self._persist()
        return candidate

    def get(self, candidate_id: str) -> ImprovementCandidate | None:
        return self._load().get(candidate_id)

    def list_all(self) -> list[ImprovementCandidate]:
        return list(self._load().values())

    def transition(
        self,
        candidate_id: str,
        new_status: str,
        username: str,
        role: str,
        version_info: dict[str, Any] | None = None,
    ) -> ImprovementCandidate:
        """Section 13 — the ONLY way a candidate's status ever changes.
        Any production-facing change requires this to reach APPROVED (and
        a separate human action to reach DEPLOYED) — MD-only, same gate
        model_registry.py's activate() already uses.

        Phase 51 Section 17 — moving to DEPLOYED requires `version_info`
        with version_id/previous_version/change_reason/evaluation_results
        (evaluation_results may be an empty dict but must be present —
        "deployed with no evaluation on record" is exactly the gap
        Section 14 exists to prevent). Stored on the candidate as
        `deployment_version`, alongside the existing history entry — no
        second store, no new registry (Section 17: "use the smallest
        compatible versioning mechanism")."""
        from agent_core.approval.approval_rules import APPROVER_ROLES

        if role not in APPROVER_ROLES:
            raise UnauthorizedCandidateTransitionError(f"role {role!r} does not have operational authority to change an improvement candidate's status")
        if new_status not in _VALID_STATUSES:
            raise ValueError(f"Invalid status: {new_status!r}")
        records = self._load()
        candidate = records.get(candidate_id)
        if candidate is None:
            raise KeyError(f"Unknown candidate_id: {candidate_id}")
        allowed = _ALLOWED_TRANSITIONS.get(candidate.status, frozenset())
        if new_status not in allowed:
            raise InvalidCandidateTransitionError(f"cannot move candidate from {candidate.status!r} to {new_status!r} (allowed: {sorted(allowed) or 'none — terminal state'})")

        if new_status == DEPLOYED:
            if not version_info:
                raise InvalidVersionInfoError("moving a candidate to DEPLOYED requires version_info (version_id, previous_version, change_reason, evaluation_results)")
            missing = [k for k in ("version_id", "previous_version", "change_reason", "evaluation_results") if k not in version_info]
            if missing:
                raise InvalidVersionInfoError(f"version_info is missing required field(s): {missing}")

        now = datetime.now(timezone.utc).isoformat()
        candidate.status = new_status
        candidate.updated_at = now
        history_entry = {"status": new_status, "username": username, "role": role, "timestamp": now}
        if new_status == DEPLOYED:
            candidate.deployment_version = {
                **version_info,
                "approving_actor": username,
                "approving_role": role,
                "deployment_timestamp": now,
            }
            history_entry["version_id"] = version_info["version_id"]
        candidate.history.append(history_entry)
        self._persist()
        return candidate

    def attach_before_after_test(
        self,
        candidate_id: str,
        test_question: str,
        before_behavior: str,
        after_behavior: str,
        evaluator_username: str,
        evaluator_role: str,
        verdict: str,
        synthetic: bool,
    ) -> ImprovementCandidate:
        """Section 12 — attaches ONE before/after test record to a
        candidate. Does not itself run anything against a real model —
        this is the durable record of a test a human (or a separate,
        explicitly-invoked evaluation script) already performed. `synthetic`
        MUST be set honestly (Section 16: "For any synthetic evaluation,
        clearly mark it SYNTHETIC")."""
        from agent_core.approval.approval_rules import APPROVER_ROLES

        if evaluator_role not in APPROVER_ROLES:
            raise UnauthorizedCandidateTransitionError(f"role {evaluator_role!r} is not authorized to attach a candidate evaluation")
        records = self._load()
        candidate = records.get(candidate_id)
        if candidate is None:
            raise KeyError(f"Unknown candidate_id: {candidate_id}")
        candidate.before_after_test = {
            "test_question": test_question,
            "before_behavior": before_behavior,
            "after_behavior": after_behavior,
            "evaluator_username": evaluator_username,
            "evaluator_role": evaluator_role,
            "verdict": verdict,
            "synthetic": bool(synthetic),
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        candidate.updated_at = candidate.before_after_test["recorded_at"]
        self._persist()
        return candidate

    def reset(self) -> None:
        self._records = None


_STORE: ImprovementCandidateStore | None = None


def get_improvement_candidate_store() -> ImprovementCandidateStore:
    global _STORE
    if _STORE is None:
        _STORE = ImprovementCandidateStore()
    return _STORE
