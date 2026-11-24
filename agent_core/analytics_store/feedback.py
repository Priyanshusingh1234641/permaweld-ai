"""MASTER TASK v3, Part 3 — 👍/👎 feedback on Data Analyst AI answers.

A small, append-only JSON log (same pattern as every other local-store
file in this codebase — e.g. agent_core/tally_history/store.py's own
DEFAULT_STORE_DIR) — anchored to this file's own location, never the
importing process's cwd (the exact bug class Phase 45/46/47 already
fixed elsewhere in this codebase for the same reason). Never writes
anywhere outside `data/`, never touches Tally, never calls an LLM.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_FEEDBACK_PATH = Path(__file__).resolve().parents[2] / "data" / "analyst_feedback.json"
_VALID_RATINGS = ("up", "down")


def _read_all(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    return raw if isinstance(raw, list) else []


def record_feedback(
    question: str,
    rating: str,
    username: str,
    person_name: str | None = None,
    tool_name: str | None = None,
    tool_args: dict[str, Any] | None = None,
    comment: str | None = None,
    path: Path | str | None = None,
) -> dict[str, Any]:
    """Appends one feedback record. `rating` must be "up" or "down" — any
    other value raises ValueError rather than silently storing junk.
    `person_name` is the real person who submitted this (multi-person
    accounts — a shared login like "md" can be several people); optional
    so an older caller still works. Returns the stored record (including
    its generated `id` and `recorded_at`). `path` is injectable for
    tests; defaults to the real store."""
    if rating not in _VALID_RATINGS:
        raise ValueError(f"rating must be one of {_VALID_RATINGS}, got {rating!r}")

    target = Path(path) if path is not None else DEFAULT_FEEDBACK_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    records = _read_all(target)
    record = {
        "id": uuid.uuid4().hex,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "question": question,
        "rating": rating,
        "username": username,
        "person_name": person_name,
        "tool_name": tool_name,
        "tool_args": tool_args or {},
        "comment": comment,
    }
    records.append(record)

    tmp_path = target.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, default=str)
    tmp_path.replace(target)

    return record


def list_feedback(limit: int = 50, path: Path | str | None = None) -> list[dict[str, Any]]:
    """Most-recent-first, read-only. `path` is injectable for tests;
    defaults to the real store. Never raises on a missing/corrupt file —
    returns [] (an honest "nothing recorded yet", never fabricated)."""
    target = Path(path) if path is not None else DEFAULT_FEEDBACK_PATH
    records = _read_all(target)
    return list(reversed(records))[:limit]
