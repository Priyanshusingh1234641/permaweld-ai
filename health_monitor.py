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


def main(send_email_fn=None) -> dict:
    """send_email_fn defaults to a real AlertAgent's send_email — imported
    lazily inside main() (not at module level) so importing this module for
    unit testing never requires alerts/alert_agent.py's pandas/dotenv
    dependencies to be importable, and never has a side effect."""
    if send_email_fn is None:
        from alerts.alert_agent import AlertAgent

        send_email_fn = AlertAgent().send_email

    results = run_checks()
    prev_state = load_state()
    transitions = diff_transitions(results, prev_state)

    for name, (ok, detail) in results.items():
        log(f"{'OK' if ok else 'DOWN'}  {name}: {detail}")

    alert_sent = False
    if transitions:
        alert_sent = send_alert(transitions, send_email_fn)
        log(f"State change detected ({len(transitions)} service(s)) — alert_sent={alert_sent}")
    else:
        log("No state change since last check — no alert sent.")

    save_state({name: {"ok": ok, "detail": detail, "checked_at": datetime.now().isoformat()} for name, (ok, detail) in results.items()})

    return {"results": results, "transitions": transitions, "alert_sent": alert_sent}


if __name__ == "__main__":
    main()
