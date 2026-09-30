"""Dataset Quality Validator — Phase 25, Part 3.

Deterministic, read-only inspection of the REAL learning evidence store.
Reports objective structural issues only — never rewrites, never deletes,
never "fixes" a historical record. Every check here is a real invariant
this codebase's own writers (evidence_store.py, recommendation_tracker.py)
are supposed to maintain; a violation means either an external edit to the
JSON file, data written before a schema change, or a genuine bug — never
a normal, healthy state to silently correct.

Categories checked (each maps to a Part 3 requirement):
- evidence_id integrity ("duplicate IDs" / tamper detection)
- required fields present ("missing required fields")
- feedback_status is a real, known value ("invalid lifecycle transitions")
- stored feedback_status matches the last real feedback event ("orphaned feedback")
- outcome fields are internally consistent ("orphaned outcomes")
- outcome_status (when set) is a real, known value
- timestamps are parseable and in a sane order ("impossible timestamps")
- category, when set, is a recognized one (WARNING only — new categories
  are a legitimate product change, not a defect)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from agent_core.learning.evidence_store import (
    RECOMMENDATION_CATEGORIES,
    VALID_FEEDBACK_STATUSES,
    VALID_OUTCOME_STATUSES,
    LearningEvidenceRecord,
    get_evidence_store,
    make_evidence_id,
)

# Phase 34 — this project's own established synthetic-test-data naming
# convention (used consistently across every phase's live verification —
# see feedback_live_jwt_verification memory / Phase 30-33's own synthetic
# fixtures). A record whose source/summary carries this marker in
# PRODUCTION data means a test artifact leaked in — a real defect worth
# flagging, never silently ignored.
_SYNTHETIC_MARKER = "ZZTEST"

HEALTHY = "HEALTHY"
WARNING = "WARNING"
INVALID = "INVALID"


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _validate_one(evidence_id_key: str, record: LearningEvidenceRecord) -> tuple[list[str], list[str]]:
    """Returns (errors, warnings) for one record. An error means the
    record is INVALID (cannot be trusted as a training example at all); a
    warning means something is unusual but the record is still usable."""
    errors: list[str] = []
    warnings: list[str] = []
    label = f"evidence_id={evidence_id_key}"

    # --- Identity integrity ---
    if record.evidence_id != evidence_id_key:
        errors.append(f"{label}: stored evidence_id {record.evidence_id!r} does not match its own store key")
    recomputed = make_evidence_id(record.evidence_type, record.source, record.summary)
    if recomputed != record.evidence_id:
        errors.append(f"{label}: evidence_id does not match a fresh hash of (type, source, summary) — content may have been edited after the fact")

    # --- Required fields ---
    if not record.source:
        errors.append(f"{label}: missing required field 'source'")
    if not record.summary:
        errors.append(f"{label}: missing required field 'summary'")
    if not record.evidence_type:
        errors.append(f"{label}: missing required field 'evidence_type'")

    # --- Feedback lifecycle ---
    if record.feedback_status not in VALID_FEEDBACK_STATUSES:
        errors.append(f"{label}: feedback_status {record.feedback_status!r} is not a recognized value")
    elif record.feedback_events:
        last_event_status = record.feedback_events[-1].get("status")
        if last_event_status != record.feedback_status:
            warnings.append(
                f"{label}: feedback_status {record.feedback_status!r} does not match the last recorded feedback event {last_event_status!r} (orphaned feedback)"
            )
    elif record.feedback_status != "NEW":
        warnings.append(f"{label}: feedback_status is {record.feedback_status!r} but no feedback_events exist to explain how it got there (orphaned feedback)")

    # --- Outcome consistency ---
    if record.outcome_status is not None and record.outcome_status not in VALID_OUTCOME_STATUSES:
        errors.append(f"{label}: outcome_status {record.outcome_status!r} is not a recognized value")
    if record.outcome_source == "human":
        if not record.outcome_history:
            warnings.append(f"{label}: outcome_source is 'human' but outcome_history is empty (orphaned outcome)")
        elif record.outcome_history[-1].get("outcome_status") != record.outcome_status:
            warnings.append(f"{label}: outcome_status does not match the last entry in outcome_history (orphaned outcome)")
    elif record.outcome_source == "automatic":
        # Phase 34 — mirrors the human branch above exactly; an automatic
        # observation must satisfy the same append-only consistency rule.
        if not record.outcome_history:
            warnings.append(f"{label}: outcome_source is 'automatic' but outcome_history is empty (orphaned outcome)")
        elif record.outcome_history[-1].get("outcome_status") != record.outcome_status:
            warnings.append(f"{label}: outcome_status does not match the last entry in outcome_history (orphaned outcome)")
    elif record.outcome_history:
        warnings.append(f"{label}: outcome_history is non-empty but outcome_source is not 'human' or 'automatic' (orphaned outcome)")

    # --- Duplicate outcome detection (Phase 34, Part 11) — two distinct
    # outcome_history entries must never share the same outcome_id; a
    # duplicate means either a bug in the writer or the file was edited
    # outside evidence_store.py's own append-only methods. Entries written
    # before Phase 34 have no outcome_id (None) and are never flagged. ---
    seen_outcome_ids: set[str] = set()
    for entry in record.outcome_history:
        oid = entry.get("outcome_id")
        if oid is None:
            continue
        if oid in seen_outcome_ids:
            errors.append(f"{label}: duplicate outcome_id {oid!r} in outcome_history")
        seen_outcome_ids.add(oid)

    # --- Synthetic/test record leakage (Phase 34, Part 11) ---
    if (record.summary and _SYNTHETIC_MARKER in record.summary.upper()) or (record.source and _SYNTHETIC_MARKER in record.source.upper()):
        warnings.append(f"{label}: summary/source contains the {_SYNTHETIC_MARKER!r} synthetic-test marker — a test fixture may have leaked into production data")

    # --- Timestamps ---
    first = _parse_ts(record.first_observed_at)
    last = _parse_ts(record.last_observed_at)
    if record.first_observed_at and first is None:
        warnings.append(f"{label}: first_observed_at {record.first_observed_at!r} is not a parseable timestamp")
    if record.last_observed_at and last is None:
        warnings.append(f"{label}: last_observed_at {record.last_observed_at!r} is not a parseable timestamp")
    if first is not None and last is not None and last < first:
        warnings.append(f"{label}: last_observed_at is before first_observed_at (impossible timestamp order)")
    # --- Future-dated evidence (Phase 35, Part 4.D) — a real recommendation
    # cannot have been first observed after "now"; this can only mean a
    # clock error or a hand-edited record. ---
    if first is not None and first > datetime.now(timezone.utc):
        errors.append(f"{label}: first_observed_at {record.first_observed_at!r} is in the future")
    checked = _parse_ts(record.outcome_checked_at)
    if record.outcome_checked_at and checked is None:
        warnings.append(f"{label}: outcome_checked_at {record.outcome_checked_at!r} is not a parseable timestamp")
    elif checked is not None and first is not None and checked < first:
        warnings.append(f"{label}: outcome_checked_at is before first_observed_at (impossible timestamp order)")

    # --- Category (informational only — new categories are legitimate) ---
    if record.category is not None and record.category not in RECOMMENDATION_CATEGORIES:
        warnings.append(f"{label}: category {record.category!r} is not one of the currently recognized categories {RECOMMENDATION_CATEGORIES}")

    # --- Customer key (Phase 28) — must already be in normalized form; a
    # raw/un-normalized name here would mean it was set by hand or by a
    # buggy caller rather than agent_core.customer_history.keys, and would
    # silently fail to match the same customer's other records. ---
    if record.customer_key is not None:
        from agent_core.customer_history.keys import compute_customer_key

        if not record.customer_key.strip():
            errors.append(f"{label}: customer_key is set but blank")
        elif compute_customer_key(record.customer_key) != record.customer_key:
            errors.append(f"{label}: customer_key {record.customer_key!r} is not in normalized form (must be pre-normalized via compute_customer_key)")

    # --- Canonical customer scope (Phase 29) — a canonical_customer_id
    # must only ever coexist with customer_scope_status == CUSTOMER_SCOPED;
    # any other combination means the record was corrupted or edited
    # outside of evidence_store.set_canonical_customer_id()'s own
    # validation. ---
    if record.canonical_customer_id is not None and record.customer_scope_status != "CUSTOMER_SCOPED":
        errors.append(
            f"{label}: canonical_customer_id is set ({record.canonical_customer_id!r}) but customer_scope_status is {record.customer_scope_status!r}, not CUSTOMER_SCOPED"
        )
    if record.customer_scope_status == "CUSTOMER_SCOPED" and not record.canonical_customer_id:
        errors.append(f"{label}: customer_scope_status is CUSTOMER_SCOPED but canonical_customer_id is not set")

    return errors, warnings


def validate_dataset(evidence_type: str | None = None) -> dict[str, Any]:
    """Inspects the real, current evidence store. Never modifies anything."""
    store = get_evidence_store()
    raw_records = store.items()
    if evidence_type is not None:
        raw_records = {k: v for k, v in raw_records.items() if v.evidence_type == evidence_type}

    all_errors: list[str] = []
    all_warnings: list[str] = []
    invalid_count = 0
    for key, record in raw_records.items():
        errors, warnings = _validate_one(key, record)
        if errors:
            invalid_count += 1
            all_errors.extend(errors)
        all_warnings.extend(warnings)

    total = len(raw_records)
    valid = total - invalid_count

    if invalid_count > 0:
        status = INVALID
    elif all_warnings:
        status = WARNING
    else:
        status = HEALTHY

    return {
        "total_records": total,
        "valid_records": valid,
        "invalid_records": invalid_count,
        "warnings": all_warnings,
        "errors": all_errors,
        "data_quality_status": status,
        # Phase 26, Part 5 — the real timestamp of THIS validation run.
        # Nothing is persisted (no "last validation" history store exists
        # or is added — validate_dataset() is stateless by design, called
        # fresh every time), so this is honestly "when was this specific
        # call made," not "when did the system last check."
        "validated_at": datetime.now(timezone.utc).isoformat(),
    }


# ======================================================================
# Phase 30 — Point-in-Time Observation Leakage Validator
#
# Deterministic, read-only inspection of the REAL observation store,
# cross-checked against the REAL evidence store. Returns explicit,
# machine-readable error codes — never silently excludes a bad record from
# a dataset, and never repairs one. A caller (training_readiness.py, a
# future training pipeline) decides what to do with DATA_LEAKAGE_DETECTED;
# this function only ever reports it.
# ======================================================================

FUTURE_FEATURE_LEAKAGE = "FUTURE_FEATURE_LEAKAGE"
OUTCOME_BEFORE_RECOMMENDATION = "OUTCOME_BEFORE_RECOMMENDATION"
FEATURE_AFTER_RECOMMENDATION = "FEATURE_AFTER_RECOMMENDATION"
MISSING_OBSERVATION_TIMESTAMP = "MISSING_OBSERVATION_TIMESTAMP"
MISSING_SCHEMA_VERSION = "MISSING_SCHEMA_VERSION"
INVALID_CUSTOMER_LINKAGE = "INVALID_CUSTOMER_LINKAGE"
INVALID_EVIDENCE_LINKAGE = "INVALID_EVIDENCE_LINKAGE"
DUPLICATE_OBSERVATION_IDENTITY = "DUPLICATE_OBSERVATION_IDENTITY"
MUTABLE_HISTORICAL_RECORD = "MUTABLE_HISTORICAL_RECORD"
UNKNOWN_SOURCE_TYPE = "UNKNOWN_SOURCE_TYPE"

DATA_LEAKAGE_DETECTED = "DATA_LEAKAGE_DETECTED"

# Any of these means the dataset cannot be trusted for training at all —
# distinct from a merely structural WARNING/INVALID issue.
_LEAKAGE_CODES = {FUTURE_FEATURE_LEAKAGE, OUTCOME_BEFORE_RECOMMENDATION, FEATURE_AFTER_RECOMMENDATION, MUTABLE_HISTORICAL_RECORD}


def validate_observations(evidence_store=None, observation_store=None) -> dict[str, Any]:
    """Inspects the REAL, current observation store (cross-checked against
    the REAL evidence store). Never modifies either. Returns a list of
    {code, detail} machine-readable errors/warnings rather than silently
    dropping bad records from any dataset built downstream."""
    from agent_core.learning.observations import KNOWN_SOURCE_TYPES, compute_observation_id, get_observation_store

    ev_store = evidence_store or get_evidence_store()
    obs_store = observation_store or get_observation_store()

    observations = obs_store.list_all()
    evidence_ids = {r.evidence_id for r in ev_store.list_all()}

    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for obs in observations:
        label = f"observation_id={obs.observation_id}"

        # --- Duplicate identity (defensive — dict keying already prevents
        # this structurally; guards against a hand-edited file). ---
        if obs.observation_id in seen_ids:
            errors.append({"code": DUPLICATE_OBSERVATION_IDENTITY, "detail": f"{label}: duplicate observation_id"})
        seen_ids.add(obs.observation_id)

        # --- Missing observation timestamp / schema version ---
        if not obs.observation_timestamp:
            errors.append({"code": MISSING_OBSERVATION_TIMESTAMP, "detail": f"{label}: missing observation_timestamp"})
        if not obs.schema_version:
            errors.append({"code": MISSING_SCHEMA_VERSION, "detail": f"{label}: missing schema_version"})

        # --- Evidence linkage ---
        if obs.evidence_id and obs.evidence_id not in evidence_ids:
            errors.append({"code": INVALID_EVIDENCE_LINKAGE, "detail": f"{label}: evidence_id {obs.evidence_id!r} does not exist in the evidence store"})

        # --- Customer linkage consistency (mirrors evidence_store's own
        # set_canonical_customer_id() invariant) ---
        if obs.customer_scope_status == "CUSTOMER_SCOPED" and not obs.canonical_customer_id:
            errors.append({"code": INVALID_CUSTOMER_LINKAGE, "detail": f"{label}: CUSTOMER_SCOPED but no canonical_customer_id"})
        if obs.customer_scope_status != "CUSTOMER_SCOPED" and obs.canonical_customer_id:
            errors.append({"code": INVALID_CUSTOMER_LINKAGE, "detail": f"{label}: canonical_customer_id is set but customer_scope_status is {obs.customer_scope_status!r}"})

        # --- Unknown source type (WARNING only — a legitimate new agent
        # source is a product change, not corruption; same philosophy as
        # the category check above). ---
        if not obs.source_type or obs.source_type not in KNOWN_SOURCE_TYPES:
            warnings.append({"code": UNKNOWN_SOURCE_TYPE, "detail": f"{label}: source_type {obs.source_type!r} is not one of the currently recognized sources"})

        # --- Mutable historical record detection (tamper check): the
        # stored id must still match a fresh hash of its own stable
        # fields. A mismatch means the record was edited after creation —
        # append-only immutability was violated. ---
        recomputed = compute_observation_id(obs.evidence_id, obs.customer_scope_status, obs.observation_date, obs.source_type, obs.feature_payload)
        if recomputed != obs.observation_id:
            errors.append({"code": MUTABLE_HISTORICAL_RECORD, "detail": f"{label}: stored id does not match a fresh hash of its own fields — content was edited after creation"})

        # --- Timestamp ordering against the linked recommendation ---
        if obs.evidence_id:
            record = ev_store.get(obs.evidence_id)
            if record is not None:
                # last_observed_at (not first_observed_at) is the correct
                # comparison basis: record_recommendation_evidence()
                # captures each observation immediately BEFORE touching
                # the evidence record's own last_observed_at (see that
                # module's ordering comment), so a legitimate fresh
                # observation on day N of a recurring recommendation is
                # always <= that day's last_observed_at — but would look
                # like impossible future leakage against the ORIGINAL
                # first_observed_at from day 1.
                last_ts = _parse_ts(record.last_observed_at)
                obs_ts = _parse_ts(obs.observation_timestamp)
                if last_ts is not None and obs_ts is not None and obs_ts > last_ts:
                    errors.append({"code": FEATURE_AFTER_RECOMMENDATION, "detail": f"{label}: observation_timestamp is after the recommendation's last_observed_at — the feature could not have been known yet"})
                first_ts = _parse_ts(record.first_observed_at)
                outcome_ts = _parse_ts(record.outcome_checked_at)
                if first_ts is not None and outcome_ts is not None and outcome_ts < first_ts:
                    errors.append({"code": OUTCOME_BEFORE_RECOMMENDATION, "detail": f"{label}: outcome_checked_at is before the recommendation's first_observed_at — impossible"})

    leakage_found = any(e["code"] in _LEAKAGE_CODES for e in errors)
    if leakage_found:
        status = DATA_LEAKAGE_DETECTED
    elif errors:
        status = INVALID
    elif warnings:
        status = WARNING
    else:
        status = HEALTHY

    return {
        "status": status,
        "total_observations": len(observations),
        "errors": errors,
        "warnings": warnings,
        "validated_at": datetime.now(timezone.utc).isoformat(),
    }
