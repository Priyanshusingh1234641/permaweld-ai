"""Sarvam credit monitor — so voice never stops silently.

Owner request, 2026-12-14: "warn me (dashboard banner + email) when the
Sarvam credit balance is low or a TTS call fails with an out-of-credits
error, so voice doesn't silently stop."

TWO SIGNALS, AND THEY ARE NOT EQUALLY GOOD. Keeping them apart is the
honest part of this module.

1. EXHAUSTED — certain, and the one that matters. Sarvam returned a
   wallet error (HTTP 402 `insufficient_quota_error`, or the 429
   `seat_budget_exhausted_error`). This is Sarvam itself saying the
   money ran out. No guesswork. It arrives only AFTER voice has already
   failed once, which is why signal 2 exists at all.

2. LOW — an ESTIMATE, and labelled as one everywhere it is shown.
   **Sarvam has no API that returns a credit balance** (verified
   2026-12-14 against docs.sarvam.ai/api/platform/billing: the balance
   lives on the dashboard at Settings -> Billing as "Credits Left", and
   the documented endpoints do not expose it). So this cannot be read;
   it can only be projected from what we ourselves have spent since a
   balance the owner read off that dashboard and recorded here.

   That projection is wrong the moment anything else in the organisation
   spends from the same pool — and Sarvam's billing is organisation-wide,
   one balance shared by every workspace, API key and product. So it is
   an upper bound on what is left, never a measurement, and the banner
   says so in those words.

WHY NOT JUST POLL AND ALERT EVERY TIME. An out-of-credits condition
persists until a human tops up, so the naive version emails on every
single TTS call for as long as it lasts. This module alerts on a STATE
CHANGE only — the same discipline scripts/health_monitor.py already uses
(its `alerted_down` flag), and the reason that monitor can poll every
five minutes without becoming unreadable.

NOTHING HERE SENDS ON ITS OWN. `note_failure()` and `snapshot()` are
pure state; the caller decides whether to deliver. Delivery goes through
agent_core.notifications.live_send_gate like every other real-send path
in this app, so a disabled gate routes to the TEST MODE outbox instead of
going out.
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

#: CLAUDE.md requires every store to have an override so a test can be
#: pointed away from the real data/ directory rather than trusting that
#: it happens not to write. voice_tts.py's `_note_tts_outcome()` calls
#: this monitor on the request path, so ANY test that exercises the TTS
#: endpoint can reach it — the override is what makes that safe by
#: construction instead of by luck.
STORE_DIR_ENV = "SARVAM_CREDIT_STORE_DIR"
DEFAULT_STORE_FILE = "sarvam_credit_state.json"


def default_store_dir() -> Path:
    override = (os.getenv(STORE_DIR_ENV) or "").strip()
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2] / "data" / "agent_reports"

#: Official pay-as-you-go rate for bulbul:v4-flash, Rs 1.00 per 1,000
#: characters (reference/GENERATIVE_VOICE_PLAN.md §4b, re-verified against
#: sarvam.ai/api-pricing). Overridable because a plan change makes the
#: constant wrong and a wrong constant here produces a confidently wrong
#: rupee figure, which is worse than no figure.
DEFAULT_RATE_INR_PER_1K_CHARS = 1.0

#: Warn when the ESTIMATE drops below this. Deliberately generous: the
#: estimate is an upper bound, so the real balance can be lower, and the
#: cost of warning early is one email.
DEFAULT_LOW_BALANCE_INR = 200.0

STATUS_OK = "ok"
STATUS_LOW = "low"
STATUS_EXHAUSTED = "exhausted"
STATUS_UNKNOWN = "unknown"

#: Shown verbatim on the banner and in the email. One wording, one place
#: — the same rule the Contribution page's coverage line follows.
UNKNOWN_NOTE = (
    "Sarvam credit balance is not being tracked. Sarvam has no API that "
    "reports it, so read \"Credits Left\" at Settings -> Billing and set "
    "SARVAM_CREDIT_BALANCE_INR (and SARVAM_CREDIT_BALANCE_AS_OF, "
    "YYYY-MM-DD) to turn the low-balance warning on. The out-of-credits "
    "alert works without this."
)

EXHAUSTED_NOTE = (
    "Sarvam has refused a text-to-speech call because the credit balance "
    "is empty. Voice has stopped and will not recover on its own — "
    "retrying does not help. Top up at Settings -> Billing; calls resume "
    "immediately, with no key change or redeploy."
)


def _estimate_note(remaining: float, as_of: str) -> str:
    return (
        f"Estimated Sarvam credit left: about Rs {remaining:,.0f}. This is an "
        f"ESTIMATE, not a reading — Sarvam publishes no balance API. It is "
        f"the Rs figure recorded from the dashboard on {as_of}, minus what "
        f"this app has spent on speech since then. Anything else in the "
        f"organisation spending from the same credit pool is invisible "
        f"here, so the real balance can only be LOWER than this."
    )


@dataclass
class _State:
    """Only the alerting state is persisted — never any spoken text."""

    status: str = STATUS_UNKNOWN
    alerted_status: str | None = None
    last_failure_at: str | None = None
    last_failure_reason: str | None = None
    failure_count: int = 0
    last_alert_sent_at: str | None = None
    first_seen_exhausted_at: str | None = None
    history: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "_State":
        return cls(
            status=data.get("status", STATUS_UNKNOWN),
            alerted_status=data.get("alerted_status"),
            last_failure_at=data.get("last_failure_at"),
            last_failure_reason=data.get("last_failure_reason"),
            failure_count=int(data.get("failure_count", 0)),
            last_alert_sent_at=data.get("last_alert_sent_at"),
            first_seen_exhausted_at=data.get("first_seen_exhausted_at"),
            history=list(data.get("history") or []),
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _env_float(name: str, default: float | None) -> float | None:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return float(raw.strip())
    except ValueError:
        return default


class SarvamCreditMonitor:
    """Thread-safe, disk-persisted, same shape as SarvamTelemetry beside
    it (atomic write, lazy load, lock) — a credit alert that forgets it
    already fired every time uvicorn restarts would email on every
    restart."""

    def __init__(
        self,
        store_dir: Path | str | None = None,
        store_file: str = DEFAULT_STORE_FILE,
        telemetry: Any | None = None,
    ) -> None:
        # Resolved in the body, never as a parameter default: a default
        # is bound once at import time, so a test's env override would
        # silently not apply — the same double-binding trap
        # analytics_store/build.py's get_connection() documents.
        self._store_dir = Path(store_dir) if store_dir is not None else default_store_dir()
        self._store_file = store_file
        self._lock = threading.Lock()
        self._state: _State | None = None
        self._telemetry = telemetry

    @property
    def _path(self) -> Path:
        return self._store_dir / self._store_file

    def _load(self) -> None:
        if self._state is not None:
            return
        if self._path.exists():
            try:
                with open(self._path, encoding="utf-8") as f:
                    self._state = _State.from_dict(json.load(f))
                return
            except (json.JSONDecodeError, OSError, KeyError, TypeError):
                pass
        self._state = _State()

    def _persist(self) -> None:
        self._store_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self._path.with_suffix(".tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self._state.to_dict(), f, indent=2, ensure_ascii=False)
        tmp_path.replace(self._path)

    # ---------------------------------------------------------------
    # Signal 2 — the estimate
    # ---------------------------------------------------------------
    def _spend_since(self, since: date) -> float:
        """Rupees this app has spent on Sarvam speech since `since`.

        Reads SarvamTelemetry's own per-day character totals — the
        existing store, not a second tally that could disagree with it.
        """
        telemetry = self._telemetry
        if telemetry is None:
            from agent_core.integrations.sarvam_telemetry import get_sarvam_telemetry

            telemetry = get_sarvam_telemetry()
        rate = _env_float("SARVAM_RATE_INR_PER_1K_CHARS", DEFAULT_RATE_INR_PER_1K_CHARS)
        try:
            with telemetry._lock:  # noqa: SLF001 — same package, same author, documented contract
                telemetry._load()  # noqa: SLF001
                days = dict(telemetry._days or {})  # noqa: SLF001
        except Exception:  # noqa: BLE001 — a store glitch must not break the banner
            return 0.0
        characters = 0
        for key, usage in days.items():
            try:
                if date.fromisoformat(key) >= since:
                    characters += int(getattr(usage, "characters", 0))
            except (ValueError, TypeError):
                continue
        return (characters / 1000.0) * (rate or DEFAULT_RATE_INR_PER_1K_CHARS)

    def estimate(self) -> dict[str, Any]:
        """The low-balance estimate, or an explicit "not tracked"."""
        balance = _env_float("SARVAM_CREDIT_BALANCE_INR", None)
        as_of_raw = (os.getenv("SARVAM_CREDIT_BALANCE_AS_OF") or "").strip()
        if balance is None or not as_of_raw:
            return {"tracked": False, "note": UNKNOWN_NOTE}
        try:
            as_of = date.fromisoformat(as_of_raw)
        except ValueError:
            return {
                "tracked": False,
                "note": (
                    f"SARVAM_CREDIT_BALANCE_AS_OF is not a YYYY-MM-DD date "
                    f"({as_of_raw!r}), so the balance estimate is off. " + UNKNOWN_NOTE
                ),
            }
        spent = self._spend_since(as_of)
        remaining = balance - spent
        threshold = _env_float("SARVAM_LOW_BALANCE_INR", DEFAULT_LOW_BALANCE_INR)
        return {
            "tracked": True,
            "is_estimate": True,
            "recorded_balance_inr": round(balance, 2),
            "recorded_as_of": as_of.isoformat(),
            "spent_since_inr": round(spent, 2),
            "estimated_remaining_inr": round(remaining, 2),
            "low_threshold_inr": threshold,
            "is_low": remaining <= (threshold or DEFAULT_LOW_BALANCE_INR),
            "note": _estimate_note(remaining, as_of.isoformat()),
        }

    # ---------------------------------------------------------------
    # Signal 1 — the certain one
    # ---------------------------------------------------------------
    def note_failure(self, reason: str) -> dict[str, Any]:
        """Record a TTS failure. Returns the snapshot, including whether
        this call is the one that should raise an alert.

        Only a WALLET reason moves the status. A rate limit or a
        transport blip is not a credit problem and must not be reported
        as one — crying wolf about billing is how a real billing alert
        stops being read.
        """
        from agent_core.integrations.sarvam_tts_client import REASON_OUT_OF_CREDITS

        if reason != REASON_OUT_OF_CREDITS:
            return self.snapshot()
        with self._lock:
            self._load()
            self._state.failure_count += 1
            self._state.last_failure_at = _now()
            self._state.last_failure_reason = reason
            if self._state.status != STATUS_EXHAUSTED:
                self._state.first_seen_exhausted_at = _now()
            self._state.status = STATUS_EXHAUSTED
            self._persist()
        return self.snapshot()

    def note_recovery(self) -> None:
        """A successful call proves credits exist again. Clears the
        exhausted state so the next exhaustion alerts afresh."""
        with self._lock:
            self._load()
            if self._state.status != STATUS_EXHAUSTED and self._state.alerted_status is None:
                return
            self._state.status = STATUS_OK
            self._state.alerted_status = None
            self._state.first_seen_exhausted_at = None
            self._state.failure_count = 0
            self._persist()

    def mark_alerted(self, status: str) -> None:
        with self._lock:
            self._load()
            self._state.alerted_status = status
            self._state.last_alert_sent_at = _now()
            self._state.history = (self._state.history + [{"status": status, "at": _now()}])[-20:]
            self._persist()

    # ---------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        """Everything the banner and the emailer need. Never raises."""
        with self._lock:
            self._load()
            state = _State.from_dict(self._state.to_dict())
        estimate = self.estimate()

        if state.status == STATUS_EXHAUSTED:
            status, headline, note = STATUS_EXHAUSTED, "Voice has stopped — Sarvam credits are empty", EXHAUSTED_NOTE
        elif estimate.get("tracked") and estimate.get("is_low"):
            status = STATUS_LOW
            headline = f"Sarvam credits running low — about Rs {estimate['estimated_remaining_inr']:,.0f} left (estimate)"
            note = estimate["note"]
        elif estimate.get("tracked"):
            status, headline, note = STATUS_OK, "Sarvam credits OK", estimate["note"]
        else:
            status, headline, note = STATUS_UNKNOWN, "Sarvam credit balance not tracked", estimate["note"]

        # An alert is due when the status is worth telling someone about
        # AND it is not the status we already told them about.
        should_alert = status in (STATUS_EXHAUSTED, STATUS_LOW) and state.alerted_status != status
        return {
            "status": status,
            "headline": headline,
            "note": note,
            "should_alert": should_alert,
            "already_alerted_for": state.alerted_status,
            "last_failure_at": state.last_failure_at,
            "last_failure_reason": state.last_failure_reason,
            "failure_count": state.failure_count,
            "first_seen_exhausted_at": state.first_seen_exhausted_at,
            "last_alert_sent_at": state.last_alert_sent_at,
            "estimate": estimate,
            "checked_at": _now(),
        }

    def reset(self) -> None:
        """Test helper — drops the in-memory view only."""
        self._state = None


_MONITOR: SarvamCreditMonitor | None = None


def get_sarvam_credit_monitor() -> SarvamCreditMonitor:
    global _MONITOR
    if _MONITOR is None:
        _MONITOR = SarvamCreditMonitor()
    return _MONITOR


# -------------------------------------------------------------------
# Delivery
# -------------------------------------------------------------------
# Deliberately NOT called from the TTS request path. An SMTP round trip
# inside a speech request would add seconds to a voice turn, and an
# out-of-credits condition lasts until a human tops up, so the request
# path would try to send on every call for as long as it lasts. The TTS
# path only does the cheap local `note_failure()` write; health_monitor.py
# (already running every 5 minutes, already holding the one gated
# sender) does the emailing.


def build_alert_email(snapshot: dict[str, Any]) -> tuple[str, str]:
    """(subject, html_body) for the current state. Pure — sends nothing."""
    status = snapshot["status"]
    est = snapshot.get("estimate") or {}
    if status == STATUS_EXHAUSTED:
        subject = "Permaweld: voice has STOPPED — Sarvam credits are empty"
        lead = (
            "<p style='font-size:15px'><b>Text-to-speech is failing.</b> Sarvam has "
            "refused a call because the organisation's credit balance is empty.</p>"
        )
        action = (
            "<p><b>What to do:</b> top up at Sarvam &rarr; Settings &rarr; Billing. "
            "Calls resume immediately — no API key change and no redeploy. "
            "Retrying without a top-up will not help.</p>"
        )
    else:
        subject = "Permaweld: Sarvam credits running low (estimate)"
        lead = f"<p style='font-size:15px'><b>{snapshot['headline']}</b></p>"
        action = (
            "<p><b>What to do:</b> check the real figure at Sarvam &rarr; Settings "
            "&rarr; Billing (\"Credits Left\") and top up if it is genuinely low. "
            "Voice is still working right now.</p>"
        )

    rows = [
        ("Status", status),
        ("First seen", snapshot.get("first_seen_exhausted_at") or snapshot.get("checked_at")),
        ("Failed TTS calls since", str(snapshot.get("failure_count", 0))),
    ]
    if est.get("tracked"):
        rows += [
            ("Balance recorded from dashboard", f"Rs {est['recorded_balance_inr']:,.2f} on {est['recorded_as_of']}"),
            ("Spent on speech since then", f"Rs {est['spent_since_inr']:,.2f}"),
            ("Estimated remaining", f"Rs {est['estimated_remaining_inr']:,.2f}"),
        ]
    table = "".join(
        f"<tr><td style='padding:4px 10px 4px 0;color:#555'>{k}</td>"
        f"<td style='padding:4px 0'><b>{v}</b></td></tr>"
        for k, v in rows
    )
    body = (
        f"{lead}{action}"
        f"<table style='font-size:14px;margin-top:8px'>{table}</table>"
        f"<p style='font-size:12px;color:#666;margin-top:14px'>{snapshot['note']}</p>"
    )
    return subject, body


def check_and_alert(send_email_fn: Any | None = None, monitor: SarvamCreditMonitor | None = None) -> dict[str, Any]:
    """Read the state and email on a STATE CHANGE only.

    Returns the snapshot with `alert_sent` added. Never raises: this runs
    inside health_monitor.py's poll, and a credit-check failure must not
    take the service monitor down with it.
    """
    monitor = monitor or get_sarvam_credit_monitor()
    try:
        snapshot = monitor.snapshot()
    except Exception as exc:  # noqa: BLE001
        return {"status": STATUS_UNKNOWN, "alert_sent": False, "error": f"{type(exc).__name__}: {exc}"}

    snapshot["alert_sent"] = False
    if not snapshot.get("should_alert"):
        return snapshot

    if send_email_fn is None:
        from alerts.alert_agent import AlertAgent

        send_email_fn = AlertAgent().send_email

    subject, body = build_alert_email(snapshot)
    try:
        sent = bool(send_email_fn(subject, body))
    except Exception:  # noqa: BLE001 — a failed send must not break the poll
        sent = False
    snapshot["alert_sent"] = sent
    if sent:
        # Only mark it told once it actually went out, so a blocked or
        # failed send retries on the next poll instead of being silently
        # swallowed — the same correction health_monitor.py makes for a
        # cooldown-suppressed candidate.
        monitor.mark_alerted(snapshot["status"])
    return snapshot
