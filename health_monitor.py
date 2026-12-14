"""
Permaweld Health Monitor

Production Readiness Remediation (PRODUCTION_READINESS_AUDIT.md — no prior
finding number; this is new infrastructure, not a fix to existing code) —
Step 5, HEALTH MONITORING. Reuses the existing /health and /health/ready
endpoints (Phase 44) rather than adding new ones. Runs periodically via
Windows Task Scheduler (task "PermaweldHealthCheck", see
setup_health_monitor_scheduler.bat), mirroring the pattern already
established for the "PermaweldDailyBackup" task.

Design:
- Every check is read-only (GET requests + one TCP connect probe). Nothing
  here can mutate business data or disrupt a healthy service.
- State (logs/health_monitor_state.json) remembers only the last known
  status per service, so an alert email fires on a state CHANGE
  (healthy -> unhealthy, and unhealthy -> recovered), not on every single
  poll while an outage is ongoing — an actionable alert, not spam.
- Email alerting reuses alerts/alert_agent.py's AlertAgent.send_email() —
  the same Gmail-SMTP infrastructure already used for business alerts
  (payment overdue, etc.). No new alerting channel was built.

Active recovery (PRODUCTION_FINALIZATION_PLAN.md §4.2a) — added after two
disposable Task Scheduler dry-runs confirmed that a scheduled task's own
`RestartOnFailure` setting does NOT restart a process that started
successfully and later crashed; it only covers Task Scheduler itself
failing to *launch* the action (confirmed against a Microsoft-hosted
forum archive and directly reproduced: a bad-exit-code action never
retried in 5 minutes of polling, while a genuinely unlaunchable action
retried exactly 3 times on schedule). `attempt_recovery()` below is the
real fix: on every poll where a service is DOWN, it issues a direct,
on-demand `schtasks /run` for that service's Scheduled Task — a call
confirmed reliable in every dry-run above, and NOT subject to the
RestartOnFailure limitation, since it does not depend on that mechanism
at all. Deliberately attempted on every poll while down (not just the
transition), since each attempt is cheap, and the task's own
`MultipleInstancesPolicy: IgnoreNew` makes a redundant attempt harmless
by design. The corresponding PermaweldExpress/PermaweldFastAPI/
PermaweldNextApp tasks are NOT registered as of this change — until they
are, `attempt_recovery()` degrades to a harmless, logged no-op failure
("the system cannot find the file specified"), never an exception.
"""
import sys

sys.path.insert(0, r"C:\Users\rajpu\Desktop\permaweld_ai")

import json
import os
import socket
from datetime import datetime
from urllib.error import URLError
from urllib.request import urlopen

BASE_DIR = r"C:\Users\rajpu\Desktop\permaweld_ai"
LOG_FILE = os.path.join(BASE_DIR, "logs", "health_monitor_log.txt")
STATE_FILE = os.path.join(BASE_DIR, "logs", "health_monitor_state.json")

REQUEST_TIMEOUT_SECONDS = 5

# Express and FastAPI both bind to 127.0.0.1 only (Remediation X1 —
# server/src/config/env.ts's serverBindHost) — this monitor runs on the
# same machine, so 127.0.0.1 is correct and is the only address that will
# actually work post-X1.
CHECKS = {
    "express": {"kind": "http", "url": "http://127.0.0.1:4000/health"},
    "fastapi": {"kind": "http", "url": "http://127.0.0.1:8000/health"},
    "fastapi_ready": {"kind": "http", "url": "http://127.0.0.1:8000/health/ready", "allow_degraded": True},
    # next-app has no dedicated infra health endpoint (confirmed via
    # search — its "/health"-adjacent code is business-domain agent/
    # component health, not a liveness probe). A TCP connect to its port
    # is the minimal-footprint liveness check: proves the process is
    # accepting connections without rendering a page or touching auth.
    "nextapp": {"kind": "tcp", "host": "127.0.0.1", "port": 3000},
    # Real bug fix, 2026-12-06 — see check_tally_company()'s own
    # docstring. Deliberately absent from RECOVERY_TASK_NAMES below: a
    # wrong/unexpected Tally company isn't something schtasks /run can
    # fix (it's a human action — load the right company in Tally), so
    # attempt_recovery() correctly no-ops for this check.
    "tally_company": {"kind": "tally_company"},
}

# Maps each CHECKS key to the Scheduled Task that would relaunch its
# underlying process. "fastapi" and "fastapi_ready" deliberately map to
# the SAME task name — both check the one real FastAPI process, so an
# outage must trigger exactly one /run attempt, never two (see
# attempt_recovery()'s deduplication-by-task-name below).
RECOVERY_TASK_NAMES = {
    "express": "PermaweldExpress",
    "fastapi": "PermaweldFastAPI",
    "fastapi_ready": "PermaweldFastAPI",
    "nextapp": "PermaweldNextApp",
}


def log(msg: str):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{timestamp}] {msg}"
    try:
        print(line)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        print(line.encode(encoding, errors="replace").decode(encoding))
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def check_http(url: str, allow_degraded: bool = False, timeout: float = REQUEST_TIMEOUT_SECONDS) -> tuple[bool, str]:
    """Read-only GET. Returns (ok, detail). Never raises — a health check
    that itself crashes the monitor defeats the purpose."""
    try:
        with urlopen(url, timeout=timeout) as resp:
            status = resp.status
            body_raw = resp.read(2000)
        try:
            body = json.loads(body_raw)
        except Exception:
            body = {}
        overall = body.get("status") if isinstance(body, dict) else None
        if status == 200 and (overall in ("ok", "READY") or (allow_degraded and overall == "DEGRADED")):
            return True, f"HTTP {status}, status={overall}"
        return False, f"HTTP {status}, status={overall}"
    except URLError as e:
        return False, f"unreachable: {e.reason}"
    except Exception as e:
        return False, f"unreachable: {type(e).__name__}: {e}"


def check_tcp(host: str, port: int, timeout: float = REQUEST_TIMEOUT_SECONDS) -> tuple[bool, str]:
    """Read-only TCP connect probe — opens and immediately closes a
    connection, sends/reads nothing. Never raises."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True, f"TCP connect ok on {host}:{port}"
    except Exception as e:
        return False, f"TCP connect failed on {host}:{port}: {type(e).__name__}: {e}"


def check_tally_company() -> tuple[bool, str]:
    """Real bug fix, 2026-12-06 — a scheduled sync running against the
    wrong (COMPANY_MISMATCH) or a valid-but-unexpected
    (NON_DEFAULT_COMPANY_OPEN) Tally company used to be silently
    invisible outside the Data Accuracy page; now also surfaced here,
    on the SAME schedule every other service's health already is.
    Read-only: reuses agent_core.data_accuracy.service.
    check_tally_connection(), which itself only ever calls Tally's own
    read-only "who are you" check — never a report pull. TALLY_UNAVAILABLE
    and NOT_CONFIGURED are deliberately treated as healthy here (same
    established convention as ingestion.py's own TALLY_UNAVAILABLE
    handling): Tally being closed for the night on a shared laptop is
    routine, not actionable, and alerting on it every 5 minutes would
    bury the one state that IS actionable in noise. Never raises — an
    import or call failure here must never crash the whole health poll."""
    try:
        from agent_core.data_accuracy.service import check_tally_connection

        result = check_tally_connection()
        status = result.get("status")
        if status in ("COMPANY_MISMATCH", "NON_DEFAULT_COMPANY_OPEN"):
            return False, result.get("message") or f"Tally company check: {status}"
        return True, f"Tally company check: {status}"
    except Exception as e:  # noqa: BLE001
        return True, f"Tally company check unavailable: {type(e).__name__}: {e}"


def run_checks(checks: dict | None = None) -> dict:
    """Pure(ish) — takes a checks dict, returns {name: (ok, detail)}. Takes
    `checks` as a parameter (default: the module-level CHECKS, resolved
    fresh on every call rather than bound at def time) specifically so a
    test can substitute an unreachable port/host — either by passing
    `checks` directly, or by patching module-level CHECKS itself (which
    main() relies on, since it calls run_checks() with no argument) — to
    simulate a real failure without touching the real running services."""
    if checks is None:
        checks = CHECKS
    results = {}
    for name, spec in checks.items():
        if spec["kind"] == "http":
            results[name] = check_http(spec["url"], allow_degraded=spec.get("allow_degraded", False))
        elif spec["kind"] == "tally_company":
            results[name] = check_tally_company()
        else:
            results[name] = check_tcp(spec["host"], spec["port"])
    return results


def load_state() -> dict:
    if not os.path.isfile(STATE_FILE):
        return {}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def diff_transitions(results: dict, prev_state: dict) -> list:
    """Returns a list of (name, ok, detail) for every service whose status
    just changed (or has no prior recorded state) — this is what should be
    alerted on, not the full result set on every poll."""
    transitions = []
    for name, (ok, detail) in results.items():
        prev_ok = prev_state.get(name, {}).get("ok")
        if prev_ok is None or prev_ok != ok:
            transitions.append((name, ok, detail))
    return transitions


def format_alert_body(transitions: list) -> str:
    rows = ""
    for name, ok, detail in transitions:
        color = "#2e7d32" if ok else "#c62828"
        label = "RECOVERED" if ok else "DOWN"
        rows += (
            f'<p><strong>{name}</strong>: '
            f'<span style="color:{color}">{label}</span> — {detail}</p>'
        )
    return rows


def _schtasks_run(task_name: str) -> bool:
    """Real implementation of a recovery attempt: `schtasks /run /tn
    <task_name>`, a direct on-demand launch. Never raises — a missing
    task ("the system cannot find the file specified", expected until
    PermaweldExpress/PermaweldFastAPI/PermaweldNextApp are registered),
    a missing schtasks.exe, a timeout, or any other failure all degrade
    to a logged False, never an exception that could crash the monitor."""
    import subprocess

    try:
        result = subprocess.run(
            ["schtasks", "/run", "/tn", task_name],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode == 0
    except Exception as e:
        log(f"[recovery] schtasks /run /tn \"{task_name}\" raised {type(e).__name__}: {e}")
        return False


def attempt_recovery(results: dict, run_fn=None) -> dict:
    """For every DOWN check with a mapped recovery task (RECOVERY_TASK_NAMES),
    attempt one on-demand relaunch via schtasks /run — deduplicated by
    task name, so "fastapi" and "fastapi_ready" both being down (the same
    real process) triggers exactly one attempt. `run_fn` is injected
    (defaults to the real `_schtasks_run`) so this is fully unit-testable
    without ever invoking a real scheduled task. Returns {task_name: ok}
    for every attempt actually made — an empty dict when everything is
    healthy, which is the common case on every real poll today."""
    if run_fn is None:
        run_fn = _schtasks_run

    down_task_names = set()
    for name, (ok, _detail) in results.items():
        if ok:
            continue
        task_name = RECOVERY_TASK_NAMES.get(name)
        if task_name:
            down_task_names.add(task_name)

    attempts = {}
    for task_name in sorted(down_task_names):
        success = run_fn(task_name)
        attempts[task_name] = success
        log(f"[recovery] schtasks /run /tn \"{task_name}\" -> {'ok' if success else 'failed'}")
    return attempts


def send_alert(transitions: list, send_email_fn) -> bool:
    """send_email_fn is injected (AlertAgent().send_email by default in
    main()) so this can be unit-tested without ever opening a real SMTP
    connection."""
    if not transitions:
        return False
    any_down = any(not ok for _, ok, _ in transitions)
    subject = "Permaweld Health Alert — service DOWN" if any_down else "Permaweld Health Alert — recovered"
    body = format_alert_body(transitions)
    return send_email_fn(subject, body)


# Owner request, 2026-11-20 — "Health-check emails: only after a service
# is down > 10 minutes, max 1 per hour." Two independent throttles,
# layered ON TOP OF the existing transition-only alerting
# (diff_transitions/send_alert above, both left UNCHANGED —
# result["transitions"] still reports every raw state change for
# logging/observability exactly as before). The actual decision to send
# an email now additionally requires:
#   1. A DOWN service must have been continuously down for at least
#      DOWN_ALERT_MIN_DURATION_SECONDS before it is eligible to alert at
#      all — tracked per-service via "down_since" in the persisted
#      state, so a service that blips down and recovers within that
#      window never generates an email.
#   2. No more than one alert email total within any rolling
#      ALERT_COOLDOWN_SECONDS window, even if multiple services are
#      flapping — tracked via the persisted state's own
#      "_meta.last_alert_sent_at".
# A given down episode is alerted at most once (no repeated "still down"
# nagging every 5-minute poll); the matching "recovered" notice only
# fires if that specific episode was actually alerted in the first
# place — a blip nobody was told about also gets no "it's back" email.
DOWN_ALERT_MIN_DURATION_SECONDS = 10 * 60
ALERT_COOLDOWN_SECONDS = 60 * 60


def _parse_iso(ts: str | None):
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts)
    except (ValueError, TypeError):
        return None


def compute_alert_worthy(results: dict, prev_state: dict, now: datetime) -> tuple[list, dict]:
    """Pure function — decides which services are eligible to alert RIGHT
    NOW (the 10-minute-down gate for a DOWN candidate; "previously
    alerted" for a RECOVERED candidate), and the per-service state
    ("down_since"/"alerted_down") that should be persisted next. Does NOT
    apply the 1-hour global cooldown — only main() knows whether this
    poll's candidates will actually be sent, so only main() can decide
    whether a pending DOWN candidate should keep waiting its turn."""
    candidates: list = []
    next_state: dict = {}
    for name, (ok, detail) in results.items():
        prev = prev_state.get(name) if isinstance(prev_state.get(name), dict) else {}
        if ok:
            if prev.get("alerted_down"):
                candidates.append((name, True, detail))
            next_state[name] = {"down_since": None, "alerted_down": False}
            continue
        down_since_iso = prev.get("down_since") or now.isoformat()
        already_alerted = bool(prev.get("alerted_down"))
        down_since_dt = _parse_iso(down_since_iso) or now
        elapsed_seconds = (now - down_since_dt).total_seconds()
        if not already_alerted and elapsed_seconds >= DOWN_ALERT_MIN_DURATION_SECONDS:
            candidates.append((name, False, detail))
            next_state[name] = {"down_since": down_since_iso, "alerted_down": True}
        else:
            next_state[name] = {"down_since": down_since_iso, "alerted_down": already_alerted}
    return candidates, next_state


def main(send_email_fn=None, run_fn=None, now: datetime | None = None) -> dict:
    """send_email_fn defaults to a real AlertAgent's send_email — imported
    lazily inside main() (not at module level) so importing this module for
    unit testing never requires alerts/alert_agent.py's pandas/dotenv
    dependencies to be importable, and never has a side effect. run_fn
    defaults to the real _schtasks_run, same lazy-injection reasoning —
    see attempt_recovery(). `now` is injected the same way, purely for
    deterministic tests of the 10-minute/1-hour throttles below — real
    runs never pass it."""
    if send_email_fn is None:
        from alerts.alert_agent import AlertAgent

        send_email_fn = AlertAgent().send_email
    if now is None:
        now = datetime.now()

    results = run_checks()
    prev_state = load_state()
    transitions = diff_transitions(results, prev_state)

    for name, (ok, detail) in results.items():
        log(f"{'OK' if ok else 'DOWN'}  {name}: {detail}")
    if transitions:
        log(f"State change detected ({len(transitions)} service(s)) this poll.")
    else:
        log("No state change since last check.")

    candidates, next_per_service = compute_alert_worthy(results, prev_state, now)

    alert_sent = False
    cooldown_suppressed = False
    meta = prev_state.get("_meta") if isinstance(prev_state.get("_meta"), dict) else {}
    last_alert_sent_at = meta.get("last_alert_sent_at")
    if candidates:
        last_sent_dt = _parse_iso(last_alert_sent_at)
        cooldown_active = last_sent_dt is not None and (now - last_sent_dt).total_seconds() < ALERT_COOLDOWN_SECONDS
        if cooldown_active:
            cooldown_suppressed = True
            log(f"Alert suppressed by the 1-hour cooldown ({len(candidates)} candidate(s)); last alert sent at {last_alert_sent_at}.")
            # A still-pending DOWN candidate gets to retry on a later
            # poll instead of being marked "already alerted" for an
            # email that never actually went out.
            for name, ok, _detail in candidates:
                if not ok:
                    next_per_service[name]["alerted_down"] = False
        else:
            alert_sent = send_alert(candidates, send_email_fn)
            log(f"{len(candidates)} alert-worthy candidate(s) — alert_sent={alert_sent}.")
            if alert_sent:
                last_alert_sent_at = now.isoformat()

    recovery_attempts = attempt_recovery(results, run_fn=run_fn)
    if recovery_attempts:
        log(f"Recovery attempted for {len(recovery_attempts)} task(s): {recovery_attempts}")

    # Sarvam credits (owner request, 2026-12-14). Not one of CHECKS
    # above: those are up/down probes against a port, and this is a
    # billing state with its own alerted-status gate inside the monitor,
    # its own wording, and no "down_since". It rides along here only
    # because this is the process that already wakes every 5 minutes and
    # already holds the one gated email sender.
    #
    # Its own try/except: a credit-store problem must never stop the
    # service monitor from reporting that FastAPI is down.
    sarvam_credits = {"status": "skipped", "alert_sent": False}
    try:
        from agent_core.integrations.sarvam_credit_monitor import check_and_alert

        sarvam_credits = check_and_alert(send_email_fn=send_email_fn)
        status = sarvam_credits.get("status")
        if status in ("exhausted", "low"):
            log(f"SARVAM credits: {status} — {sarvam_credits.get('headline')} (alert_sent={sarvam_credits.get('alert_sent')})")
        else:
            log(f"OK  sarvam_credits: {status}")
    except Exception as exc:  # noqa: BLE001
        log(f"sarvam_credits check failed (non-fatal): {type(exc).__name__}: {exc}")

    new_state = {
        name: {"ok": ok, "detail": detail, "checked_at": now.isoformat(), **next_per_service.get(name, {})}
        for name, (ok, detail) in results.items()
    }
    new_state["_meta"] = {"last_alert_sent_at": last_alert_sent_at}
    save_state(new_state)

    return {
        "results": results,
        "transitions": transitions,
        "alert_sent": alert_sent,
        "alert_candidates": candidates,
        "cooldown_suppressed": cooldown_suppressed,
        "recovery_attempts": recovery_attempts,
        "sarvam_credits": sarvam_credits,
    }


if __name__ == "__main__":
    main()
