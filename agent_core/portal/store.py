"""The shared JSON record store for the three Portal modules.

Everything the audit found missing on `tenders.json`, `awarded.json` and
`sales_invoices.json` lives here, once, instead of being re-hand-rolled
per module:

  - **Ownership.** Records carry `created_by` / `created_by_role` /
    `last_edited_by`, always stamped from the authenticated session and
    never read off the request body. None of the three stores recorded an
    owner at all before, so the desk rules could not be enforced.
  - **Uniqueness.** `save_tender()` and `save_awarded()` silently
    OVERWROTE a record whose `offer_no` already existed — the same class
    of bug the quotation number had. A create now refuses a duplicate key.
  - **Audit.** None of the three wrote an audit entry. Every create, edit,
    delete and status change now does, with field NAMES and old/new
    totals only — never a customer name, address or GSTIN.
  - **Atomic writes.** The old helpers wrote with a bare `open(..., "w")`,
    so an interrupted write truncated the whole store. Writes now go to a
    temp file, fsynced, then replaced into place (agent_core/portal/
    atomic_io.py).
  - **Locking (2026-12-03).** The full read-check-write cycle of every
    write method is now held under one process-wide lock per store path
    (same module) — two near-simultaneous saves can no longer both pass
    the uniqueness check against the same stale snapshot and have the
    second one silently discard the first's new record.

The store path is injected, never module-level, so tests are hermetic.
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from .config import PortalPaths

from .atomic_io import atomic_write_json, lock_for
from .permissions import (
    MODULE_AWARDED,
    MODULE_QUOTATION,
    MODULE_SALES,
    MODULE_TENDER,
    OWNING_DESK,
    require_read,
    require_write,
)

# Field names that must never reach the audit log, because the log is a
# permanent, hash-chained record and these are customer identity.
_NEVER_AUDIT = frozenset({
    "client_name", "client", "address", "client_addr", "client_city", "city",
    "pincode", "client_pin", "gstin", "client_gstin", "contact_person",
    "phone", "email", "items", "line_items", "remarks", "scope", "other_details",
})

# Totals worth recording an old -> new value for. Everything else is
# reported as a changed NAME only.
_AUDITABLE_VALUES = ("tender_value", "awarded_value", "grand_total", "subtotal", "gst_amount", "status")


class DuplicateKeyError(ValueError):
    """Raised with a plain-English message naming the duplicate."""


class RecordNotFoundError(KeyError):
    pass


class PortalStore:
    def __init__(
        self,
        path: str,
        *,
        module: str,
        key_field: str,
        label: str,
        now: Callable[[], datetime] = datetime.now,
        audit_log_dir: str | os.PathLike[str] | None = None,
    ) -> None:
        self._path = path
        self.module = module
        self.key_field = key_field
        self.label = label  # e.g. "Offer number", used in error messages
        self._now = now
        # Where this store's audit entries go. None = the process-wide
        # log (the real one in the live app). A store built from an
        # isolated PortalPaths should pass paths.audit_log_dir; see
        # for_paths() and _audit() below.
        self._audit_log_dir = Path(audit_log_dir) if audit_log_dir is not None else None

    @classmethod
    def for_paths(cls, paths: "PortalPaths", *, module: str, key_field: str, label: str, **kwargs: Any) -> "PortalStore":
        """Build a store from a PortalPaths, with its audit log attached.

        THE POINT OF THIS, 2026-12-14. Passing `paths.awarded` alone looks
        isolated and is not: the audit log is a separate global, so a
        temp-store write still appended to the real permanent log. This
        constructor takes the audit log from the same object as the
        record file, so the two cannot be isolated by halves again.
        """
        # Keyed on the MODULE_* constants in permissions.py, not on the
        # file names — the two spellings differ ("sales" vs
        # sales_invoices.json) and a KeyError here is better than a store
        # silently pointed at the wrong file.
        record_path = {
            MODULE_QUOTATION: paths.quote_log,
            MODULE_TENDER: paths.tenders,
            MODULE_AWARDED: paths.awarded,
            MODULE_SALES: paths.sales_invoices,
        }[module]
        return cls(
            str(record_path),
            module=module,
            key_field=key_field,
            label=label,
            audit_log_dir=paths.audit_log_dir,
            **kwargs,
        )

    def _writes_to_an_isolated_store(self) -> bool:
        """True when the RECORD file is outside the real data directory,
        whatever the audit log happens to be pointed at. A test or script
        in that state must not reach the real log."""
        from .config import DATA_DIR

        try:
            return DATA_DIR.resolve() not in Path(self._path).resolve().parents
        except OSError:
            return True

    # ---------------------------------------------------------------- io
    def _read(self) -> list[dict[str, Any]]:
        if not os.path.exists(self._path):
            return []
        try:
            with open(self._path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (json.JSONDecodeError, OSError):
            # A corrupt store must not look like an empty one to a WRITE
            # path, or the next save would overwrite it with a single
            # record. Reads tolerate it; _write refuses below.
            raise

    def _write(self, records: list[dict[str, Any]]) -> None:
        # Atomic + fsynced (agent_core/portal/atomic_io.py) — an
        # interrupted write or a power loss mid-write can never truncate
        # or corrupt the real store.
        atomic_write_json(self._path, records)

    # ------------------------------------------------------------- audit
    def _audit(self, action: str, key: str, actor: str, *, changed: list[str], before: dict | None, after: dict | None) -> None:
        """Append this write to the audit log — the one belonging to THIS
        store, not necessarily the process-wide one.

        THE LEAK THIS CLOSES, 2026-12-14. PortalPaths.under(tmpdir)
        redirected the four record files and the audit log's path was a
        separate module-level singleton, so a write against a temp store
        still appended a permanent, hash-chained entry to the real
        data/audit_log/audit_log.jsonl — under whatever actor string the
        caller passed, which in a reproduction script is usually a real
        person's name. That is exactly what happened: seq 483-484 named a
        real member of staff for writes they never made, and could not be
        removed (append-only and hash-chained is the point of it), so seq
        485 is a correcting entry.

        Two things now prevent a repeat, and either alone is sufficient:

          1. `audit_log_dir` travels with the store. PortalPaths carries
             it, PortalPaths.under(tmp) points it inside the tmpdir, and
             PortalStore.for_paths() wires the two together, so an
             isolated store writes an isolated audit trail — a test can
             now ASSERT on its own audit entries instead of having to
             suppress them.
          2. An isolated record store is refused the real log outright.
             Whenever the record file sits outside data/ and the entry
             would still land in the permanent log — no audit directory
             given, or one that resolves to the real log — this raises
             rather than appending. Independently,
             agent_core/integrations/audit_log.py refuses any append to
             the real log from inside a pytest process at all.

        A test that would rather not have an audit trail at all can still
        patch record_decision; tests/test_awarded_edit_and_autofill.py
        does that to inspect the call arguments directly.
        """
        import agent_core.integrations.audit_log as audit_log_module

        extra: dict[str, Any] = {"changed_fields": changed}
        for field in _AUDITABLE_VALUES:
            old = (before or {}).get(field)
            new = (after or {}).get(field)
            if old != new and (old is not None or new is not None):
                extra[f"old_{field}"] = old
                extra[f"new_{field}"] = new

        explicit = audit_log_module.AuditLog(log_dir=self._audit_log_dir) if self._audit_log_dir is not None else None

        # An explicit directory overrides the process-wide log only when
        # it is NOT the real one. Pointing at the real log is the same
        # request the live app makes with no directory at all, so it goes
        # through get_audit_log() — which is the singleton that
        # tests/conftest.py's autouse fixture redirects. Bypassing it
        # would quietly take that protection away from every router test.
        log = explicit if explicit is not None and not explicit.is_the_real_log() else None

        if log is None and self._writes_to_an_isolated_store() and audit_log_module.get_audit_log().is_the_real_log():
            # The leak itself: a temporary record store paired with the
            # permanent log. Refuse rather than append.
            raise audit_log_module.RealAuditLogWriteBlocked(
                f"Refusing to append a test/temporary store's audit entry to the real "
                f"audit log. The record store is {self._path}, which is outside the real "
                f"data directory, but the audit log is the real one. Build the store with "
                f"PortalStore.for_paths(PortalPaths.under(tmp), ...) so the audit log is "
                f"isolated too, or pass audit_log_dir= explicitly."
            )

        # Always through record_decision, never log.append: the entry
        # shape then has one definition, and the many tests that patch
        # record_decision to inspect its arguments still see every write.
        # `log` is passed only when there is one, so a stand-in that
        # predates the parameter keeps the signature it was written for.
        kwargs: dict[str, Any] = {"extra": extra}
        if log is not None:
            kwargs["log"] = log
        audit_log_module.record_decision(self.module, key, action, actor or "unknown", **kwargs)

    def _changed_fields(self, before: dict, after: dict) -> list[str]:
        """Names only. A changed customer name is reported as
        "client_name", never as the name itself."""
        keys = set(before) | set(after)
        return sorted(k for k in keys if before.get(k) != after.get(k) and not k.startswith(("created_", "last_edited", "updated_")))

    @staticmethod
    def safe_audit_payload(record: dict) -> dict:
        """The subset of a record that may appear in a log line. Used by
        callers that audit something this store did not write."""
        return {k: v for k, v in record.items() if k not in _NEVER_AUDIT}

    # -------------------------------------------------------------- read
    def key_of(self, record: dict) -> str:
        """Always stripped. A whitespace-only key is truthy in Python, so
        without this "   " passed the required check and became a record
        with a blank-looking number that nothing could ever look up."""
        return str(record.get(self.key_field, "") or "").strip()

    def all_records(self, role: str) -> list[dict[str, Any]]:
        require_read(self.module, role)
        return self._read()

    def get(self, key: str, role: str) -> dict[str, Any]:
        require_read(self.module, role)
        for record in self._read():
            if self.key_of(record) == key:
                return record
        raise RecordNotFoundError(f"{self.label} {key} was not found")

    def exists(self, key: str) -> bool:
        return any(self.key_of(r) == key for r in self._read())

    def find(self, key: str) -> dict[str, Any] | None:
        """Unchecked lookup, for a caller that is about to do its own
        permission-checked write and only needs to know whether the key is
        already taken (e.g. the invoice duplicate guard, which must report
        the existing record's details in its error message). Use get() for
        anything user-facing — that one enforces read access."""
        wanted = (key or "").strip()
        return next((r for r in self._read() if self.key_of(r) == wanted), None)

    # ------------------------------------------------------------- write
    def create(self, record: dict, *, role: str, actor: str) -> dict[str, Any]:
        require_write(self.module, role)
        key = self.key_of(record)
        if not key:
            raise ValueError(f"{self.label} is required")

        # Urgent fix, 2026-12-03: the whole read-check-write cycle must be
        # one critical section, or two near-simultaneous creates for the
        # same key can both pass the uniqueness check against the same
        # stale snapshot and the second write silently discards the
        # first's new record.
        with lock_for(self._path):
            records = self._read()
            if any(self.key_of(r) == key for r in records):
                # The bug this replaces: the old helpers overwrote instead.
                raise DuplicateKeyError(f"{self.label} {key} already exists")

            stamped = {
                **record,
                # Store the stripped key, so what is saved is exactly what
                # key_of() will match on later.
                self.key_field: key,
                "created_by": actor,
                "created_by_role": role,
                "owning_desk": OWNING_DESK[self.module],
                "created_at": self._now().strftime("%Y-%m-%d %H:%M"),
                "last_edited_by": actor,
            }
            records.append(stamped)
            self._write(records)
            self._audit("created", key, actor, changed=[], before=None, after=stamped)
        return stamped

    def update(self, key: str, record: dict, *, role: str, actor: str, new_key: str | None = None) -> dict[str, Any]:
        require_write(self.module, role)
        with lock_for(self._path):
            records = self._read()
            idx = next((i for i, r in enumerate(records) if self.key_of(r) == key), None)
            if idx is None:
                raise RecordNotFoundError(f"{self.label} {key} was not found")
            existing = records[idx]

            target_key = (new_key or key).strip()
            if target_key != key and any(self.key_of(r) == target_key for i, r in enumerate(records) if i != idx):
                raise DuplicateKeyError(f"{self.label} {target_key} already exists")

            merged = {
                **existing,
                **record,
                self.key_field: target_key,
                # Ownership never transfers on an edit — only who last touched
                # it changes. Same rule the quotation path follows.
                "created_by": existing.get("created_by", ""),
                "created_by_role": existing.get("created_by_role", ""),
                "owning_desk": existing.get("owning_desk", OWNING_DESK[self.module]),
                "created_at": existing.get("created_at", ""),
                "last_edited_by": actor,
                "updated_at": self._now().strftime("%Y-%m-%d %H:%M"),
            }
            changed = self._changed_fields(existing, merged)
            records[idx] = merged
            self._write(records)
            self._audit("updated", target_key, actor, changed=changed, before=existing, after=merged)
        return merged

    def set_status(self, key: str, status: str, *, role: str, actor: str, status_date: str | None = None) -> dict[str, Any]:
        """A status change is its own audited action, not a generic edit —
        Draft -> Final -> Awarded / Lost / Cancelled is the thing the desk
        actually reports on."""
        require_write(self.module, role)
        with lock_for(self._path):
            records = self._read()
            idx = next((i for i, r in enumerate(records) if self.key_of(r) == key), None)
            if idx is None:
                raise RecordNotFoundError(f"{self.label} {key} was not found")
            existing = records[idx]
            updated = {
                **existing,
                "status": status,
                "status_date": status_date or self._now().strftime("%Y-%m-%d"),
                "last_edited_by": actor,
                "updated_at": self._now().strftime("%Y-%m-%d %H:%M"),
            }
            records[idx] = updated
            self._write(records)
            self._audit("status_changed", key, actor, changed=["status"], before=existing, after=updated)
        return updated

    def delete(self, key: str, *, role: str, actor: str) -> None:
        require_write(self.module, role)
        with lock_for(self._path):
            records = self._read()
            remaining = [r for r in records if self.key_of(r) != key]
            if len(remaining) == len(records):
                raise RecordNotFoundError(f"{self.label} {key} was not found")
            self._write(remaining)
            self._audit("deleted", key, actor, changed=[], before=None, after=None)
