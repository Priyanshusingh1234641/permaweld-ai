"""(F) Team activity for the 7 PM report — md only.

WHAT THIS IS NOT. There is no screen monitoring, no keystroke logging,
no idle timer and no new tracking of any kind, by the owner's explicit
instruction. Every line below is derived from records the app ALREADY
writes for its own correctness: the hash-chained audit log
(`data/audit_log/audit_log.jsonl`) and the quotation follow-up store.
Nothing new is observed about anybody.

WHAT THE AUDIT LOG ACTUALLY RECORDS, which shapes every label here:

  - It records WRITES — a quotation created, an award edited, a status
    changed. It is not an attendance record. A desk with no line today
    did no *audited write*; that is not the same as doing no work, and
    the section says so rather than implying someone was idle.
  - `login.code_sent` is an OTP being SENT, not a successful login. It is
    reported as "login code sent", never as "logged in" — the log has no
    record of whether the code was then used.
  - The actor string is `username (role) - Person`, e.g.
    "desk2 (desk2) - Mani". Older entries are a bare username or a bare
    name, so parsing has to tolerate all three shapes and must never
    invent a desk for an actor it cannot place.

Pure functions, no I/O — the same convention as
business_report_digest.py, so the caller supplies already-read records
and the tests need no store.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Iterable

#: "desk2 (desk2) - Mani" -> USERNAME (ROLE) - person.
#: The order matters and is easy to get backwards: for desk1/desk2/desk3
#: the username and the role are the same word, so a parser with them
#: swapped looks correct on every desk entry and silently fails on the
#: one actor where they differ — "test_qa (md) - QA", which read as role
#: "test_qa" and vanished from the report instead of appearing under MD.
#: Found exactly that way against the real log.
_ACTOR = re.compile(r"^\s*([A-Za-z0-9_]+)\s*\(\s*([A-Za-z0-9_]+)\s*\)\s*(?:-\s*(.*))?$")

#: Actions worth reporting to the MD, grouped as he asked for them.
#: Anything not listed is counted under "other recorded actions" rather
#: than being dropped — a silently ignored action class is how a report
#: starts under-reporting without anyone noticing.
ACTION_GROUPS: dict[str, tuple[str, ...]] = {
    "quotations_created": ("quotation.created",),
    "quotations_saved": ("quotation.saved",),
    "quotations_edited": ("quotation.updated", "quotation.number_changed", "quotation.status_changed"),
    "quotation_pdfs": ("quotation.pdf_generated",),
    "awards_created": ("awarded.created",),
    "awards_edited": ("awarded.updated",),
    "invoices_created": ("sales.created",),
    "payments_recorded": ("outstanding.payment_recorded", "payment.recorded"),
    "login_codes_sent": ("login.code_sent",),
}

GROUP_LABELS: dict[str, str] = {
    "quotations_created": "quotations created",
    "quotations_saved": "quotations saved",
    "quotations_edited": "quotation edits",
    "quotation_pdfs": "quotation PDFs generated",
    "awards_created": "award entries created",
    "awards_edited": "award entries edited",
    "invoices_created": "sales invoices created",
    "payments_recorded": "payments recorded",
    "login_codes_sent": "login codes sent",
}

#: Administrative actions by the system/owner account. Real, audited, and
#: deliberately kept OUT of the per-desk counts: they are not desk work,
#: and mixing them in would make "system (Priyanshu)" look like the
#: busiest desk in the company every single day.
_ADMIN_PREFIXES = ("user.", "person.", "audit.", "data.")

DESK_NAMES: dict[str, str] = {
    "desk1": "Desk 1 — Sales",
    "desk2": "Desk 2 — Tender",
    "desk3": "Desk 3 — Accounts",
    "desk4": "Desk 4 — Stock",
    "md": "MD",
}


def parse_actor(actor: str | None) -> dict[str, str | None]:
    """(role, username, person) from an audit actor string.

    Three real shapes, all present in the live log:
      "desk2 (desk2) - Mani"  -> username desk2, role desk2, person Mani
      "test_qa (md) - QA"     -> username test_qa, role md, person QA
      "desk1"                 -> username desk1, role desk1 (it IS a role name)
      "Raghavendra"           -> person only; role unknown, NOT guessed

    The bracketed word is the ROLE, not the username — see _ACTOR.

    A name that is not a known role is never assigned one. Attributing a
    person to the wrong desk in a report the MD reads would be worse than
    listing them as unattributed.
    """
    text = (actor or "").strip()
    if not text:
        return {"role": None, "username": None, "person": None, "display": "unknown"}

    match = _ACTOR.match(text)
    if match:
        username, role, person = match.group(1), match.group(2), (match.group(3) or "").strip()
        role_key = role.lower()
        return {
            "role": role_key if role_key in DESK_NAMES else None,
            "username": username,
            "person": person or None,
            "display": person or username,
        }

    lowered = text.lower()
    if lowered in DESK_NAMES:
        return {"role": lowered, "username": text, "person": None, "display": text}
    return {"role": None, "username": None, "person": text, "display": text}


def _group_of(action: str) -> str | None:
    for group, actions in ACTION_GROUPS.items():
        if action in actions:
            return group
    return None


def _is_admin(action: str) -> bool:
    return action.startswith(_ADMIN_PREFIXES)


def build_team_activity(
    audit_entries: Iterable[dict[str, Any]],
    *,
    for_date: str,
    quotation_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Per-desk activity for one calendar date (ISO 'YYYY-MM-DD').

    `audit_entries` is the raw list from the audit log. Filtering happens
    here on the entry's own UTC timestamp prefix — the log stores UTC, so
    a date boundary is approximate for an IST evening report and the
    result says so rather than silently shifting the window.
    """
    per_desk: dict[str, Counter] = defaultdict(Counter)
    per_person: dict[str, Counter] = defaultdict(Counter)
    unattributed: Counter = Counter()
    other_actions: Counter = Counter()
    admin_actions = 0
    total_today = 0

    for entry in audit_entries:
        stamp = str(entry.get("timestamp") or "")
        if not stamp.startswith(for_date):
            continue
        total_today += 1
        action = str(entry.get("action") or "")
        if _is_admin(action):
            admin_actions += 1
            continue

        actor = parse_actor(entry.get("actor"))
        group = _group_of(action)
        if group is None:
            other_actions[action] += 1
            continue

        if actor["role"]:
            per_desk[actor["role"]][group] += 1
            if actor["person"]:
                per_person[f"{actor['person']} ({DESK_NAMES[actor['role']]})"][group] += 1
        else:
            unattributed[group] += 1

    pending = _pending_items(quotation_status or {})

    return {
        "for_date": for_date,
        "audit_entries_on_date": total_today,
        "admin_actions_excluded": admin_actions,
        "desks": {
            role: {
                "label": DESK_NAMES[role],
                "counts": dict(counts),
                "total": sum(counts.values()),
            }
            for role, counts in sorted(per_desk.items())
        },
        "people": {
            name: {"counts": dict(counts), "total": sum(counts.values())}
            for name, counts in sorted(per_person.items())
        },
        "unattributed": dict(unattributed),
        "other_recorded_actions": dict(other_actions),
        "pending": pending,
        "basis": (
            "From the app's own audit log and quotation follow-up store only — no screen, "
            "keystroke or idle tracking of any kind. The log records WRITES, not attendance: "
            "a desk with no line below made no audited change today, which is not the same "
            "as doing no work. Timestamps are UTC, so an evening IST report may place a late "
            "entry on the next date."
        ),
    }


def _pending_items(quotation_status: dict[str, Any]) -> dict[str, Any]:
    """Pending work from the quotation follow-up store.

    Only statuses the store genuinely holds are counted. An EXPIRED
    quotation is a real pending item — it passed its validity with no
    recorded response — and is attributed to the desk that owns
    quotations rather than to the system account that marked it.
    """
    by_status: Counter = Counter()
    expired: list[dict[str, Any]] = []
    for key, record in (quotation_status or {}).items():
        if not isinstance(record, dict):
            continue
        status = str(record.get("status") or "UNKNOWN").upper()
        by_status[status] += 1
        if status == "EXPIRED":
            expired.append({
                "quote_no": record.get("quote_no") or key,
                "updated_at": record.get("updated_at"),
                "note": record.get("notes"),
            })
    expired.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return {
        "quotation_status_counts": dict(by_status),
        "expired_quotations": len(expired),
        "top_3_expired": expired[:3],
    }


def build_team_activity_section(activity: dict[str, Any]) -> list[str]:
    """The report lines. Plain language — the MD's brief asks for simple
    wording for readers who are not technical."""
    lines: list[str] = []
    desks = activity.get("desks") or {}
    people = activity.get("people") or {}

    if not desks and not people:
        lines.append(
            f"No audited desk activity recorded on {activity.get('for_date')}. "
            "This means no quotation, award or invoice was created or edited — "
            "it is not an attendance record."
        )
    else:
        for role, info in desks.items():
            parts = [
                f"{count} {GROUP_LABELS.get(group, group)}"
                for group, count in sorted(info["counts"].items(), key=lambda kv: -kv[1])
                if count
            ]
            lines.append(f"{info['label']}: " + (", ".join(parts) if parts else "nothing recorded"))

        for name, info in people.items():
            parts = [
                f"{count} {GROUP_LABELS.get(group, group)}"
                for group, count in sorted(info["counts"].items(), key=lambda kv: -kv[1])
                if count
            ]
            if parts:
                lines.append(f"  {name}: " + ", ".join(parts))

    unattributed = activity.get("unattributed") or {}
    if unattributed:
        total = sum(unattributed.values())
        lines.append(
            f"{total} recorded action(s) could not be attributed to a desk — the audit entry "
            "names a person without a role. Not assigned to a desk by guesswork."
        )

    other = activity.get("other_recorded_actions") or {}
    if other:
        lines.append(
            f"{sum(other.values())} other recorded action(s): "
            + ", ".join(f"{action} x{count}" for action, count in sorted(other.items()))
        )

    pending = activity.get("pending") or {}
    expired = pending.get("expired_quotations") or 0
    if expired:
        tops = ", ".join(str(item["quote_no"]) for item in pending.get("top_3_expired", []))
        lines.append(
            f"PENDING: {expired} quotation(s) past validity with no recorded response"
            + (f" — oldest three to chase: {tops}" if tops else "")
        )
    else:
        lines.append("PENDING: no quotations are past validity without a response.")

    admin = activity.get("admin_actions_excluded") or 0
    if admin:
        lines.append(
            f"({admin} administrative action(s) by the system/owner account are excluded from "
            "the desk counts above — they are not desk work.)"
        )

    return lines
