"""MASTER TASK v3, Parts 4/6/8 — TEST MODE notification outbox.

HARD SAFETY RULE (the owner's own words): "NOTHING is sent to the MD,
customers or anyone: all emails/WhatsApp/SMS in TEST MODE only (write to
a local outbox folder / log). No live SMTP sending. No customer
contact."

This module is the ONE place every new notification this session builds
(stock alerts, MD briefing, daily business report, collections/tender
drafts) goes through. It NEVER imports or calls `report_sender.
send_email_with_pdf`, `utils.whatsapp_sender.send_whatsapp`, or any other
real sender — structurally, not behind a flag that could be
misconfigured or bypassed. Every call here ALWAYS writes to the local
outbox (`data/_test_outbox/<channel>.json`, append-only, same anchoring
pattern as every other local store in this codebase) and returns a
preview-shaped result — never a real send confirmation.

Pre-existing real senders (`report_sender.py`, `utils/whatsapp_sender.py`,
`fastapi_service/routers/notifications.py`'s `/send-email`/`/send-
whatsapp`) are untouched by this module and remain capable of a REAL
send if called directly — this module does not disable them, it simply
is never wired to call them. Nothing built on top of this module in
this session's own work (Parts 4/6/8) ever reaches them.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

Channel = Literal["email", "whatsapp", "sms"]

DEFAULT_OUTBOX_DIR = Path(__file__).resolve().parents[2] / "data" / "_test_outbox"


def _outbox_path(channel: Channel, outbox_dir: Path | str | None) -> Path:
    base = Path(outbox_dir) if outbox_dir is not None else DEFAULT_OUTBOX_DIR
    return base / f"{channel}.json"


def _read_all(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    try:
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError):
        return []
    return raw if isinstance(raw, list) else []


def send_test_mode(
    channel: Channel,
    to: str | list[str],
    subject: str | None,
    body: str,
    source: str,
    attachment_name: str | None = None,
    outbox_dir: Path | str | None = None,
    reason: str | None = None,
) -> dict[str, Any]:
    """Records one notification to the TEST MODE outbox. Never sends
    anything real, regardless of `channel`. `source` names the feature
    that queued this (e.g. "stock_alert", "md_briefing",
    "daily_business_report") so the preview page can group/filter.
    `reason` (optional) distinguishes WHY this was blocked instead of
    sent — e.g. "blocked: live send disabled" or "blocked: not in
    allowlist" (agent_core/notifications/live_send_gate.py) — left as
    None for callers that don't track a specific reason.
    `outbox_dir` is injectable for tests; defaults to the real local
    outbox. Returns the stored record (including a generated `id`)."""
    if channel not in ("email", "whatsapp", "sms"):
        raise ValueError(f"channel must be one of ('email', 'whatsapp', 'sms'), got {channel!r}")

    path = _outbox_path(channel, outbox_dir)
    path.parent.mkdir(parents=True, exist_ok=True)

    records = _read_all(path)
    record = {
        "id": uuid.uuid4().hex,
        "queued_at": datetime.now(timezone.utc).isoformat(),
        "channel": channel,
        "to": to if isinstance(to, list) else [to],
        "subject": subject,
        "body": body,
        "attachment_name": attachment_name,
        "source": source,
        "mode": "TEST_MODE",  # never anything else — this module has no live-send code path at all
        "reason": reason,
    }
    records.append(record)

    tmp_path = path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, default=str)
    tmp_path.replace(path)

    return record


def list_outbox(channel: Channel | None = None, limit: int = 50, outbox_dir: Path | str | None = None) -> list[dict[str, Any]]:
    """Most-recent-first, read-only, across one channel or all three.
    Never raises on a missing/corrupt file — returns [] honestly."""
    base = Path(outbox_dir) if outbox_dir is not None else DEFAULT_OUTBOX_DIR
    channels: tuple[Channel, ...] = (channel,) if channel else ("email", "whatsapp", "sms")
    all_records: list[dict[str, Any]] = []
    for ch in channels:
        all_records.extend(_read_all(base / f"{ch}.json"))
    all_records.sort(key=lambda r: r.get("queued_at", ""), reverse=True)
    return all_records[:limit]
