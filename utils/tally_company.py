"""Single source of truth for which Tally company(ies) this app targets,
and the one shared mechanism BOTH utils/tally_connector.py and
tally_mcp.py use to (a) tell Tally which company to answer from on every
outgoing request, and (b) verify Tally actually answered from a
configured company before anything gets written anywhere.

MASTER TASK v3 — company-targeting fix. Root cause of the real incident
this fixes (see reference/MASTER_V3_PROGRESS.md's "CRITICAL CORRECTION"
section): neither connector module ever told Tally which company to
answer from, and neither ever checked which company actually answered —
every request silently used whatever happened to be open in the
TallyPrime UI, with no error of any kind on a mismatch. A large share of
Part 2's own Tally-sourced figures turned out to have been read from the
wrong company as a direct result.

Multi-company fix (owner decision, 2026-11-04): the real business has
moved between TallyPrime company files over time (closed "Permaweld
Private Limited (from 1-Apr-24)", data up to 2025-07-23 -> open
"Permaweld Private Limited 2025-2026", data up to 2026-10-09 and
ongoing) — a single configured name can no longer describe "every
company this app has ever legitimately synced from." TALLY_COMPANIES
(root .env, a JSON list, ORDERED oldest-to-newest) replaces the single
TALLY_COMPANY string as the preferred config; TALLY_COMPANY is still
read as an automatic single-entry fallback when TALLY_COMPANIES is
unset, so nothing already configured or already tested against the
single-string form breaks.

Deliberately one small module, imported by both connector files, rather
than a copy of this logic in each — the exact duplication that let the
original bug go unnoticed in two places at once (the outstanding-parser
schema bug) is not repeated here.
"""
from __future__ import annotations

import contextvars
import json
import os
import re
from contextlib import contextmanager
from xml.sax.saxutils import escape

from dotenv import load_dotenv

load_dotenv()


def get_target_companies() -> list[dict]:
    """The ordered list of every company this app is configured to
    recognize, oldest first: [{"name": str, "from": "YYYY-MM-DD" | None,
    "to": "YYYY-MM-DD" | None}, ...]. "from"/"to" is each company's real
    data-ownership window (used for merge/dedup precedence — see
    agent_core/tally_history/company_merge.py), not Tally's own
    configured books period.

    Reads TALLY_COMPANIES (a JSON list) when set; falls back to the
    single TALLY_COMPANY string as a one-entry list (from/to both None)
    when TALLY_COMPANIES is unset — so every existing single-company
    config and test keeps working unchanged. Returns [] if neither is
    set, or if TALLY_COMPANIES is set but is not valid JSON (never
    raises — an unparseable config is "nothing configured", the same
    hard-stop CompanyMismatchError case as truly unset)."""
    raw = os.getenv("TALLY_COMPANIES", "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return []
        if not isinstance(parsed, list):
            return []
        companies = []
        for entry in parsed:
            if isinstance(entry, dict) and entry.get("name"):
                companies.append({
                    "name": str(entry["name"]).strip(),
                    "from": entry.get("from"),
                    "to": entry.get("to"),
                })
        return companies

    single = os.getenv("TALLY_COMPANY", "").strip()
    return [{"name": single, "from": None, "to": None}] if single else []


def get_default_target_company() -> str | None:
    """The LAST entry in the ordered list — the company every default/
    daily/no-args sync run targets and that inject_current_company()
    stamps onto requests by default. None if nothing is configured."""
    companies = get_target_companies()
    return companies[-1]["name"] if companies else None


def get_target_company() -> str | None:
    """Back-compat alias for get_default_target_company() — every
    existing caller (inject_current_company below, and every test that
    predates the multi-company list) keeps working unchanged. New code
    should prefer get_default_target_company() for clarity, but this
    name is not deprecated — a module with exactly one configured
    company (the common case) has no other "default" to speak of."""
    return get_default_target_company()


def get_company_period(name: str) -> tuple[str | None, str | None]:
    """The configured ("from", "to") data-ownership window for a given
    company name (whitespace/case-insensitive match against the
    configured list) — (None, None) if the name isn't configured at
    all, or if configured with no period bounds. Used by the ingestion/
    merge pipeline to decide what date range to fetch and which
    company's data should win an overlapping period, never by the
    guard itself (the guard only cares whether a name is configured,
    not its period)."""
    target = _normalize(name)
    for company in get_target_companies():
        if _normalize(company["name"]) == target:
            return company.get("from"), company.get("to")
    return None, None


_STATIC_VARIABLES_OPEN_TAG = re.compile(r"<STATICVARIABLES>", re.IGNORECASE)

# Owner request, 2026-12-06 — real bug found live: run_ingestion()/
# run_master_sync()/run_stock_and_outstanding_sync() each call
# verify_target_company() to confirm which company Tally is ACTUALLY
# open as, and correctly accept any company in the configured list —
# but every individual fetch_*_live() call they go on to make still
# defaults to get_target_company() (always the LAST-configured/
# "default" company), independent of what was just verified. This
# never surfaced while the genuinely-open company and the configured
# default happened to always be the same one; the moment a DIFFERENT
# (still valid) configured company was opened in Tally instead,
# verify_target_company() correctly reported it, but every subsequent
# fetch stamped the WRONG company, Tally rejected each one, and the
# connector's own per-call try/except silently returned empty
# DataFrames — confirmed live: all 3 scheduled jobs reported
# status "OK" with zero records fetched for every single entity type.
#
# Fix: a contextvar-based override, set by those three callers right
# after verification succeeds, so every fetch made within that `with`
# block targets the SAME real, verified company — without needing to
# thread a `company` parameter through every one of the ~15 individual
# fetch_*_live() functions. contextvars (not a plain module global) so
# this stays correct even though try_start_run() executes the actual
# sync inside a background thread — the override is always set AND
# read from within that same thread's own call stack, never across
# threads, which is exactly the case contextvars handle correctly.
_target_company_override: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "_target_company_override", default=None
)


@contextmanager
def target_company_context(company: str | None):
    """Overrides which company inject_current_company() stamps onto
    every request made within this `with` block, regardless of what
    get_target_company() would otherwise return — used by the three
    real sync entry points to scope every live fetch they make to the
    SAME company verify_target_company() just confirmed is open.
    `company=None` is a harmless no-op (falls through to the normal
    get_target_company() default), so callers never need a conditional
    around this."""
    token = _target_company_override.set(company)
    try:
        yield
    finally:
        _target_company_override.reset(token)


def non_default_company_warning(actual: str | None) -> str | None:
    """None when `actual` (the REAL company verify_target_company() just
    confirmed is open) matches .env's configured DEFAULT company
    (get_default_target_company()) — otherwise a loud, human-readable
    warning string. Every real sync entry point appends this to its own
    `errors` list when present, so a run against a valid-but-unexpected
    company never finishes silently "successful" with no explanation,
    even though (now that every fetch is correctly scoped via
    target_company_context() above) the data itself is captured
    correctly, not mis-attributed."""
    default = get_default_target_company()
    if not default or not actual:
        return None
    if _normalize(actual) == _normalize(default):
        return None
    return (
        f"NON_DEFAULT_COMPANY_OPEN: Tally is open as \"{actual}\", not the configured "
        f"default \"{default}\" — every record this run fetched is correctly tagged to "
        f"\"{actual}\" (not mis-attributed to the wrong company), but this is an unusual "
        f"state worth confirming was intentional."
    )


def inject_current_company(xml_body: str, company: str | None = None) -> str:
    """Inserts <SVCURRENTCOMPANY>...</SVCURRENTCOMPANY> as the first child
    of the request's <STATICVARIABLES> block — every real request shape
    in both connector files has exactly one such block (confirmed by
    reading every REQUESTDESC/EXPORTDATA-style request in tally_connector.
    py and tally_mcp.py, and the EXPORT/DATA/DESC/TDL-style master-data
    request in tally_connector.py's _fetch_collection_rows()), so one
    string substitution covers every report/collection this app fetches
    without needing to touch each request-building function individually.

    `company` overrides the configured value (mainly for tests, and for
    a deliberate one-off ingestion targeting a SPECIFIC configured
    company that isn't the default — e.g. a historical backfill). When
    not given, falls back to target_company_context()'s active override
    (set by the three real sync entry points for the duration of a run,
    once they've verified which company Tally is actually open as) —
    and only when THAT is also unset does it fall back further to
    get_target_company() (the plain, un-verified configured default). A
    request with no STATICVARIABLES block, or no company configured at
    all, is returned UNCHANGED — never an error here; a connectivity-only
    ping (e.g. a bare GET to the Tally root URL) has no STATICVARIABLES
    block and nothing to scope, and an unconfigured company is a decision
    for the caller (see verify_target_company below, which DOES treat it
    as a hard failure for a real sync/report run)."""
    if company is None:
        company = _target_company_override.get()
    if company is None:
        company = get_target_company()
    if not company:
        return xml_body
    tag = f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>"
    return _STATIC_VARIABLES_OPEN_TAG.sub(lambda m: m.group(0) + tag, xml_body, count=1)


class CompanyMismatchError(Exception):
    """Raised by verify_target_company() when Tally answers from a
    company that isn't anywhere in the configured list, when no company
    is open at all, or when nothing is configured at all. Every sync/
    report entry point must catch this and abort WITHOUT writing or
    ingesting anything — never proceed against an unrecognized company."""

    def __init__(self, configured: list[str] | None, actual: str | None):
        self.configured_companies = configured or []
        # Back-compat single-string view: the one configured name when
        # exactly one is configured (the common case, and every pre-
        # multi-company test's own expectation), else a short joined
        # summary — never silently drops information for a 2+ company
        # config just to keep this field a single clean name.
        self.configured = (
            self.configured_companies[0] if len(self.configured_companies) == 1
            else (" / ".join(self.configured_companies) if self.configured_companies else None)
        )
        self.actual = actual
        if not self.configured_companies:
            message = "Tally: wrong company open (no TALLY_COMPANIES/TALLY_COMPANY configured in .env)"
        elif actual is None:
            message = f"Tally: wrong company open (configured {self.configured_companies!r}, Tally is unreachable or no company is open)"
        else:
            message = f"Tally: wrong company open (configured {self.configured_companies!r}, Tally answered {actual!r})"
        super().__init__(message)


def _normalize(name: str) -> str:
    return " ".join(name.strip().split()).lower()


def verify_target_company(get_company_name_fn) -> str:
    """Calls get_company_name_fn() — the caller's own, already-existing
    get_company_name() (injected rather than imported directly, so this
    module never grows a second, competing way to ask Tally who it is) —
    and raises CompanyMismatchError unless the result matches ANY company
    in the configured list (whitespace/case-insensitive — Tally's own
    display name is otherwise exact). Returns the verified, real company
    name Tally actually answered with (not necessarily the default —
    whichever configured company genuinely has its data open right now)
    on success, for the caller to record as source_company alongside
    whatever it goes on to ingest. Never catches or swallows anything on
    behalf of the caller beyond wrapping get_company_name_fn's own
    failure into the same CompanyMismatchError shape, so every failure
    mode (unconfigured, unreachable, wrong company) is one exception
    type for callers to handle uniformly."""
    companies = get_target_companies()
    configured_names = [c["name"] for c in companies]
    if not companies:
        raise CompanyMismatchError(None, None)
    try:
        actual = get_company_name_fn()
    except Exception as e:  # noqa: BLE001 — any fetch failure here is a verification failure, not a crash
        raise CompanyMismatchError(configured_names, None) from e
    if not actual:
        raise CompanyMismatchError(configured_names, actual)
    actual_norm = _normalize(str(actual))
    if not any(_normalize(c["name"]) == actual_norm for c in companies):
        raise CompanyMismatchError(configured_names, actual)
    return actual
