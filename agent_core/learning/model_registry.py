"""Model Registry — Phase 31.

Persisted storage for ModelVersion / EvaluationResult records
(agent_core.learning.training_contract's dataclasses). Genuinely empty
today — no model has ever been trained anywhere in this codebase
(repo-wide search, confirmed unchanged since Phase 27). This store exists
so that WHEN a real model is eventually trained — never by this phase,
never on the current 11-record dataset — there is already a safe, tested
place to register it: append-only (a version_id can never be silently
overwritten), and requiring an explicit, separate activation step that
this registry never performs automatically on registration.

Reuses the exact durable-JSON-file convention every other agent_core store
already uses. Reuses agent_core.approval.approval_rules.APPROVER_ROLES for
activation authorization — the same MD-only gate the customer-identity
review workflow (Phase 28) already uses — rather than inventing a new
permission concept.
"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_core.learning.training_contract import EvaluationResult, ModelVersion

# Phase 69 — same class of bug Phase 45/65 already fixed elsewhere (see
# agent_core/customer_identity/store.py, agent_core/snapshots/
# daily_snapshot_store.py): this was a bare relative Path("data") /
# "model_registry", resolved against the *importing process's* cwd. Safe
# to anchor with zero data-migration concern — confirmed via a repo-wide
# search that model_registry.json does not exist anywhere on disk yet (no
# model has ever been registered), so there is no existing data at any
# cwd-relative location this fix could orphan. Anchored to this file's own
# location (agent_core/learning/model_registry.py -> parents[2] == repo
# root), matching the established fix pattern exactly.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "model_registry"
DEFAULT_STORE_FILE = "model_registry.json"


class DuplicateModelVersionError(Exception):
    pass


class UnauthorizedModelActivationError(Exception):
    pass


class ModelRegistry:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._versions: dict[str, ModelVersion] | None = None
        self._evaluations: dict[str, list[EvaluationResult]] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._versions is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._versions = {k: ModelVersion(**v) for k, v in raw.get("model_versions", {}).items()}
                self._evaluations = {
                    k: [EvaluationResult(**e) for e in v] for k, v in raw.get("evaluation_results", {}).items()
                }
            except (json.JSONDecodeError, OSError, TypeError):
                self._versions, self._evaluations = {}, {}
        else:
            self._versions, self._evaluations = {}, {}

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "model_versions": {k: dataclasses.asdict(v) for k, v in self._versions.items()},
            "evaluation_results": {k: [dataclasses.asdict(e) for e in v] for k, v in self._evaluations.items()},
        }
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        tmp_path.replace(self._path)

    def register(self, version: ModelVersion) -> ModelVersion:
        """Append-only: registering an already-existing version_id raises
        rather than silently overwriting it. Never sets `promoted` — that
        is exclusively activate()'s job, always a separate, explicit call."""
        self._load()
        if version.version_id in self._versions:
            raise DuplicateModelVersionError(f"Model version {version.version_id!r} is already registered")
        self._versions[version.version_id] = version
        self._evaluations.setdefault(version.version_id, [])
        self._persist()
        return version

    def add_evaluation(self, result: EvaluationResult) -> EvaluationResult:
        self._load()
        if result.model_version_id not in self._versions:
            raise KeyError(f"Unknown model version_id: {result.model_version_id}")
        self._evaluations.setdefault(result.model_version_id, []).append(result)
        self._persist()
        return result

    def get(self, version_id: str) -> ModelVersion | None:
        self._load()
        return self._versions.get(version_id)

    def get_evaluations(self, version_id: str) -> list[EvaluationResult]:
        self._load()
        return list(self._evaluations.get(version_id, []))

    def list_all(self) -> list[ModelVersion]:
        self._load()
        return list(self._versions.values())

    def get_active(self) -> ModelVersion | None:
        self._load()
        active = [v for v in self._versions.values() if v.promoted]
        return active[0] if active else None

    def activate(self, version_id: str, username: str, role: str) -> ModelVersion:
        """Explicit, separate promotion step — NEVER called by register().
        Reuses the existing MD authorization architecture (same
        APPROVER_ROLES constant kill_switch.py and the customer-identity
        review workflow already use). Deactivates any previously active
        version (only one active at a time) without deleting its record —
        a rollback is simply re-activating an earlier version_id."""
        from agent_core.approval.approval_rules import APPROVER_ROLES

        if role not in APPROVER_ROLES:
            raise UnauthorizedModelActivationError(f"role {role!r} does not have operational authority to activate a model version")
        self._load()
        version = self._versions.get(version_id)
        if version is None:
            raise KeyError(f"Unknown model version_id: {version_id}")
        now = datetime.now(timezone.utc).isoformat()
        for v in self._versions.values():
            if v.promoted and v.version_id != version_id:
                v.promoted = False
        version.promoted = True
        version.promoted_at = now
        version.promoted_by = username
        self._persist()
        return version

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._versions, self._evaluations = {}, {}


_REGISTRY: ModelRegistry | None = None


def get_model_registry() -> ModelRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = ModelRegistry()
    return _REGISTRY
