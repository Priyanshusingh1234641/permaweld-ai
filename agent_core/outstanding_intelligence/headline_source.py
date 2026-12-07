"""The ONE setting that decides which outstanding figure is the headline.

Owner instruction, 2026-12-07:

    Until our accountant confirms: make the HEADLINE outstanding figure
    the Tally Balance Sheet ledger balance (Sundry Debtors Rs
    1,22,96,036.68 / Sundry Creditors Rs 17,62,601.65) on every page,
    dashboard, PermaBot and the daily report. Keep bill-wise as the
    detail (party-wise bills + ageing) ... Make the headline source a
    single setting so I can switch it after the accountant replies.

WHY THERE IS A CHOICE AT ALL

Tally reports two different answers to "what do customers owe us", and
they disagree. Measured live 2026-12-06:

                       bill register        Balance Sheet       difference
    Receivables   Rs 1,23,89,053.08    Rs 1,22,96,036.68      Rs 93,016.40  (0.76%)
    Payables      Rs    88,58,383.32   Rs    17,62,601.65   Rs 70,95,781.67  (402%)

Neither is wrong as such — the bill register lists every bill still open,
the Balance Sheet shows each ledger's net closing balance. They diverge
when a payment is posted on-account without being allocated against a
specific bill: the ledger balance drops, the bill stays open. That is a
Tally data-entry matter for the accountant to settle, not something this
app should decide by quietly preferring whichever number looks better.

So the headline is a SETTING, and the other figure is always shown beside
it with the difference spelled out. Both come straight from Tally; this
module only decides which one is the big number.

HOW TO SWITCH IT

Either, in order of precedence:

  1. the environment variable OUTSTANDING_HEADLINE_SOURCE, set to
     "ledger_balance" or "bill_wise" — wins over everything, intended for
     a deployment-level override;
  2. data/outstanding_intelligence/headline_source.json, written by
     set_headline_source() (md-only, audited) — the normal way to change
     it, no restart, no .env edit;
  3. the DEFAULT below.

DEFAULT_HEADLINE_SOURCE is LEDGER_BALANCE as of 2026-12-07, per the
instruction above. Change the default only when the decision itself
changes permanently; for a reversible choice use set_headline_source().
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LEDGER_BALANCE = "ledger_balance"
BILL_WISE = "bill_wise"
VALID_SOURCES = (LEDGER_BALANCE, BILL_WISE)

# Owner decision, 2026-12-07 — "Until our accountant confirms". The
# Balance Sheet ledger balance is the headline; bill-wise is the detail.
DEFAULT_HEADLINE_SOURCE = LEDGER_BALANCE

ENV_VAR = "OUTSTANDING_HEADLINE_SOURCE"

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "outstanding_intelligence"
DEFAULT_STORE_FILE = "headline_source.json"

# Human-readable labels, so a page, a PDF and a chat answer all describe
# the same choice in the same words.
SOURCE_LABELS: dict[str, str] = {
    LEDGER_BALANCE: "Tally Balance Sheet ledger balance",
    BILL_WISE: "Tally bill register (Bills Receivable / Bills Payable)",
}

SOURCE_EXPLANATIONS: dict[str, str] = {
    LEDGER_BALANCE: (
        "Each party ledger's net closing balance, as Tally's own Balance Sheet reports it. "
        "This is net of payments received on account, including any not yet allocated against "
        "a specific bill."
    ),
    BILL_WISE: (
        "The sum of every bill still open in Tally's bill register. This counts a bill in full "
        "until a payment is allocated against it, even if the money has already been received "
        "on account."
    ),
}


class UnauthorizedHeadlineSourceChangeError(Exception):
    """Raised when a non-md role tries to change the headline source.
    Same md-only convention as every other business-configuration store
    in this app (see collection_config_store.py)."""


@dataclass(frozen=True)
class HeadlineSourceSetting:
    source: str
    origin: str  # "environment" | "stored" | "default"
    changed_at: str | None = None
    changed_by: str | None = None
    note: str | None = None

    @property
    def label(self) -> str:
        return SOURCE_LABELS[self.source]

    @property
    def explanation(self) -> str:
        return SOURCE_EXPLANATIONS[self.source]

    @property
    def is_ledger_balance(self) -> bool:
        return self.source == LEDGER_BALANCE

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "label": self.label,
            "explanation": self.explanation,
            "origin": self.origin,
            "changed_at": self.changed_at,
            "changed_by": self.changed_by,
            "note": self.note,
            "other_source": BILL_WISE if self.source == LEDGER_BALANCE else LEDGER_BALANCE,
        }


_LOCK = threading.Lock()


def _store_path(store_dir: Path | str | None = None) -> Path:
    return Path(store_dir or DEFAULT_STORE_DIR) / DEFAULT_STORE_FILE


def _read_stored(store_dir: Path | str | None = None) -> dict[str, Any] | None:
    path = _store_path(store_dir)
    if not path.exists():
        return None
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:  # noqa: BLE001 — a corrupt setting file falls back to the default, never crashes a page
        return None
    if not isinstance(data, dict) or data.get("source") not in VALID_SOURCES:
        return None
    return data


def get_headline_source(store_dir: Path | str | None = None) -> HeadlineSourceSetting:
    """Which figure is the headline right now, and where that decision
    came from. Never raises — an unreadable or invalid setting degrades
    to the documented default rather than taking outstanding offline."""
    env_value = (os.getenv(ENV_VAR) or "").strip().lower()
    if env_value in VALID_SOURCES:
        return HeadlineSourceSetting(
            source=env_value,
            origin="environment",
            note=f"Set by the {ENV_VAR} environment variable, which overrides the stored setting.",
        )

    stored = _read_stored(store_dir)
    if stored:
        return HeadlineSourceSetting(
            source=stored["source"],
            origin="stored",
            changed_at=stored.get("changed_at"),
            changed_by=stored.get("changed_by"),
            note=stored.get("note"),
        )

    return HeadlineSourceSetting(
        source=DEFAULT_HEADLINE_SOURCE,
        origin="default",
        note="No explicit setting; using the documented default (owner decision, 2026-12-07).",
    )


def set_headline_source(
    source: str,
    role: str,
    changed_by: str = "",
    note: str | None = None,
    store_dir: Path | str | None = None,
) -> HeadlineSourceSetting:
    """Changes the headline source. md-only and audited, same as every
    other business-configuration change in this app — this decides which
    number the MD sees as THE outstanding figure, so it is not a
    preference anyone may flip."""
    if role != "md":
        raise UnauthorizedHeadlineSourceChangeError(
            f"role {role!r} is not authorized to change the outstanding headline source (md only)"
        )
    if source not in VALID_SOURCES:
        raise ValueError(f"source must be one of {VALID_SOURCES}, got {source!r}")

    changed_at = datetime.now(timezone.utc).isoformat()
    payload = {"source": source, "changed_at": changed_at, "changed_by": changed_by or role, "note": note}
    with _LOCK:
        path = _store_path(store_dir)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

    _audit_change(source, changed_by or role, note)
    return HeadlineSourceSetting(source=source, origin="stored", changed_at=changed_at, changed_by=changed_by or role, note=note)


def _audit_change(source: str, changed_by: str, note: str | None) -> None:
    """Appends to the EXISTING hash-chained audit log (agent_core/
    integrations/audit_log.py), the same one every other business
    configuration change in this app writes to. A logging failure must
    never fail the real setting change it describes."""
    try:
        from agent_core.integrations.audit_log import get_audit_log

        get_audit_log().append(
            actor=changed_by,
            action="outstanding.headline_source_changed",
            details={"source": source, "note": note},
        )
    except Exception:  # noqa: BLE001 — never block the change over its own audit line
        pass
