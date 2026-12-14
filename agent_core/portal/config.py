"""Where the Portal module stores live.

Paths are resolved from this file's own location, not from the process cwd
— FastAPI runs with cwd=fastapi_service/ while the schedulers and tests
run from the repo root, and a cwd-relative path silently reads a different
(usually empty) file depending on who called. That exact bug already has
its own regression suite in tests/test_phase73a_cwd_path_hardening.py.

Every path is overridable so tests never touch real data.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"


@dataclass(frozen=True)
class PortalPaths:
    """Default = the real stores. Tests build one pointing at a tmpdir."""

    quote_log: Path = DATA_DIR / "quotations" / "quote_log.json"
    tenders: Path = DATA_DIR / "tenders.json"
    awarded: Path = DATA_DIR / "awarded.json"
    sales_invoices: Path = DATA_DIR / "sales_invoices.json"
    # Added 2026-12-14 after the audit-log leak. Every WRITE to the four
    # stores above also appends a permanent, hash-chained audit entry,
    # and that log used to live outside this object entirely — a global
    # singleton in agent_core/integrations/audit_log.py. So
    # PortalPaths.under(tmpdir) isolated the records and NOT the audit
    # trail of those records, and a reproduction script that believed it
    # was isolated put two entries into the real log naming a real member
    # of staff (seq 483-484; seq 485 corrects them, they could not be
    # removed). The log is part of the store's state, so it belongs in
    # the same object that says where the store's state lives.
    audit_log_dir: Path = DATA_DIR / "audit_log"

    @classmethod
    def under(cls, root: Path | str) -> "PortalPaths":
        root = Path(root)
        return cls(
            quote_log=root / "quotations" / "quote_log.json",
            tenders=root / "tenders.json",
            awarded=root / "awarded.json",
            sales_invoices=root / "sales_invoices.json",
            audit_log_dir=root / "audit_log",
        )

    def is_isolated(self) -> bool:
        """True when these paths do NOT point at the real data directory
        — i.e. this is a test or a script's temporary store. Used to
        refuse a write that would mix a test record's audit entry into
        the real, permanent log."""
        try:
            return DATA_DIR.resolve() not in self.awarded.resolve().parents
        except OSError:
            return True


DEFAULT_PATHS = PortalPaths()

# Status vocabulary. The two modules disagreed: quotations used
# draft/final, tenders used Pending/Won/Lost/Cancelled. Mani's email asks
# for Draft -> Final -> Awarded / Lost / Cancelled. Stored values are
# mapped on READ (see normalise_status) so no existing record is rewritten.
STATUS_DRAFT = "Draft"
STATUS_FINAL = "Final"
STATUS_AWARDED = "Awarded"
STATUS_LOST = "Lost"
STATUS_CANCELLED = "Cancelled"
STATUSES = (STATUS_DRAFT, STATUS_FINAL, STATUS_AWARDED, STATUS_LOST, STATUS_CANCELLED)

_STATUS_ALIASES = {
    "draft": STATUS_DRAFT,
    "final": STATUS_FINAL,
    "pending": STATUS_DRAFT,
    "won": STATUS_AWARDED,
    "awarded": STATUS_AWARDED,
    "lost": STATUS_LOST,
    "cancelled": STATUS_CANCELLED,
    "canceled": STATUS_CANCELLED,
}


def normalise_status(raw: str | None) -> str:
    """Map whatever is stored onto the one vocabulary. An unknown value
    falls back to Draft rather than being shown raw, so the list filters
    always have something to match."""
    return _STATUS_ALIASES.get((raw or "").strip().lower(), STATUS_DRAFT)
