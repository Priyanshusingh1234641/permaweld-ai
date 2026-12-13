"""Canonical customer identity data model — Phase 28 (identity registry).

Contains ONLY identity/mapping information — never a second copy of sales,
outstanding, or any other business record. `source_records` stores just
enough to answer "which source systems has this canonical customer been
seen in, and when" — not the transactions themselves (those remain in their
own authoritative files/stores, read live by agent_core.customer_history).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SourceRecordRef:
    source_system: str  # e.g. "sales_data.xlsx", "outstanding_data.xlsx", "tally_history"
    source_customer_name: str  # the raw, un-normalized name as it appeared in that source
    first_seen: str
    last_seen: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_system": self.source_system,
            "source_customer_name": self.source_customer_name,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "SourceRecordRef":
        return SourceRecordRef(
            source_system=raw.get("source_system", ""),
            source_customer_name=raw.get("source_customer_name", ""),
            first_seen=raw.get("first_seen", ""),
            last_seen=raw.get("last_seen", ""),
        )


@dataclass
class CanonicalCustomerRecord:
    canonical_customer_id: str
    display_name: str  # the first raw name ever seen for this canonical customer
    normalized_customer_name: str
    aliases: list[str] = field(default_factory=list)  # normalized alias names, human-verified only
    source_records: list[SourceRecordRef] = field(default_factory=list)
    first_seen: str = ""
    last_seen: str = ""
    match_method: str = "NEW"  # "NEW" | "EXACT" | "ALIAS"
    match_confidence: float = 1.0
    history: list[dict[str, Any]] = field(default_factory=list)  # audit trail, append-only
    # Added 2026-12-04 (TASK BATCH item 1) — distinguishes a real customer
    # from our own bank/cash/internal ledger that was previously resolved
    # into this store before the non_customer_ledgers exclusion covered its
    # Tally group. Default "customer" is backward-compatible: every
    # existing record (and every dict missing this key) reads as a real
    # customer, exactly as before this field existed.
    record_type: str = "customer"  # "customer" | "internal"
    # Customer-identity mapping fix, 2026-12-13. Set to the SURVIVING
    # canonical_customer_id when this record was found to be an
    # orthographic duplicate of another (e.g. "APOLLO TYRES LIMITED" and
    # "APOLLO TYRES LTD." normalizing identically once the normalizer was
    # strengthened — see agent_core/customer_history/keys.py).
    #
    # The record is kept rather than deleted, for two reasons: a stored
    # voucher somewhere may still reference this id and must keep
    # resolving to a real record, and the merge stays visible and
    # reversible in the audit trail. A record with this set is excluded
    # from matching and from customer listings, so it can never be
    # returned as a live customer or matched against again.
    #
    # None (the default) means "not merged", which is every pre-existing
    # record and every dict missing this key — backward-compatible by
    # construction, same pattern record_type above already uses.
    merged_into: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical_customer_id": self.canonical_customer_id,
            "display_name": self.display_name,
            "normalized_customer_name": self.normalized_customer_name,
            "aliases": self.aliases,
            "source_records": [s.to_dict() for s in self.source_records],
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "match_method": self.match_method,
            "match_confidence": self.match_confidence,
            "history": self.history,
            "record_type": self.record_type,
            "merged_into": self.merged_into,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "CanonicalCustomerRecord":
        return CanonicalCustomerRecord(
            canonical_customer_id=raw["canonical_customer_id"],
            display_name=raw.get("display_name", ""),
            normalized_customer_name=raw.get("normalized_customer_name", ""),
            aliases=list(raw.get("aliases", [])),
            source_records=[SourceRecordRef.from_dict(s) for s in raw.get("source_records", [])],
            first_seen=raw.get("first_seen", ""),
            last_seen=raw.get("last_seen", ""),
            match_method=raw.get("match_method", "NEW"),
            match_confidence=float(raw.get("match_confidence", 1.0)),
            history=list(raw.get("history", [])),
            record_type=raw.get("record_type", "customer"),
            merged_into=raw.get("merged_into"),
        )


@dataclass
class ReviewCandidate:
    review_id: str
    candidate_display_name: str
    candidate_normalized_name: str
    source_system: str
    matched_canonical_id: str | None  # the best-guess existing canonical customer, if any
    similarity_score: float | None
    status: str = "REVIEW_REQUIRED"  # "REVIEW_REQUIRED" | "VERIFIED" | "REJECTED"
    created_at: str = ""
    resolved_at: str | None = None
    resolved_by: str | None = None
    resolution_note: str | None = None
    resolution_canonical_id: str | None = None  # the canonical id this candidate ended up under
    # Added this pass — CONFLICT support. None for every ordinary
    # MATCH_REVIEW_REQUIRED candidate (single best guess); set only when
    # the matcher found a second, comparably-likely canonical customer,
    # so a human sees BOTH options rather than only the top guess.
    conflicting_canonical_id: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "review_id": self.review_id,
            "candidate_display_name": self.candidate_display_name,
            "candidate_normalized_name": self.candidate_normalized_name,
            "source_system": self.source_system,
            "matched_canonical_id": self.matched_canonical_id,
            "similarity_score": self.similarity_score,
            "status": self.status,
            "created_at": self.created_at,
            "resolved_at": self.resolved_at,
            "resolved_by": self.resolved_by,
            "resolution_note": self.resolution_note,
            "resolution_canonical_id": self.resolution_canonical_id,
            "conflicting_canonical_id": self.conflicting_canonical_id,
            "history": self.history,
        }

    @staticmethod
    def from_dict(raw: dict[str, Any]) -> "ReviewCandidate":
        return ReviewCandidate(
            review_id=raw["review_id"],
            candidate_display_name=raw.get("candidate_display_name", ""),
            candidate_normalized_name=raw.get("candidate_normalized_name", ""),
            source_system=raw.get("source_system", ""),
            matched_canonical_id=raw.get("matched_canonical_id"),
            similarity_score=raw.get("similarity_score"),
            status=raw.get("status", "REVIEW_REQUIRED"),
            created_at=raw.get("created_at", ""),
            resolved_at=raw.get("resolved_at"),
            resolved_by=raw.get("resolved_by"),
            resolution_note=raw.get("resolution_note"),
            resolution_canonical_id=raw.get("resolution_canonical_id"),
            conflicting_canonical_id=raw.get("conflicting_canonical_id"),
            history=list(raw.get("history", [])),
        )
