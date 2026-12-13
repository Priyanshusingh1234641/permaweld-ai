"""Canonical Customer Identity Store — Phase 28 (identity registry).

Reuses the exact durable-JSON-file convention every other agent_core store
already uses (kill_switch.py / alert_lifecycle_store.py / evidence_store.py
/ agent_core.tally_history.store): a plain dict keyed by a stable id,
loaded lazily, rewritten atomically on each change. Stored at
data/customer_identity/customer_identity_store.json — a NEW, isolated
directory, deliberately separate from every authoritative business file and
from Phase 27's tally_history store.

Two collections live in one file: `canonical_customers` (keyed by
canonical_customer_id) and `reviews` (keyed by review_id) — kept together
because a review always references a canonical_customer_id and the two are
edited together far more often than either is queried alone.

Every mutation is additive to the record's own `history` list — no field
is ever silently overwritten without a corresponding history entry
recording what changed and why.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from agent_core.customer_identity.models import CanonicalCustomerRecord, ReviewCandidate

# Real incident, confirmed live 2026-11-20 — a Tally "outstanding" sync
# failed with OSError errno 22 ("Invalid argument") on
# tmp_path.replace(self._path) below. Root cause (Windows-only): this
# store has no lock of its own (unlike agent_core.tally_history.store's
# FileLock-protected append_records()), and resolve_or_create_canonical_
# customer() calls save_canonical()/save_review() — each its own full
# _persist() — once per NEW/changed customer within a single ingestion
# batch, so a batch with several new customers rewrites this ~6MB file
# several times in quick succession. Windows' MoveFileExW (what
# Path.replace()/os.replace() call) returns ERROR_INVALID_PARAMETER —
# which Python surfaces as errno 22, not the more obviously-named
# sharing-violation error — when a just-written file is briefly opened
# by another process (Windows Defender real-time scanning, Search
# Indexer, or similar) at the exact instant of replace; confirmed no
# antivirus/indexer exclusion exists for data/customer_identity/ on this
# machine. The lock is released within milliseconds in every case
# observed. A short, bounded retry is the standard, minimal mitigation
# for this exact class of transient Windows file-replace error — same
# "small deterministic retry, never infinite" posture as agent_core/
# operations/retry_policy.py's own MAX_RETRIES.
_REPLACE_RETRY_ATTEMPTS = 4
_REPLACE_RETRY_DELAY_SECONDS = 0.25


def _replace_with_retry(src: Path, dst: Path) -> None:
    """Path.replace(), retrying a bounded number of times on OSError
    before giving up. Never swallows a genuine, non-transient failure —
    the real OSError from the LAST attempt is re-raised once the retry
    budget is exhausted, so a caller (and the sync cursor recording this
    attempt) still sees an honest failure rather than a silently skipped
    write."""
    last_error: OSError | None = None
    for attempt in range(1, _REPLACE_RETRY_ATTEMPTS + 1):
        try:
            src.replace(dst)
            return
        except OSError as exc:
            last_error = exc
            if attempt < _REPLACE_RETRY_ATTEMPTS:
                time.sleep(_REPLACE_RETRY_DELAY_SECONDS * attempt)
    assert last_error is not None
    raise last_error

# Phase 45 — found live during the real-data Claude pilot: this was
# `Path("data") / "customer_identity"`, a bare relative path resolved
# against the *process's* cwd. The real FastAPI service runs with
# cwd=fastapi_service/ (confirmed by this same ambiguity already being
# documented for agent_reports in backup_system.py's Phase 10.1 comments),
# where a stale 2-customer test fixture
# (fastapi_service/data/customer_identity/customer_identity_store.json)
# shadowed the real 708-customer store at the repo root
# (data/customer_identity/customer_identity_store.json, 1.1MB). Every real
# customer-identity lookup made through the running app — including every
# Claude tool call in this pilot — was silently resolving against that
# near-empty stale copy: Claude reported "no verified customer record" for
# 5 of 6 real VERIFIED customers tested. Anchored to this file's own
# location (repo_root/agent_core/customer_identity/store.py ->
# parents[2] == repo root) so the result is the same regardless of the
# importing process's cwd. Every existing caller of the bare
# CustomerIdentityStore() default is the get_customer_identity_store()
# singleton only — every test in this codebase already passes its own
# explicit store_dir= (grepped and confirmed), so no test relies on the
# old cwd-relative behavior.
DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "customer_identity"
DEFAULT_STORE_FILE = "customer_identity_store.json"
MAX_HISTORY_KEPT = 200


class CustomerIdentityStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR, store_file: str = DEFAULT_STORE_FILE) -> None:
        self._store_dir = Path(store_dir)
        self._store_file = store_file
        self._canonical: dict[str, CanonicalCustomerRecord] | None = None
        self._reviews: dict[str, ReviewCandidate] | None = None

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._canonical is not None:
            return
        path = self._path
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    raw = json.load(f)
                self._canonical = {k: CanonicalCustomerRecord.from_dict(v) for k, v in raw.get("canonical_customers", {}).items()}
                self._reviews = {k: ReviewCandidate.from_dict(v) for k, v in raw.get("reviews", {}).items()}
            except (json.JSONDecodeError, OSError):
                self._canonical, self._reviews = {}, {}
        else:
            self._canonical, self._reviews = {}, {}

    def _persist(self) -> None:
        self._load()
        self._store_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "canonical_customers": {k: v.to_dict() for k, v in self._canonical.items()},
            "reviews": {k: v.to_dict() for k, v in self._reviews.items()},
        }
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
        _replace_with_retry(tmp_path, self._path)

    # -- canonical customers ------------------------------------------------
    def get_canonical(self, canonical_customer_id: str) -> CanonicalCustomerRecord | None:
        self._load()
        return self._canonical.get(canonical_customer_id)

    def find_by_normalized_name_or_alias(self, normalized_name: str) -> CanonicalCustomerRecord | None:
        """Tier 1 (exact) + Tier 2 (verified alias) in one lookup: a
        canonical record matches if the queried normalized name equals
        either its own normalized_customer_name OR one of its
        human-verified aliases."""
        self._load()
        for record in self._canonical.values():
            # Customer-identity mapping fix, 2026-12-13 — a record that
            # was absorbed into another as an orthographic duplicate is
            # kept (so stored references to its id still resolve via
            # get_canonical) but must never be MATCHED against again, or
            # a new voucher would be filed under the dead id instead of
            # the survivor. Its name now lives on as one of the
            # survivor's aliases, so the lookup below still succeeds.
            if record.merged_into:
                continue
            if record.normalized_customer_name == normalized_name or normalized_name in record.aliases:
                return record
        return None

    def list_all_canonical(self) -> list[CanonicalCustomerRecord]:
        self._load()
        return list(self._canonical.values())

    def list_customers(self) -> list[CanonicalCustomerRecord]:
        """Added 2026-12-04 (TASK BATCH item 1) — every consumer that
        should never see our own bank/cash/internal ledgers (customer
        lists, sales, outstanding, top-customer answers, PermaBot,
        reports) should call this instead of list_all_canonical(), which
        deliberately still returns every record (including internal ones)
        for lower-level matching/dedup code that needs to see them."""
        self._load()
        # Also excludes records absorbed as orthographic duplicates
        # (merged_into set) — a merged record is not a second customer
        # and must never appear in a customer list or a top-customer
        # ranking alongside its survivor.
        return [r for r in self._canonical.values() if r.record_type != "internal" and not r.merged_into]

    def save_canonical(self, record: CanonicalCustomerRecord) -> None:
        self._load()
        record.history = record.history[-MAX_HISTORY_KEPT:]
        self._canonical[record.canonical_customer_id] = record
        self._persist()

    # -- reviews --------------------------------------------------------
    def get_review(self, review_id: str) -> ReviewCandidate | None:
        self._load()
        return self._reviews.get(review_id)

    def find_pending_review(self, candidate_normalized_name: str, source_system: str) -> ReviewCandidate | None:
        self._load()
        for review in self._reviews.values():
            if (
                review.status == "REVIEW_REQUIRED"
                and review.candidate_normalized_name == candidate_normalized_name
                and review.source_system == source_system
            ):
                return review
        return None

    def list_pending_reviews(self) -> list[ReviewCandidate]:
        self._load()
        return [r for r in self._reviews.values() if r.status == "REVIEW_REQUIRED"]

    def list_all_reviews(self) -> list[ReviewCandidate]:
        self._load()
        return list(self._reviews.values())

    def save_review(self, review: ReviewCandidate) -> None:
        self._load()
        review.history = review.history[-MAX_HISTORY_KEPT:]
        self._reviews[review.review_id] = review
        self._persist()

    def reset(self) -> None:
        """Test/utility helper — resets the in-memory view only."""
        self._canonical, self._reviews = {}, {}


_STORE: CustomerIdentityStore | None = None


def get_customer_identity_store() -> CustomerIdentityStore:
    global _STORE
    if _STORE is None:
        _STORE = CustomerIdentityStore()
    return _STORE
