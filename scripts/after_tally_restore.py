"""One command to run after a TallyPrime backup is restored.

Automates the four manual phases that `reference/VERIFICATION_2026-12-09.md`
did by hand, in the order they have to happen:

  1. verify-tally  — port 9000, the exact company name, that the canonical
                     identity maps correctly, that exactly ONE company is
                     loaded, and Tally's own last voucher date.
  2. sync          — full catch-up: master data -> stock/outstanding
                     snapshots -> full-FY vouchers + bills + balance-sheet
                     totals (with snapshot manifests) -> altered/deleted
                     voucher reconciliation -> cross-company overlap
                     resolution -> DuckDB rebuild. Then asserts the app's
                     own last voucher date equals Tally's.
  3. verify-app    — the app-vs-Tally comparison table: outstanding
                     headline AND every customer, payables, sales (FY and
                     this month), stock value, P&L.
  4. eval          — the PermaBot golden eval, which must be 110/110.

Usage:

    python scripts/after_tally_restore.py                  # all four phases
    python scripts/after_tally_restore.py --phase verify-tally
    python scripts/after_tally_restore.py --dry-run        # read-only; no writes
    python scripts/after_tally_restore.py --report out.md

Design notes that are NOT incidental:

* **Phase 1 is a gate.** A wrong/ambiguous company or an unreachable
  Tally stops the run before the sync phase writes anything. Syncing from
  the wrong company is the single most expensive mistake available here
  (MASTER TASK v3's "CRITICAL CORRECTION"), so it is checked first and
  hard-stops.

* **Every sync leg goes through `try_start_run()`**, the same shared
  cross-process lock the FastAPI routes and the Node schedulers use — so
  this script can never run concurrently with a scheduled sync against
  the same Tally connection and the same store. The work runs in a
  daemon thread inside THIS process and is waited on here (the same
  `_run_and_wait` pattern as `fastapi_service/routers/live_sync.py`);
  the process must therefore stay alive until the wait returns, which is
  why nothing here is fire-and-forget.

* **`--dry-run` is real.** It performs phase 1, 3 and 4 (all read-only)
  and reports what phase 2 WOULD do, writing nothing.

* **Tally requests are sequential and throttled** (`--throttle`, default
  1.3 s). TallyPrime's HTTP server is single-worker; concurrent requests
  are how you make a healthy Tally look dead.

* The comparison/verdict/formatting logic lives in pure functions at the
  top of this file so it is testable without Tally, the store or the
  services — see `tests/test_after_tally_restore.py`.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Voucher entity types this script reconciles and date-checks. Matches
# agent_core.tally_history.data_as_of._VOUCHER_ENTITY_TYPES exactly —
# the app's own "data as of" answer is the max over these, so checking a
# different set would compare two different questions.
VOUCHER_ENTITY_TYPES: tuple[str, ...] = (
    "sales", "purchase", "receipt", "payment", "journal", "contra",
    "sales_return", "purchase_return",
)

# (entity_type, connector fetch function) for the full-FY re-fetch whose
# key set reconciliation treats as authoritative.
_VOUCHER_FETCHERS: tuple[tuple[str, str, str], ...] = (
    # entity_type, connector function name, vch_type label for normalize
    ("sales", "fetch_sales_live", "Sales"),
    ("purchase", "fetch_purchases_live", "Purchase"),
    ("receipt", "fetch_receipts_live", "receipt"),
    ("payment", "fetch_payments_live", "payment"),
    ("journal", "fetch_journal_live", "journal"),
    ("contra", "fetch_contra_live", "contra"),
    ("sales_return", "fetch_sales_returns_live", "sales_return"),
    ("purchase_return", "fetch_purchase_returns_live", "purchase_return"),
)

DEFAULT_THROTTLE_SECONDS = 1.3
# How long to wait for one sync leg before calling it timed out. The
# full-FY re-ingestion measured 1,627 s on 2026-12-09, so this has to be
# generous; it is a safety net against a wedged run, not a deadline.
SYNC_LEG_TIMEOUT_SECONDS = 5400

# Match tolerance for a money figure, as a fraction. 0.0001 = 0.01%:
# tight enough that a real discrepancy fails, loose enough to absorb
# float/rounding noise between two independent computations of the same
# rupee amount.
MONEY_TOLERANCE = 0.0001
# A figure the 2026-12-09 pass already established as a KNOWN, explained
# divergence rather than a bug gets this looser band and is reported as
# such — never silently widened to make a table look green.
KNOWN_GAP_TOLERANCE = 0.01  # 1%


# ════════════════════════════════════════════════════════════
# PURE LOGIC — no Tally, no store, no services. Tested hermetically.
# ════════════════════════════════════════════════════════════

MATCH = "MATCH"
MISMATCH = "MISMATCH"
WITHIN_KNOWN_GAP = "WITHIN_KNOWN_GAP"
UNAVAILABLE = "UNAVAILABLE"


def fiscal_year_bounds(fy: str) -> tuple[str, str]:
    """Indian fiscal year label -> (from, to) as YYYYMMDD. '2026-27' ->
    ('20260401', '20270331'). Raises on a malformed label rather than
    guessing — every date-scoped fetch below depends on this."""
    text = str(fy).strip()
    if "-" not in text:
        raise ValueError(f"Not a fiscal-year label like '2026-27': {fy!r}")
    start_text, end_text = text.split("-", 1)
    try:
        start_year = int(start_text)
    except ValueError as e:
        raise ValueError(f"Not a fiscal-year label like '2026-27': {fy!r}") from e
    if len(end_text) == 2:
        end_year = start_year // 100 * 100 + int(end_text)
        if end_year < start_year:
            end_year += 100
    elif len(end_text) == 4:
        end_year = int(end_text)
    else:
        raise ValueError(f"Not a fiscal-year label like '2026-27': {fy!r}")
    if end_year != start_year + 1:
        raise ValueError(f"A fiscal year must span exactly two consecutive years: {fy!r}")
    return f"{start_year}0401", f"{end_year}0331"


def fiscal_year_of(day: date) -> str:
    """The Indian fiscal-year label containing `day` (April-March)."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start}-{str(start + 1)[-2:]}"


def month_bounds(day: date) -> tuple[str, str]:
    """(first-of-month, `day`) as YYYYMMDD — "this month so far"."""
    return day.replace(day=1).strftime("%Y%m%d"), day.strftime("%Y%m%d")


def compare_amounts(
    app: float | None,
    tally: float | None,
    tolerance: float = MONEY_TOLERANCE,
) -> tuple[str, float | None, float | None]:
    """(verdict, absolute difference, relative difference). A None on
    either side is UNAVAILABLE — never silently treated as zero, which
    would report a missing figure as a match against a real zero.

    Relative difference is against the Tally side (the reference). When
    Tally reports exactly 0, only an exact 0 on the app side matches —
    there is no meaningful percentage of zero to be within."""
    if app is None or tally is None:
        return UNAVAILABLE, None, None
    diff = float(app) - float(tally)
    if float(tally) == 0.0:
        return (MATCH if float(app) == 0.0 else MISMATCH), diff, None
    rel = abs(diff) / abs(float(tally))
    return (MATCH if rel <= tolerance else MISMATCH), diff, rel


@dataclass
class Comparison:
    """One row of the app-vs-Tally table."""

    figure: str
    app: Any
    tally: Any
    verdict: str
    diff: float | None = None
    rel: float | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "figure": self.figure, "app": self.app, "tally": self.tally,
            "verdict": self.verdict, "diff": self.diff, "rel": self.rel,
            "note": self.note,
        }


def compare_row(
    figure: str,
    app: float | None,
    tally: float | None,
    tolerance: float = MONEY_TOLERANCE,
    known_gap: bool = False,
    note: str | None = None,
) -> Comparison:
    """Builds one Comparison. `known_gap=True` re-checks a MISMATCH
    against `KNOWN_GAP_TOLERANCE` and, if it falls inside, reports
    WITHIN_KNOWN_GAP — a distinct, visible verdict, never folded into
    MATCH."""
    verdict, diff, rel = compare_amounts(app, tally, tolerance)
    if verdict == MISMATCH and known_gap:
        wide_verdict, _, _ = compare_amounts(app, tally, KNOWN_GAP_TOLERANCE)
        if wide_verdict == MATCH:
            verdict = WITHIN_KNOWN_GAP
    return Comparison(figure=figure, app=app, tally=tally, verdict=verdict, diff=diff, rel=rel, note=note)


def compare_exact(figure: str, app: Any, tally: Any, note: str | None = None) -> Comparison:
    """For a non-money figure (a count, a date, a name) where only exact
    equality is a match."""
    if app is None or tally is None:
        verdict = UNAVAILABLE
    else:
        verdict = MATCH if app == tally else MISMATCH
    return Comparison(figure=figure, app=app, tally=tally, verdict=verdict, note=note)


@dataclass
class PartyDiff:
    party: str
    app: float | None
    tally: float | None
    verdict: str
    diff: float | None = None


def compare_parties(
    app_by_party: dict[str, float],
    tally_by_party: dict[str, float],
    tolerance: float = MONEY_TOLERANCE,
) -> dict[str, Any]:
    """Every party on either side, compared. A party present on one side
    only is reported as such (app=None or tally=None -> UNAVAILABLE),
    never dropped and never compared against an invented zero.

    Party names are matched on Tally's own spelling after collapsing
    whitespace and case — the two sides both originate from the same
    Tally report, so anything beyond that would be inventing a fuzzy
    identity match this reconciliation must not make."""

    def norm(name: str) -> str:
        return " ".join(str(name).split()).casefold()

    app_norm: dict[str, tuple[str, float]] = {}
    for name, amount in app_by_party.items():
        app_norm[norm(name)] = (name, float(amount))
    tally_norm: dict[str, tuple[str, float]] = {}
    for name, amount in tally_by_party.items():
        tally_norm[norm(name)] = (name, float(amount))

    rows: list[PartyDiff] = []
    for key in sorted(set(app_norm) | set(tally_norm)):
        app_entry = app_norm.get(key)
        tally_entry = tally_norm.get(key)
        display = (tally_entry or app_entry)[0]
        app_amount = app_entry[1] if app_entry else None
        tally_amount = tally_entry[1] if tally_entry else None
        verdict, diff, _ = compare_amounts(app_amount, tally_amount, tolerance)
        rows.append(PartyDiff(party=display, app=app_amount, tally=tally_amount, verdict=verdict, diff=diff))

    matched = [r for r in rows if r.verdict == MATCH]
    mismatched = [r for r in rows if r.verdict == MISMATCH]
    app_only = [r for r in rows if r.tally is None]
    tally_only = [r for r in rows if r.app is None]
    return {
        "total": len(rows),
        "matched": len(matched),
        "mismatched": [r.__dict__ for r in mismatched],
        "app_only": [r.__dict__ for r in app_only],
        "tally_only": [r.__dict__ for r in tally_only],
        "all_match": not mismatched and not app_only and not tally_only,
    }


def _fmt(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


_VERDICT_MARK = {
    MATCH: "✅",
    MISMATCH: "❌",
    WITHIN_KNOWN_GAP: "⚠",
    UNAVAILABLE: "—",
}


def render_comparison_table(rows: list[Comparison]) -> str:
    """Markdown `Figure | App | Tally | Match` table, exactly the shape
    VERIFICATION_2026-12-09.md uses."""
    lines = ["| Figure | App | Tally | Match |", "|---|---:|---:|:--:|"]
    for row in rows:
        mark = _VERDICT_MARK.get(row.verdict, row.verdict)
        figure = row.figure + (f" <br>*{row.note}*" if row.note else "")
        lines.append(f"| {figure} | {_fmt(row.app)} | {_fmt(row.tally)} | {mark} |")
    return "\n".join(lines)


def overall_verdict(rows: list[Comparison]) -> str:
    """MISMATCH if any row mismatches; UNAVAILABLE if any figure is
    missing and none mismatch; WITHIN_KNOWN_GAP if only known gaps
    remain; MATCH only when every row genuinely matched."""
    verdicts = {r.verdict for r in rows}
    if MISMATCH in verdicts:
        return MISMATCH
    if UNAVAILABLE in verdicts:
        return UNAVAILABLE
    if WITHIN_KNOWN_GAP in verdicts:
        return WITHIN_KNOWN_GAP
    return MATCH


@dataclass
class PhaseResult:
    name: str
    ok: bool
    blocking: bool = False
    details: dict[str, Any] = field(default_factory=dict)
    messages: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "ok": self.ok, "blocking": self.blocking,
            "details": self.details, "messages": self.messages,
        }


def identity_verdict(
    wire_name: str | None,
    configured_default: str,
    canonical_of_wire: str,
    companies_loaded: int | None,
) -> tuple[bool, list[str]]:
    """Whether phase 1's identity checks pass, and why not when they
    don't. Pure so the gate's own logic is tested without Tally.

    The 2026-12-09 restore is the case that matters: Tally's UI showed
    `... 2026-27 (Schedule Backup)` while its data interface answered the
    clean `... 2026-27`, so the canonical mapping was a no-op and nothing
    was wrong. What this must catch instead is the wire name canonical-
    ising to something OTHER than the configured company — that is a real
    split-history risk — or more than one company being loaded, which
    makes every un-scoped report ambiguous."""
    problems: list[str] = []
    if not wire_name or wire_name == "Unknown Company":
        problems.append(
            "Tally did not report a company name (answered "
            f"{wire_name!r}). Every figure below would be from an unverified source."
        )
    elif canonical_of_wire != configured_default:
        problems.append(
            f"Tally reports company {wire_name!r}, which canonicalises to "
            f"{canonical_of_wire!r} — not the configured default {configured_default!r}. "
            "Syncing would file this restore's records under a different identity."
        )
    if companies_loaded is not None and companies_loaded != 1:
        problems.append(
            f"{companies_loaded} companies are loaded in Tally, not exactly one. "
            "An un-scoped report cannot be attributed to a single company."
        )
    return (not problems), problems


# ════════════════════════════════════════════════════════════
# LIVE PHASES
# ════════════════════════════════════════════════════════════


def _safe_print(message: str) -> None:
    """Print `message`, substituting characters the console cannot encode
    instead of raising. The markdown report is always written in UTF-8 and
    keeps the real characters; only the console view degrades."""
    try:
        print(message, flush=True)
    except UnicodeEncodeError:
        encoding = getattr(sys.stdout, "encoding", None) or "ascii"
        print(message.encode(encoding, errors="replace").decode(encoding), flush=True)


class Runner:
    def __init__(self, throttle: float = DEFAULT_THROTTLE_SECONDS, verbose: bool = True) -> None:
        self.throttle = throttle
        self.verbose = verbose
        self._last_call = 0.0

    def log(self, message: str) -> None:
        """Never let an un-encodable character abort a run.

        Windows consoles here default to cp1252, which cannot encode the
        ✅/❌/⚠ marks the tables use — an unguarded `print()` raised
        UnicodeEncodeError AFTER the report had already been written,
        turning a clean pass into a stack trace. `_safe_print()` degrades
        the characters rather than the run."""
        if self.verbose:
            _safe_print(message)

    def tally_call(self, label: str, fn: Callable[[], Any]) -> Any:
        """One throttled, sequential Tally request. Never concurrent —
        TallyPrime's HTTP server is single-worker."""
        elapsed = time.monotonic() - self._last_call
        if elapsed < self.throttle:
            time.sleep(self.throttle - elapsed)
        try:
            result = fn()
            return result
        finally:
            self._last_call = time.monotonic()
            self.log(f"    · {label}")


def phase_verify_tally(runner: Runner, port: int = 9000) -> PhaseResult:
    """Phase 1 — the gate. Port, company identity, one-company-only, and
    Tally's own last voucher date (from the Voucher Register, the one
    report family that genuinely honours a date range in EDU)."""
    import utils.tally_connector as tc
    from utils.tally_company import (
        canonical_company_name,
        get_default_target_company,
        get_target_companies,
    )

    runner.log("Phase 1 — verifying Tally")
    details: dict[str, Any] = {}
    messages: list[str] = []

    sock = socket.socket()
    sock.settimeout(5)
    try:
        sock.connect(("localhost", port))
        details["port_open"] = True
    except OSError as e:
        details["port_open"] = False
        details["port_error"] = str(e)
    finally:
        sock.close()
    runner.log(f"    · port {port} open: {details['port_open']}")

    if not details["port_open"]:
        return PhaseResult(
            "verify-tally", ok=False, blocking=True, details=details,
            messages=[f"Nothing is listening on localhost:{port} — Tally's HTTP server is not up."],
        )

    details["tally_http_responding"] = runner.tally_call("HTTP probe", tc.is_tally_running)
    if not details["tally_http_responding"]:
        return PhaseResult(
            "verify-tally", ok=False, blocking=True, details=details,
            messages=[
                f"localhost:{port} accepts TCP but Tally's HTTP server never answers. Its single "
                "worker is most likely blocked on a modal dialog in the Tally window, or still "
                "computing an earlier request."
            ],
        )

    # Asked three times: get_company_name() is documented to answer the
    # literal 'Unknown Company' transiently on a freshly-started process
    # (TALLY_TRUTH_2026-12-09.md), so one answer is not evidence.
    names = [runner.tally_call(f"company name ({i + 1}/3)", tc.get_company_name) for i in range(3)]
    details["company_name_probes"] = names
    wire_name = next((n for n in names if n and n != "Unknown Company"), names[-1] if names else None)
    details["company_name"] = wire_name

    companies = runner.tally_call("companies loaded", _companies_loaded)
    details["companies_loaded"] = companies
    details["companies_loaded_count"] = None if companies is None else len(companies)

    configured_default = get_default_target_company()
    details["configured_companies"] = get_target_companies()
    details["configured_default"] = configured_default
    details["canonical_of_company_name"] = canonical_company_name(wire_name) if wire_name else None

    ok, problems = identity_verdict(
        wire_name=wire_name,
        configured_default=configured_default or "",
        canonical_of_wire=details["canonical_of_company_name"] or "",
        companies_loaded=details["companies_loaded_count"],
    )
    messages.extend(problems)
    if not ok:
        return PhaseResult("verify-tally", ok=False, blocking=True, details=details, messages=messages)

    last_dates = _tally_last_voucher_dates(runner, configured_default)
    details["tally_last_voucher_by_type"] = last_dates
    real_dates = [d for d in last_dates.values() if d]
    details["tally_last_voucher_date"] = max(real_dates) if real_dates else None
    runner.log(f"    · Tally last voucher date: {details['tally_last_voucher_date']}")

    if details["tally_last_voucher_date"] is None:
        messages.append(
            "No voucher at all was returned for the fiscal year — the register fetch failed or the "
            "restored company genuinely has no vouchers. Refusing to treat that as a baseline."
        )
        return PhaseResult("verify-tally", ok=False, blocking=True, details=details, messages=messages)

    return PhaseResult("verify-tally", ok=True, details=details, messages=messages)


def _companies_loaded() -> list[str] | None:
    """Every company name Tally currently has loaded.

    Deliberately parses EVERY `PERMAWELDCOMPANYNAMEFIELD` row out of the
    SAME un-stamped request `get_company_name()` already makes, instead
    of issuing a second `TYPE>Company` collection request of its own.
    Learned the hard way on 2026-12-12: a separate Company-collection
    request (and especially one with `SVCURRENTCOMPANY` stamped on it)
    wedged Tally's single HTTP worker for over half an hour. Reusing the
    one request that is already known-good costs nothing extra and
    cannot reproduce that.

    Returns None — never a fabricated 1 — if the response cannot be read,
    so the caller reports "could not determine" rather than asserting
    one company is loaded on no evidence."""
    import xml.etree.ElementTree as ET

    import utils.tally_connector as tc

    try:
        resp = tc._post(_COMPANY_LIST_XML, inject_company=False)
        root = ET.fromstring(resp)
        if root.find(".//LINEERROR") is not None:
            return None
        names = [(e.text or "").strip() for e in root.iter("PERMAWELDCOMPANYNAMEFIELD")]
        return [n for n in names if n] or None
    except Exception:  # noqa: BLE001 — "could not determine", never a guess
        return None


# The exact request get_company_name() sends, byte for byte, including
# ISINITIALIZE and the same report/form/part/line/field names — this is
# the one Company-collection shape confirmed safe against this Tally.
_COMPANY_LIST_XML = """<ENVELOPE>
  <HEADER>
    <VERSION>1</VERSION>
    <TALLYREQUEST>EXPORT</TALLYREQUEST>
    <TYPE>DATA</TYPE>
    <ID>PermaweldCompanyNameReport</ID>
  </HEADER>
  <BODY>
    <DESC>
      <STATICVARIABLES>
        <SVEXPORTFORMAT>$$SysName:XML</SVEXPORTFORMAT>
      </STATICVARIABLES>
      <TDL>
        <TDLMESSAGE>
          <COLLECTION NAME="PermaweldCompanyCollection" ISINITIALIZE="Yes">
            <TYPE>Company</TYPE>
          </COLLECTION>
          <REPORT NAME="PermaweldCompanyNameReport">
            <FORMS>PermaweldCompanyForm</FORMS>
          </REPORT>
          <FORM NAME="PermaweldCompanyForm">
            <TOPPARTS>PermaweldCompanyPart</TOPPARTS>
          </FORM>
          <PART NAME="PermaweldCompanyPart">
            <LINES>PermaweldCompanyLine</LINES>
            <REPEAT>PermaweldCompanyLine : PermaweldCompanyCollection</REPEAT>
            <SCROLLED>Vertical</SCROLLED>
          </PART>
          <LINE NAME="PermaweldCompanyLine">
            <FIELDS>PermaweldCompanyNameField</FIELDS>
          </LINE>
          <FIELD NAME="PermaweldCompanyNameField">
            <SET>$Name</SET>
          </FIELD>
        </TDLMESSAGE>
      </TDL>
    </DESC>
  </BODY>
</ENVELOPE>"""


def _tally_last_voucher_dates(runner: Runner, company: str | None, fy: str | None = None) -> dict[str, str | None]:
    """Per-entity last voucher date straight from Tally's Voucher
    Register. ISO dates. A fetch that fails records None for that
    entity, never a silently-older date from another one."""
    import utils.tally_connector as tc
    from utils.tally_company import target_company_context

    fy = fy or fiscal_year_of(date.today())
    from_date, to_date = fiscal_year_bounds(fy)
    out: dict[str, str | None] = {}
    with target_company_context(company):
        for entity_type, fetch_name, _label in _VOUCHER_FETCHERS:
            fetch = getattr(tc, fetch_name)

            def _call(fetch=fetch):
                return fetch(from_date, to_date)

            try:
                df = runner.tally_call(f"{entity_type} register", _call)
            except Exception as e:  # noqa: BLE001
                out[entity_type] = None
                runner.log(f"      ! {entity_type}: {type(e).__name__}: {e}")
                continue
            if df is None or getattr(df, "empty", True):
                out[entity_type] = None
                continue
            dates = [_iso_date(d) for d in df["date"].tolist()]
            real = [d for d in dates if d]
            out[entity_type] = max(real) if real else None
    return out


def _iso_date(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(text[:10] if "-" in text else text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _run_and_wait(job_type: str, work_fn: Callable[[], dict[str, Any]], runner: Runner) -> dict[str, Any]:
    """Same pattern as fastapi_service/routers/live_sync.py's own
    `_run_and_wait` — start the leg under the shared cross-process sync
    lock and block here until it finishes. The work runs in a daemon
    thread in THIS process, so this function returning is what keeps the
    process alive long enough for the thread to complete."""
    from agent_core.tally_history.sync_run_status import (
        STATUS_RUNNING,
        get_sync_run_status_store,
        try_start_run,
    )

    store = get_sync_run_status_store()
    started = try_start_run(job_type, work_fn)
    if not started:
        return {"status": "already_running"}
    waited = 0
    while store.get_all().get(job_type, {}).get("status") == STATUS_RUNNING and waited < SYNC_LEG_TIMEOUT_SECONDS:
        time.sleep(2)
        waited += 2
        if waited % 60 == 0:
            runner.log(f"      … {job_type} running ({waited // 60} min)")
    entry = store.get_all().get(job_type, {})
    if entry.get("status") == STATUS_RUNNING:
        return {"status": "TIMED_OUT"}
    return entry.get("result") or {"status": entry.get("status"), "error": entry.get("error")}


def phase_sync(
    runner: Runner,
    company: str,
    fy: str,
    dry_run: bool = False,
    apply_reconciliation: bool = True,
) -> PhaseResult:
    """Phase 2 — the full catch-up, in dependency order."""
    from agent_core.tally_history.sync_run_status import (
        JOB_MASTER_DATA_SYNC,
        JOB_STOCK_MASTER_SYNC,
        JOB_TALLY_INGESTION,
    )

    from_date, to_date_fy = fiscal_year_bounds(fy)
    to_date = min(to_date_fy, date.today().strftime("%Y%m%d"))
    details: dict[str, Any] = {"fy": fy, "from_date": from_date, "to_date": to_date, "dry_run": dry_run}
    messages: list[str] = []

    runner.log(f"Phase 2 — catch-up sync for FY {fy} ({from_date} → {to_date})")
    if dry_run:
        messages.append(
            "DRY RUN — no sync was run and nothing was written. The legs that would run, in order: "
            "master data, stock/outstanding snapshots, full-FY summary ingestion, full-FY detail "
            "ingestion, balance-sheet totals, altered/deleted voucher reconciliation, cross-company "
            "overlap resolution, DuckDB rebuild."
        )
        return PhaseResult("sync", ok=True, details=details, messages=messages)

    # ── 1. Master data (ledgers/groups/voucher types/stock item masters).
    #     First because non_customer_ledgers and the debtor/creditor
    #     bucket resolution read ledger_master, and the voucher legs
    #     below consult it for identity exclusion.
    runner.log("  → master data sync")
    from agent_core.tally_history.master_sync import run_master_sync, run_stock_and_outstanding_sync

    details["master_data_sync"] = _run_and_wait(
        JOB_MASTER_DATA_SYNC, lambda: run_master_sync(override_existing=True), runner
    )

    # ── 2. Stock + outstanding snapshots (writes the snapshot manifests
    #     that make "what is pending right now" exact).
    runner.log("  → stock / outstanding snapshot sync")
    details["stock_master_sync"] = _run_and_wait(
        JOB_STOCK_MASTER_SYNC, lambda: run_stock_and_outstanding_sync(override_existing=True), runner
    )

    # ── 3. Full-FY vouchers + bills + balance-sheet totals. An explicit
    #     from_date deliberately bypasses the incremental cursor: after a
    #     restore the cursor describes the PREVIOUS dataset, so an
    #     incremental window would miss every voucher the restore changed
    #     before the cursor date.
    runner.log("  → full-FY summary + detail ingestion (this is the long one)")
    from agent_core.tally_history.ingestion import run_ingestion
    from agent_core.tally_history.voucher_detail_ingestion import run_detail_ingestion

    def _full_ingest() -> dict[str, Any]:
        summary = run_ingestion(from_date, to_date)
        detail = run_detail_ingestion(from_date, to_date)
        return {"summary": summary, "detail": detail,
                "status": "OK" if summary.get("status") == "OK" and detail.get("status") == "OK" else "PARTIAL_ERROR"}

    details["full_fy_ingestion"] = _run_and_wait(JOB_TALLY_INGESTION, _full_ingest, runner)

    # ── 4. Altered/deleted voucher reconciliation. Must come AFTER the
    #     full-FY re-ingestion, because the fetch that leg just made is
    #     what defines "what Tally actually has" for the window.
    runner.log("  → reconciling altered / deleted vouchers")
    details["voucher_reconciliation"] = _reconcile_vouchers(
        runner, company, from_date, to_date, apply=apply_reconciliation
    )

    # ── 5. Cross-company overlap (a previous company's copy of the same
    #     voucher), resolved in favour of the current company.
    runner.log("  → cross-company overlap resolution")
    from agent_core.tally_history.company_merge import resolve_voucher_overlap

    overlap: dict[str, Any] = {}
    for entity_type in VOUCHER_ENTITY_TYPES + ("sales_detail", "purchase_detail", "receipt_detail",
                                               "payment_detail", "journal_detail", "contra_detail"):
        try:
            overlap[entity_type] = resolve_voucher_overlap(entity_type, company)["records_removed"]
        except Exception as e:  # noqa: BLE001
            overlap[entity_type] = f"error: {type(e).__name__}: {e}"
    details["cross_company_overlap_removed"] = overlap

    # ── 6. DuckDB rebuild — every consumer above writes to the JSON
    #     store; the analytics store is derived and must be rebuilt or it
    #     keeps serving the pre-restore shape.
    runner.log("  → DuckDB analytics store rebuild")
    from agent_core.analytics_store.build import rebuild_analytics_store

    try:
        details["analytics_rebuild"] = rebuild_analytics_store()
    except Exception as e:  # noqa: BLE001
        details["analytics_rebuild"] = {"status": "error", "error": f"{type(e).__name__}: {e}"}
        messages.append(f"DuckDB rebuild failed: {type(e).__name__}: {e}")

    statuses = [
        details["master_data_sync"].get("status"),
        details["stock_master_sync"].get("status"),
        details["full_fy_ingestion"].get("status"),
    ]
    bad = [s for s in statuses if s not in ("OK", "already_running", "success")]
    if bad:
        messages.append(f"One or more sync legs did not report OK: {bad}")
    ok = not bad and details.get("analytics_rebuild", {}).get("status") not in ("error",)
    return PhaseResult("sync", ok=ok, details=details, messages=messages)


def _reconcile_vouchers(
    runner: Runner, company: str, from_date: str, to_date: str, apply: bool = True
) -> dict[str, Any]:
    """Re-fetches each voucher entity for the whole window and removes
    stored records Tally no longer has — see
    agent_core/tally_history/voucher_reconciliation.py for the guards."""
    import utils.tally_connector as tc
    from utils.tally_company import target_company_context

    from agent_core.tally_history.keys import compute_stable_key
    from agent_core.tally_history.normalize import normalize_voucher_rows
    from agent_core.tally_history.voucher_reconciliation import reconcile_voucher_entity

    out: dict[str, Any] = {}
    with target_company_context(company):
        for entity_type, fetch_name, label in _VOUCHER_FETCHERS:
            fetch = getattr(tc, fetch_name)

            def _call(fetch=fetch):
                return fetch(from_date, to_date)

            try:
                df = runner.tally_call(f"re-fetch {entity_type}", _call)
                normalized = normalize_voucher_rows(df, label)
                for record in normalized:
                    record["source_company"] = company
                keys = {compute_stable_key(entity_type, r) for r in normalized}
                out[entity_type] = reconcile_voucher_entity(
                    entity_type=entity_type,
                    fetched_stable_keys=keys,
                    source_company=company,
                    from_date=from_date,
                    to_date=to_date,
                    apply=apply,
                )
            except Exception as e:  # noqa: BLE001
                out[entity_type] = {"error": f"{type(e).__name__}: {e}", "records_removed": 0}
    return out


def phase_verify_app(runner: Runner, company: str, fy: str, tally_last_voucher: str | None) -> PhaseResult:
    """Phase 3 — the app-vs-Tally comparison table."""
    runner.log("Phase 3 — app vs Tally")
    rows: list[Comparison] = []
    details: dict[str, Any] = {}
    messages: list[str] = []

    from_date, to_date_fy = fiscal_year_bounds(fy)
    today = date.today()
    to_date = min(to_date_fy, today.strftime("%Y%m%d"))
    month_from, month_to = month_bounds(today)

    import tally_mcp
    from utils.tally_company import target_company_context

    from agent_core.tally_history.bills_current import (
        PAYABLE,
        RECEIVABLE,
        current_payables,
        current_receivables,
        headline_for,
    )
    from agent_core.tally_history.data_as_of import get_tally_data_as_of_date

    # ── Data-as-of date (app) vs Tally's own last voucher date.
    #
    # `tally_last_voucher` comes from phase 1 on a full run. On a
    # standalone `--phase verify-app` there is no phase 1, and passing
    # None straight through made this row read UNAVAILABLE — which then
    # dragged the whole table's verdict to UNAVAILABLE even though every
    # other figure matched (seen live, 2026-12-12). Measure it here
    # instead when it was not handed in, so this phase is self-contained.
    if tally_last_voucher is None:
        per_type = _tally_last_voucher_dates(runner, company, fy)
        details["tally_last_voucher_by_type"] = per_type
        real = [d for d in per_type.values() if d]
        tally_last_voucher = max(real) if real else None
    app_as_of = get_tally_data_as_of_date()
    details["app_data_as_of"] = app_as_of
    details["tally_last_voucher_date"] = tally_last_voucher
    rows.append(compare_exact(
        "Last voucher date", app_as_of, tally_last_voucher,
        note="max across every voucher type, both sides",
    ))

    with target_company_context(company):
        # ── Outstanding headline + bill-wise, and every customer.
        bs_totals = runner.tally_call("Tally balance-sheet group totals", tally_mcp.get_balance_sheet_group_totals)
        # get_balance_sheet_group_totals() returns `groups` as a DICT
        # keyed by group name -> {"amount": abs, "raw_amount": signed}.
        raw_groups = bs_totals.get("groups") or {} if isinstance(bs_totals, dict) else {}
        groups = {name: entry.get("amount") for name, entry in raw_groups.items()}
        details["tally_balance_sheet_groups"] = groups
        tally_debtors = groups.get("Sundry Debtors")
        tally_creditors = groups.get("Sundry Creditors")

        app_headline = headline_for(RECEIVABLE)
        rows.append(compare_row(
            "Outstanding headline (Sundry Debtors)",
            app_headline.get("amount"), tally_debtors,
            note=app_headline.get("source_label"),
        ))

        tally_bills = runner.tally_call(
            "Tally bills receivable (all rows)",
            lambda: tally_mcp.get_outstanding_bills(as_on_date=to_date, limit=None),
        )
        app_receivables = current_receivables()
        if isinstance(tally_bills, dict) and tally_bills.get("status") == "success":
            rows.append(compare_row(
                "Outstanding bill-wise total",
                app_receivables.total if app_receivables.available else None,
                tally_bills.get("total_outstanding"),
            ))
            rows.append(compare_exact(
                "Open bills",
                app_receivables.bill_count if app_receivables.available else None,
                tally_bills.get("total_bills"),
            ))
            tally_by_party: dict[str, float] = {}
            for bill in tally_bills.get("bills") or []:
                party = (bill.get("party") or "").strip()
                if party:
                    tally_by_party[party] = tally_by_party.get(party, 0.0) + abs(float(bill.get("amount") or 0))
            app_by_party = {
                p["party"]: p["total_outstanding"] for p in app_receivables.by_party()
            } if app_receivables.available else {}
            party_result = compare_parties(app_by_party, tally_by_party)
            details["customers"] = party_result
            rows.append(compare_exact(
                "Customers with outstanding",
                len(app_by_party) or None, len(tally_by_party) or None,
            ))
            rows.append(Comparison(
                figure="**Every customer, app vs Tally**",
                app=f"{party_result['matched']} of {party_result['total']}",
                tally=party_result["total"],
                verdict=MATCH if party_result["all_match"] else MISMATCH,
                note=None if party_result["all_match"] else
                f"{len(party_result['mismatched'])} differ, "
                f"{len(party_result['app_only'])} app-only, {len(party_result['tally_only'])} Tally-only",
            ))
        else:
            messages.append("Tally's Bills Receivable report was unavailable — bill-wise rows could not be compared.")
            rows.append(Comparison("Outstanding bill-wise total", None, None, UNAVAILABLE))

        # ── Payables.
        app_payables_headline = headline_for(PAYABLE)
        rows.append(compare_row(
            "Total payables (Sundry Creditors)",
            app_payables_headline.get("amount"), tally_creditors,
        ))
        app_payables = current_payables()
        details["app_payables_billwise"] = app_payables.total if app_payables.available else None

        # ── Sales: FY and this month, against Tally's own Sales Register.
        tally_fy_sales = runner.tally_call(
            "Tally sales register (FY)",
            lambda: tally_mcp.get_sales_register(from_date, to_date),
        )
        tally_month_sales = runner.tally_call(
            "Tally sales register (this month)",
            lambda: tally_mcp.get_sales_register(month_from, month_to),
        )
        app_sales = _app_sales_totals(fy, today)
        details["app_sales"] = app_sales
        rows.append(compare_row(
            f"Sales FY {fy}",
            app_sales.get("fy_total"),
            (tally_fy_sales or {}).get("total_revenue"),
            known_gap=True,
            note="analytics store v_sales_vouchers vs Tally Sales Register",
        ))
        rows.append(compare_row(
            f"Sales {today.strftime('%b %Y')} (to date)",
            app_sales.get("month_total"),
            (tally_month_sales or {}).get("total_revenue"),
            known_gap=True,
        ))

        # ── Stock value.
        tally_stock = runner.tally_call(
            "Tally stock summary total",
            lambda: tally_mcp.get_stock_summary_total_value(from_date, to_date),
        )
        app_stock = _app_stock_value()
        details["app_stock"] = app_stock
        rows.append(compare_row(
            "Stock closing value",
            app_stock, (tally_stock or {}).get("total_value"),
            note="Stock Summary, all groups (sum of absolute group values)",
        ))

        # ── P&L.
        tally_pnl = runner.tally_call(
            "Tally profit & loss",
            lambda: tally_mcp.get_profit_loss(from_date, to_date),
        )
        details["tally_pnl"] = tally_pnl
        app_pnl = _app_pnl()
        details["app_pnl"] = app_pnl
        # The app's P&L is itself a live Tally read in Tally-only mode
        # (`smart_accounts._real_pl_from_tally()`), so agreement here is
        # near-tautological — said plainly rather than presented as an
        # independent confirmation. What this row DOES catch is the app
        # having silently fallen back to the heuristic estimate, which is
        # exactly what happens when Tally is unreachable: `data_source`
        # then reads `heuristic_estimate` and the figure is not real.
        pnl_source = app_pnl.get("data_source")
        rows.append(compare_row(
            "P&L net profit",
            app_pnl.get("net_profit"), (tally_pnl or {}).get("net_profit"),
            known_gap=True,
            note=(
                f"app source: {pnl_source}"
                + (" — NOT real accounting data" if pnl_source == "heuristic_estimate" else "")
                + "; the app reads Tally's own P&L here, so this row checks for a silent fallback"
            ),
        ))

    details["rows"] = [r.to_dict() for r in rows]
    details["overall"] = overall_verdict(rows)
    details["table"] = render_comparison_table(rows)
    runner.log(details["table"])
    return PhaseResult("verify-app", ok=details["overall"] in (MATCH, WITHIN_KNOWN_GAP),
                       details=details, messages=messages)


def _app_sales_totals(fy: str, today: date) -> dict[str, Any]:
    """FY and month-to-date sales from the analytics store — the same
    `v_sales_vouchers` view PermaBot answers from."""
    try:
        from agent_core.analytics_store.build import get_connection

        con = get_connection(read_only=True)
        try:
            from agent_core.analytics_store.ask_views import create_ask_views

            create_ask_views(con)
            fy_total = con.execute(
                "SELECT SUM(sales_value) FROM v_sales_vouchers WHERE fiscal_year = ?", [fy]
            ).fetchone()[0]
            month_total = con.execute(
                "SELECT SUM(sales_value) FROM v_sales_vouchers WHERE month = ?",
                [today.strftime("%Y-%m")],
            ).fetchone()[0]
            max_date = con.execute("SELECT MAX(sale_date) FROM v_sales_vouchers").fetchone()[0]
            return {
                "fy_total": float(fy_total) if fy_total is not None else None,
                "month_total": float(month_total) if month_total is not None else None,
                "max_sale_date": str(max_date) if max_date else None,
            }
        finally:
            con.close()
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}", "fy_total": None, "month_total": None}


def _app_stock_value() -> float | None:
    """The app's own synced copy of Tally's Stock Summary grand total.

    The `stock` entity in the historical store is GROUP-level (that is
    what `fetch_stock_live()` returns — no EXPLODEFLAG), one row per
    top-level stock group, so the sum of the ABSOLUTE group values of the
    latest snapshot is exactly the same quantity
    `tally_mcp.get_stock_summary_total_value()` computes live. Absolute,
    not a plain sum: seven of this company's eight groups come back
    negative while "Services" comes back positive, and summing the signed
    values subtracts Services — the ₹78.9 L sign bug of 2026-12-09.

    Read through the snapshot MANIFEST, not the whole append-only entity:
    every past sync's rows are still in the store, so summing all of them
    would add up months of snapshots."""
    try:
        from agent_core.tally_history.bills_current import latest_snapshot_records

        records, _synced_at, _company = latest_snapshot_records("stock")
        if not records:
            return None
        return round(sum(abs(float((r.get("data") or {}).get("value") or 0)) for r in records), 2)
    except Exception:  # noqa: BLE001
        return None


def _app_pnl() -> dict[str, Any]:
    try:
        from smart_accounts import calculate_pl

        return calculate_pl() or {}
    except Exception as e:  # noqa: BLE001
        return {"error": f"{type(e).__name__}: {e}"}


def phase_eval(runner: Runner) -> PhaseResult:
    """Phase 4 — the PermaBot golden eval. CLAUDE.md: it must pass 100%."""
    runner.log("Phase 4 — PermaBot golden eval")
    details: dict[str, Any] = {}
    messages: list[str] = []
    try:
        from agent_core.analytics_store.eval_runner import run_golden_eval

        report = run_golden_eval()
        passed = report.passed
        total = report.total
        details["passed"] = passed
        details["total"] = total
        details["failures"] = [
            {"case_id": f.case_id, "language": f.language, "question": f.question, "detail": f.detail}
            for f in report.failures
        ]
        runner.log(f"    · golden eval {passed}/{total}")
        ok = passed is not None and passed == total
        if not ok:
            messages.append(f"Golden eval is {passed}/{total}, not 100% — CLAUDE.md requires 100% before reporting done.")
        return PhaseResult("eval", ok=ok, details=details, messages=messages)
    except Exception as e:  # noqa: BLE001
        details["error"] = f"{type(e).__name__}: {e}"
        return PhaseResult("eval", ok=False, details=details,
                           messages=[f"Golden eval could not run: {details['error']}"])


# ════════════════════════════════════════════════════════════
# REPORT
# ════════════════════════════════════════════════════════════


def render_report(phases: list[PhaseResult], started_at: str, args: argparse.Namespace) -> str:
    lines = [
        f"# After-Tally-restore run — {started_at[:10]}",
        "",
        f"Produced by `scripts/after_tally_restore.py` at {started_at}.",
        f"FY `{args.fy}`, throttle {args.throttle}s" + (", **dry run**" if args.dry_run else "") + ".",
        "",
        "| Phase | Result |",
        "|---|---|",
    ]
    for phase in phases:
        mark = "✅ ok" if phase.ok else ("⛔ BLOCKED" if phase.blocking else "❌ failed")
        lines.append(f"| {phase.name} | {mark} |")
    lines.append("")
    for phase in phases:
        lines.append(f"## {phase.name}")
        lines.append("")
        if phase.messages:
            for message in phase.messages:
                lines.append(f"- {message}")
            lines.append("")
        table = phase.details.get("table")
        if table:
            lines.append(table)
            lines.append("")
        customers = phase.details.get("customers")
        if customers:
            lines.append(
                f"Customers: {customers['matched']} of {customers['total']} match"
                + ("." if customers["all_match"] else
                   f"; {len(customers['mismatched'])} differ, {len(customers['app_only'])} app-only, "
                   f"{len(customers['tally_only'])} Tally-only.")
            )
            lines.append("")
            for row in customers["mismatched"][:20]:
                lines.append(f"- **{row['party']}** — app {_fmt(row['app'])}, Tally {_fmt(row['tally'])}")
            if customers["mismatched"]:
                lines.append("")
        lines.append("<details><summary>Raw detail</summary>")
        lines.append("")
        lines.append("```json")
        lines.append(json.dumps(
            {k: v for k, v in phase.details.items() if k not in ("table",)},
            indent=2, default=str,
        ))
        lines.append("```")
        lines.append("")
        lines.append("</details>")
        lines.append("")
    return "\n".join(lines)


PHASE_NAMES = ("verify-tally", "sync", "verify-app", "eval")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", choices=("all",) + PHASE_NAMES, default="all",
                        help="Run one phase only (default: all four, in order).")
    parser.add_argument("--fy", default=None, help="Fiscal year label, e.g. 2026-27 (default: the current one).")
    parser.add_argument("--dry-run", action="store_true",
                        help="Read-only: runs phases 1/3/4 and reports what phase 2 would do, writing nothing.")
    parser.add_argument("--no-reconcile", action="store_true",
                        help="Skip removing altered/deleted vouchers (they then stay counted — see the runbook).")
    parser.add_argument("--throttle", type=float, default=DEFAULT_THROTTLE_SECONDS,
                        help=f"Seconds between Tally requests (default {DEFAULT_THROTTLE_SECONDS}).")
    parser.add_argument("--report", default=None, help="Where to write the markdown report.")
    parser.add_argument("--quiet", action="store_true", help="Suppress progress output.")
    args = parser.parse_args(argv)

    args.fy = args.fy or fiscal_year_of(date.today())
    started_at = datetime.now(timezone.utc).isoformat()
    runner = Runner(throttle=args.throttle, verbose=not args.quiet)
    phases: list[PhaseResult] = []
    wanted = PHASE_NAMES if args.phase == "all" else (args.phase,)

    company: str | None = None
    tally_last_voucher: str | None = None

    if "verify-tally" in wanted:
        result = phase_verify_tally(runner)
        phases.append(result)
        if not result.ok:
            runner.log("\n⛔ Phase 1 failed — stopping before anything is written.")
            _write_report(phases, started_at, args, runner)
            return 2
        company = result.details.get("configured_default")
        tally_last_voucher = result.details.get("tally_last_voucher_date")
    else:
        from utils.tally_company import get_default_target_company

        company = get_default_target_company()

    if "sync" in wanted:
        if not company:
            runner.log("⛔ No configured target company — cannot sync.")
            return 2
        phases.append(phase_sync(
            runner, company=company, fy=args.fy,
            dry_run=args.dry_run, apply_reconciliation=not args.no_reconcile,
        ))

    if "verify-app" in wanted:
        if not company:
            from utils.tally_company import get_default_target_company

            company = get_default_target_company()
        phases.append(phase_verify_app(runner, company=company, fy=args.fy,
                                       tally_last_voucher=tally_last_voucher))

    if "eval" in wanted:
        phases.append(phase_eval(runner))

    _write_report(phases, started_at, args, runner)
    failed = [p.name for p in phases if not p.ok]
    if failed:
        runner.log(f"\n❌ Not clean: {', '.join(failed)}")
        return 1
    runner.log("\n✅ All requested phases passed.")
    return 0


def _write_report(phases: list[PhaseResult], started_at: str, args: argparse.Namespace, runner: Runner) -> None:
    path = Path(args.report) if args.report else (
        REPO_ROOT / "reference" / f"TALLY_RESTORE_RUN_{started_at[:10]}.md"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(phases, started_at, args), encoding="utf-8")
    runner.log(f"\nReport written to {path}")


if __name__ == "__main__":  # pragma: no cover — CLI entry point
    raise SystemExit(main())
