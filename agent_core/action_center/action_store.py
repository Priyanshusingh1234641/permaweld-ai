"""ActionRecord persistence — Phase 39.

Durable proposal ledger for agent_core.action_center.service. Reuses the
EXACT lazy-`_load()` / atomic-`_persist()` JSON-file convention already
used by agent_core.customer_identity.store, agent_core.operations.
kill_switch, and (this same phase) agent_core.approval.approval_store — see
that module's docstring for why this, not a new SQLite/Prisma database, is
this codebase's real "existing application database" for agent_core state.

Duplicate prevention (Phase 38 Section L): the primary key is `action_id`,
already a deterministic hash of (action_type, source_insight_id) — see
agent_core/action_center/service.py::_stable_action_id(). `upsert_proposal`
is therefore a true upsert: the SAME logical proposal, regenerated on every
GET /action-center from fresh Business Intelligence, always resolves to the
SAME row. A second call never creates a second record.

Immutability once decided: once a record's status leaves PROPOSED/
REVIEW_ONLY (i.e. a human approved/rejected it, or it executed/failed), a
later regeneration of the same source insight must NEVER silently rewrite
its canonical_customer_id, title, or reason — see `upsert_proposal`'s
"already decided" branch. This is the same "approval context is immutable"
philosophy agent_core.approval.approval_models.ApprovalContext already
enforces, applied to the identity-safety-relevant fields on this record
(canonical_customer_id in particular — Phase 38/39 Section Q: never
re-resolve or fuzzy-match a customer on reload).
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Phase 73A — same class of bug already fixed elsewhere (see
# agent_core/alerts/alert_acknowledgement_store.py). The real action_
# center_records.json was found at the fastapi_service-cwd-resolved
# location only; it was copied — never moved — to the repo-root
# canonical location and verified byte-identical before this fix was
# applied. See PHASE73A_DATA_INTEGRITY_REPORT.md /
# PHASE73A_RECONCILIATION_PROPOSAL.md for the full migration record.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "agent_reports"
DEFAULT_STORE_FILE = "action_center_records.json"
MAX_RECORDS_KEPT = 2000

# A record is still "open" — not yet decided — while in one of these
# statuses. Only an open record's cosmetic/identity fields are refreshed on
# a repeat proposal; a decided one (APPROVED/REJECTED/EXECUTED/FAILED/
# CANCELLED) is otherwise frozen.
_OPEN_STATUSES = frozenset({"PROPOSED", "REVIEW_ONLY", "PENDING_APPROVAL"})

_PROPOSAL_FIELDS = (
    "action_type", "title", "reason", "source_insight_id", "source_issue_key", "source_recommendation_id",
    "source_recommendation_reference", "source_modules", "canonical_customer_id",
    "customer_display_name", "required_role", "risk_level", "data_quality",
    "approval_required", "safe_action_type", "related_page",
)

# Phase 40 legacy-migration match: a pre-Phase-40 record (no source_issue_key
# at all — Phase 39 never wrote that field) is treated as the same logical
# action as a freshly-proposed one ONLY if every one of these fields is an
# EXACT match. This is deliberately conservative — title/reason are built
# from a fixed template per (action_type, customer/issue), so an exact match
# across all four fields is a strong, safe signal of "same real issue,"
# never a fuzzy one. An ambiguous or partial match always falls through to
# creating a normal new record (a harmless one-time duplicate is far safer
# than silently merging two different real issues).
_LEGACY_MATCH_FIELDS = ("action_type", "canonical_customer_id", "title", "reason")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ActionRecordStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._records: dict[str, dict[str, Any]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._records is not None:
            return self._records
        path = self._path
        if not path.exists():
            self._records = {}
            return self._records
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            self._records = raw if isinstance(raw, dict) else {}
        except (json.JSONDecodeError, OSError):
            self._records = {}
        return self._records

    def _persist(self) -> None:
        records = self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        if len(records) > MAX_RECORDS_KEPT:
            oldest = sorted(records.values(), key=lambda r: r.get("created_at", ""))[: len(records) - MAX_RECORDS_KEPT]
            for r in oldest:
                del records[r["action_id"]]
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, default=str)
        tmp_path.replace(self._path)

    # ------------------------------------------------------------------
    def get(self, action_id: str) -> dict[str, Any] | None:
        return self._load().get(action_id)

    def list_all(self) -> list[dict[str, Any]]:
        return list(self._load().values())

    def _find_legacy_match(self, intent: dict[str, Any]) -> dict[str, Any] | None:
        """Phase 40 one-time migration lookup — see _LEGACY_MATCH_FIELDS'
        module-level comment. Only ever considers a record that predates
        Phase 40 (no source_issue_key field at all); once migrated, a
        record always carries source_issue_key and is never reconsidered
        here again."""
        candidates = [
            r
            for r in self._load().values()
            if "source_issue_key" not in r and all(r.get(k) == intent.get(k) for k in _LEGACY_MATCH_FIELDS)
        ]
        return candidates[0] if len(candidates) == 1 else None

    def upsert_proposal(self, intent: dict[str, Any]) -> dict[str, Any]:
        """Called every time an insight regenerates this exact action_id.
        Creates the record on first sight; on every later sighting, only
        refreshes it if it is still undecided (see module docstring) — a
        decided record's canonical_customer_id/title/reason/etc. are frozen."""
        records = self._load()
        action_id = intent["action_id"]
        existing = records.get(action_id)

        if existing is None:
            legacy = self._find_legacy_match(intent)
            if legacy is not None:
                # Same real issue, previously persisted under the old
                # positional-insight_id-derived action_id (pre-Phase-40) —
                # re-key it in place rather than creating a duplicate.
                # status/execution_result/failure_reason are ALWAYS
                # preserved untouched; cosmetic fields are only refreshed if
                # the record is still open (same rule as a normal upsert on
                # an already-migrated record) — a decided legacy record's
                # content stays exactly as it was, only its identity moves.
                old_action_id = legacy["action_id"]
                del records[old_action_id]
                legacy["action_id"] = action_id
                legacy["source_insight_id"] = intent.get("source_insight_id")
                legacy["source_issue_key"] = intent.get("source_issue_key")
                if legacy.get("status") in _OPEN_STATUSES:
                    for k in _PROPOSAL_FIELDS:
                        legacy[k] = intent.get(k)
                legacy["updated_at"] = _now()
                records[action_id] = legacy
                self._persist()
                return legacy

            record = {
                "action_id": action_id,
                **{k: intent.get(k) for k in _PROPOSAL_FIELDS},
                "status": intent["execution_status"],  # REVIEW_ONLY or PROPOSED at creation
                "created_at": intent.get("created_at") or _now(),
                "updated_at": _now(),
                "execution_result": None,
                "failure_reason": None,
            }
            records[action_id] = record
            self._persist()
            return record

        if existing.get("status") in _OPEN_STATUSES:
            changed = False
            for k in _PROPOSAL_FIELDS:
                if k == "canonical_customer_id":
                    continue  # identity is resolved once at creation only — never re-derived on reload (Section Q)
                new_value = intent.get(k)
                if existing.get(k) != new_value:
                    existing[k] = new_value
                    changed = True
            if changed:
                existing["updated_at"] = _now()
                self._persist()
        return existing

    def mark_status(
        self,
        action_id: str,
        status: str,
        execution_result: str | None = None,
        failure_reason: str | None = None,
    ) -> dict[str, Any] | None:
        records = self._load()
        record = records.get(action_id)
        if record is None:
            return None
        changed = record.get("status") != status
        record["status"] = status
        if execution_result is not None:
            changed = changed or record.get("execution_result") != execution_result
            record["execution_result"] = execution_result
        if failure_reason is not None:
            changed = changed or record.get("failure_reason") != failure_reason
            record["failure_reason"] = failure_reason
        if changed:
            record["updated_at"] = _now()
            self._persist()
        return record


_STORE: ActionRecordStore | None = None


def get_action_record_store() -> ActionRecordStore:
    global _STORE
    if _STORE is None:
        _STORE = ActionRecordStore()
    return _STORE
