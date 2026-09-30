"""Training Contract — Phase 30, Part 11.

STRUCTURES ONLY. No behavior, no training logic, no model, nothing
instantiated by any real code path in this codebase today. This file
exists solely so a FUTURE phase — once real training data and an approved
training approach genuinely exist — has a concrete, already-agreed-upon
shape to implement against, rather than inventing one ad hoc at that time.

Confirmed before writing this file: no ML/model-training implementation
exists anywhere in this project (repo-wide search, Phase 27 finding,
unchanged). Nothing here fabricates one. No instance of any dataclass
below is ever created outside of this phase's own tests, which exist only
to confirm the shapes are self-consistent — never to simulate a fake
training run.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TrainingDataset:
    """A named, versioned snapshot of build_learning_dataset()'s output at
    one point in time — not the live, always-current view that function
    returns today. No code currently freezes such a snapshot; this is the
    shape it would take if/when that becomes necessary."""

    dataset_id: str
    generated_at: str
    example_count: int
    time_order_valid_example_count: int
    schema_version: int
    source_evidence_ids: list[str] = field(default_factory=list)


@dataclass
class TrainingRun:
    """One attempt to train a candidate model from a TrainingDataset.
    status is intentionally restricted to NOT_STARTED — no code path in
    this project can ever move it further, since no trainer exists."""

    run_id: str
    dataset_id: str
    started_at: str
    completed_at: str | None = None
    status: str = "NOT_STARTED"
    notes: str | None = None


@dataclass
class ModelVersion:
    """A model produced by a TrainingRun, pending evaluation and explicit
    promotion. `promoted` must never be set True by anything other than a
    real, deliberate promotion step (Part 12) — no such step exists yet."""

    version_id: str
    trained_from_run_id: str
    created_at: str
    promoted: bool = False
    promoted_at: str | None = None
    promoted_by: str | None = None


@dataclass
class EvaluationResult:
    """One real metric computed for one ModelVersion against a real
    held-out split. metric_value is None until an actual evaluation run
    exists — never a placeholder number."""

    model_version_id: str
    metric_name: str
    metric_value: float | None
    evaluated_at: str
    baseline_metric_value: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)
