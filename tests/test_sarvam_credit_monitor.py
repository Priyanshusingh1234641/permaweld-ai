"""Sarvam credit monitor + out-of-credits classification.

Owner request, 2026-12-14: voice must not stop silently.

SAFE TO RUN: every test here uses tmp_path for the credit store and the
telemetry store, makes no network call, and sends no email (the sender is
injected). Nothing touches the real data/ directory — see CLAUDE.md's
rule on that.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from agent_core.integrations.sarvam_credit_monitor import (
    STATUS_EXHAUSTED,
    STATUS_LOW,
    STATUS_OK,
    STATUS_UNKNOWN,
    SarvamCreditMonitor,
    build_alert_email,
    check_and_alert,
)
from agent_core.integrations.sarvam_tts_client import (
    REASON_OUT_OF_CREDITS,
    REASON_RATE_LIMITED,
    classify_http_failure,
)


class _Resp:
    """Minimal stand-in for an httpx response. `read` mirrors the
    streaming case, where the body is not loaded until asked for."""

    def __init__(self, status_code: int, body: object | None = None, needs_read: bool = False):
        self.status_code = status_code
        self._body = body
        self._needs_read = needs_read
        self.read_called = False

    def read(self):
        self.read_called = True
        self._needs_read = False

    def json(self):
        if self._needs_read:
            raise RuntimeError("ResponseNotRead")
        if self._body is None:
            raise ValueError("no body")
        return self._body


def _err(code: str, message: str = "nope"):
    return {"error": {"message": message, "code": code}}


# ---------------------------------------------------------------------
# Classification — the half that was provably wrong before
# ---------------------------------------------------------------------
class TestClassification:
    def test_402_insufficient_quota_is_out_of_credits(self):
        reason, message = classify_http_failure(402, _Resp(402, _err("insufficient_quota_error")))
        assert reason == REASON_OUT_OF_CREDITS
        assert "Top up" in message

    def test_402_with_no_readable_body_still_out_of_credits(self):
        # Status alone is enough for 402 — a wallet problem either way.
        reason, _ = classify_http_failure(402, _Resp(402, None))
        assert reason == REASON_OUT_OF_CREDITS

    def test_429_seat_budget_exhausted_is_out_of_credits_not_rate_limit(self):
        """The subtle one. It arrives as 429, which looks transient, but
        Sarvam's own docs say this code needs a top-up."""
        reason, _ = classify_http_failure(429, _Resp(429, _err("seat_budget_exhausted_error")))
        assert reason == REASON_OUT_OF_CREDITS

    @pytest.mark.parametrize(
        "code",
        ["rate_limit_exceeded_error", "model_rate_limit_exceeded_error", "audio_duration_busy_error"],
    )
    def test_other_429_codes_stay_rate_limited(self, code):
        """A transient limit must NOT be reported as a billing problem —
        crying wolf about money is how a real billing alert stops being
        read."""
        reason, _ = classify_http_failure(429, _Resp(429, _err(code)))
        assert reason == REASON_RATE_LIMITED

    def test_429_with_unreadable_body_falls_back_to_rate_limited(self):
        reason, _ = classify_http_failure(429, _Resp(429, None))
        assert reason == REASON_RATE_LIMITED

    def test_streaming_response_body_is_read_before_parsing(self):
        """A streamed error response raises until .read() is called; the
        classifier must do that itself or every streamed 402 degrades to
        a generic error."""
        resp = _Resp(402, _err("insufficient_quota_error"), needs_read=True)
        reason, _ = classify_http_failure(402, resp)
        assert resp.read_called is True
        assert reason == REASON_OUT_OF_CREDITS

    def test_unrelated_status_is_a_plain_error(self):
        reason, _ = classify_http_failure(500, _Resp(500, None))
        assert reason == "error"

    def test_classifier_never_raises_on_a_hostile_body(self):
        class Exploding:
            status_code = 402

            def json(self):
                raise RuntimeError("boom")

        reason, _ = classify_http_failure(402, Exploding())
        assert reason == REASON_OUT_OF_CREDITS


# ---------------------------------------------------------------------
# Monitor state
# ---------------------------------------------------------------------
@pytest.fixture
def monitor(tmp_path, monkeypatch):
    for key in (
        "SARVAM_CREDIT_BALANCE_INR",
        "SARVAM_CREDIT_BALANCE_AS_OF",
        "SARVAM_LOW_BALANCE_INR",
        "SARVAM_RATE_INR_PER_1K_CHARS",
    ):
        monkeypatch.delenv(key, raising=False)
    return SarvamCreditMonitor(store_dir=tmp_path, store_file="credits.json")


class _FakeTelemetry:
    """Matches the attributes SarvamCreditMonitor._spend_since reads."""

    def __init__(self, days):
        import threading

        self._lock = threading.Lock()
        self._days = days

    def _load(self):
        return None


class _Day:
    def __init__(self, characters):
        self.characters = characters


class TestMonitorState:
    def test_starts_unknown_when_no_balance_is_recorded(self, monitor):
        snap = monitor.snapshot()
        assert snap["status"] == STATUS_UNKNOWN
        assert snap["should_alert"] is False, "an untracked balance is not an alert"
        assert "no API that reports it" in snap["note"]

    def test_a_rate_limit_does_not_move_the_status(self, monitor):
        snap = monitor.note_failure(REASON_RATE_LIMITED)
        assert snap["status"] != STATUS_EXHAUSTED
        assert snap["failure_count"] == 0

    def test_an_out_of_credits_failure_exhausts_and_alerts(self, monitor):
        snap = monitor.note_failure(REASON_OUT_OF_CREDITS)
        assert snap["status"] == STATUS_EXHAUSTED
        assert snap["should_alert"] is True
        assert snap["failure_count"] == 1

    def test_it_alerts_once_not_on_every_call(self, monitor):
        monitor.note_failure(REASON_OUT_OF_CREDITS)
        monitor.mark_alerted(STATUS_EXHAUSTED)
        for _ in range(5):
            snap = monitor.note_failure(REASON_OUT_OF_CREDITS)
        assert snap["status"] == STATUS_EXHAUSTED
        assert snap["should_alert"] is False, "an unresolved condition must not re-email every poll"
        assert snap["failure_count"] == 6

    def test_a_successful_call_clears_it_so_the_next_one_alerts_again(self, monitor):
        monitor.note_failure(REASON_OUT_OF_CREDITS)
        monitor.mark_alerted(STATUS_EXHAUSTED)
        monitor.note_recovery()
        assert monitor.snapshot()["status"] == STATUS_OK or monitor.snapshot()["status"] == STATUS_UNKNOWN
        snap = monitor.note_failure(REASON_OUT_OF_CREDITS)
        assert snap["should_alert"] is True, "a second outage after a top-up must alert again"

    def test_state_survives_a_restart(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        a = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        a.note_failure(REASON_OUT_OF_CREDITS)
        a.mark_alerted(STATUS_EXHAUSTED)
        # A fresh instance = a restarted uvicorn.
        b = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        snap = b.snapshot()
        assert snap["status"] == STATUS_EXHAUSTED
        assert snap["should_alert"] is False, "a restart must not re-send the same alert"

    def test_a_corrupt_store_reads_as_unknown_rather_than_raising(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        (tmp_path / "c.json").write_text("{not json", encoding="utf-8")
        assert SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json").snapshot()["status"] == STATUS_UNKNOWN


class TestEstimate:
    def test_low_when_spend_eats_the_recorded_balance(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_INR", "500")
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_AS_OF", date.today().isoformat())
        monkeypatch.setenv("SARVAM_LOW_BALANCE_INR", "200")
        monkeypatch.delenv("SARVAM_RATE_INR_PER_1K_CHARS", raising=False)
        # 400,000 chars at Rs 1.00/1,000 = Rs 400 spent, Rs 100 left.
        telemetry = _FakeTelemetry({date.today().isoformat(): _Day(400_000)})
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json", telemetry=telemetry)
        snap = m.snapshot()
        assert snap["status"] == STATUS_LOW
        assert snap["estimate"]["estimated_remaining_inr"] == pytest.approx(100.0)
        assert snap["should_alert"] is True

    def test_ok_while_plenty_remains(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_INR", "5000")
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_AS_OF", date.today().isoformat())
        monkeypatch.delenv("SARVAM_LOW_BALANCE_INR", raising=False)
        telemetry = _FakeTelemetry({date.today().isoformat(): _Day(10_000)})
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json", telemetry=telemetry)
        snap = m.snapshot()
        assert snap["status"] == STATUS_OK
        assert snap["should_alert"] is False

    def test_spend_before_the_recorded_date_is_not_counted(self, tmp_path, monkeypatch):
        """The balance was read off the dashboard on a date; it already
        reflects everything spent before then. Counting it again would
        double-charge the estimate."""
        today = date.today()
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_INR", "500")
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_AS_OF", today.isoformat())
        telemetry = _FakeTelemetry({
            (today - timedelta(days=30)).isoformat(): _Day(900_000),  # ignored
            today.isoformat(): _Day(1_000),                           # Rs 1
        })
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json", telemetry=telemetry)
        assert m.estimate()["estimated_remaining_inr"] == pytest.approx(499.0)

    def test_the_estimate_says_it_is_an_estimate(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_INR", "500")
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_AS_OF", date.today().isoformat())
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json", telemetry=_FakeTelemetry({}))
        est = m.estimate()
        assert est["is_estimate"] is True
        assert "ESTIMATE" in est["note"]
        assert "LOWER" in est["note"], "it must say the real balance can only be lower"

    def test_a_malformed_as_of_date_degrades_to_untracked(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_INR", "500")
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_AS_OF", "last tuesday")
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json", telemetry=_FakeTelemetry({}))
        assert m.estimate()["tracked"] is False

    def test_exhausted_outranks_a_healthy_estimate(self, tmp_path, monkeypatch):
        """Sarvam refusing a call is a measurement; the estimate is a
        projection. When they disagree, the measurement wins."""
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_INR", "9999")
        monkeypatch.setenv("SARVAM_CREDIT_BALANCE_AS_OF", date.today().isoformat())
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json", telemetry=_FakeTelemetry({}))
        m.note_failure(REASON_OUT_OF_CREDITS)
        assert m.snapshot()["status"] == STATUS_EXHAUSTED


# ---------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------
class TestDelivery:
    def test_it_emails_once_on_a_state_change_then_stops(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        m.note_failure(REASON_OUT_OF_CREDITS)
        sent: list[tuple[str, str]] = []

        def fake_send(subject, body, to_email=None):
            sent.append((subject, body))
            return True

        first = check_and_alert(send_email_fn=fake_send, monitor=m)
        assert first["alert_sent"] is True
        assert len(sent) == 1
        assert "STOPPED" in sent[0][0]

        for _ in range(3):
            check_and_alert(send_email_fn=fake_send, monitor=m)
        assert len(sent) == 1, "one state change, one email"

    def test_a_failed_send_is_retried_on_the_next_poll(self, tmp_path, monkeypatch):
        """If the send was blocked by the live-send gate or SMTP was
        down, the condition must not be recorded as 'told'."""
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        m.note_failure(REASON_OUT_OF_CREDITS)
        attempts = []

        def blocked(subject, body, to_email=None):
            attempts.append(subject)
            return False

        check_and_alert(send_email_fn=blocked, monitor=m)
        check_and_alert(send_email_fn=blocked, monitor=m)
        assert len(attempts) == 2, "a blocked send must be retried, not swallowed"

    def test_a_raising_sender_does_not_break_the_poll(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        m.note_failure(REASON_OUT_OF_CREDITS)

        def explode(subject, body, to_email=None):
            raise RuntimeError("smtp down")

        result = check_and_alert(send_email_fn=explode, monitor=m)
        assert result["alert_sent"] is False

    def test_no_email_when_there_is_nothing_to_report(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        sent = []
        check_and_alert(send_email_fn=lambda s, b, to_email=None: sent.append(s), monitor=m)
        assert sent == [], "an untracked balance must not email anybody"

    def test_the_email_names_the_action(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        m.note_failure(REASON_OUT_OF_CREDITS)
        subject, body = build_alert_email(m.snapshot())
        assert "Billing" in body
        assert "no redeploy" in body or "no API key change" in body

    def test_nothing_spoken_is_ever_persisted(self, tmp_path, monkeypatch):
        """The store is an alerting state, not a usage log — it must
        never accumulate what anyone said."""
        monkeypatch.delenv("SARVAM_CREDIT_BALANCE_INR", raising=False)
        m = SarvamCreditMonitor(store_dir=tmp_path, store_file="c.json")
        m.note_failure(REASON_OUT_OF_CREDITS)
        m.mark_alerted(STATUS_EXHAUSTED)
        raw = json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))
        assert set(raw).issubset({
            "status", "alerted_status", "last_failure_at", "last_failure_reason",
            "failure_count", "last_alert_sent_at", "first_seen_exhausted_at", "history",
        })


class TestRealStoreIsReachableFromTheRequestPath:
    """voice_tts.py calls this monitor on every TTS request, so any test
    that exercises that endpoint can reach the real store. These prove
    the env override is what stops it — not luck."""

    def test_the_override_redirects_the_store(self, tmp_path, monkeypatch):
        from agent_core.integrations import sarvam_credit_monitor as mod

        monkeypatch.setenv(mod.STORE_DIR_ENV, str(tmp_path))
        assert mod.default_store_dir() == tmp_path
        m = mod.SarvamCreditMonitor()
        m.note_failure(REASON_OUT_OF_CREDITS)
        assert (tmp_path / mod.DEFAULT_STORE_FILE).exists()

    def test_without_the_override_it_points_at_the_real_data_dir(self, monkeypatch):
        """A read, not a write — confirms the default is the real path,
        which is exactly why the override above has to exist."""
        from agent_core.integrations import sarvam_credit_monitor as mod

        monkeypatch.delenv(mod.STORE_DIR_ENV, raising=False)
        assert mod.default_store_dir().parts[-2:] == ("data", "agent_reports")

    def test_the_tts_hook_never_raises_even_with_a_broken_store(self, tmp_path, monkeypatch):
        """_note_tts_outcome() swallows everything — a monitoring write
        must never break a TTS response that otherwise worked."""
        import sys
        from pathlib import Path

        from agent_core.integrations import sarvam_credit_monitor as mod

        # voice_tts.py imports `core.config`, which only resolves with
        # fastapi_service/ on the path — same bootstrap
        # tests/test_voice_phase3_sarvam.py uses for this router.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "fastapi_service"))
        from fastapi_service.routers.voice_tts import _note_tts_outcome

        # A file where the directory should be: any write will fail.
        broken = tmp_path / "not-a-dir"
        broken.write_text("x", encoding="utf-8")
        monkeypatch.setenv(mod.STORE_DIR_ENV, str(broken))
        mod._MONITOR = None
        try:
            _note_tts_outcome(REASON_OUT_OF_CREDITS)  # must not raise
            _note_tts_outcome(None)
        finally:
            mod._MONITOR = None
