"""Single source of truth for which Tally company this app targets, and
the one shared mechanism BOTH utils/tally_connector.py and tally_mcp.py
use to (a) tell Tally which company to answer from on every outgoing
request, and (b) verify Tally actually answered from that company before
anything gets written anywhere.

MASTER TASK v3 — company-targeting fix. Root cause of the real incident
this fixes (see reference/MASTER_V3_PROGRESS.md's "CRITICAL CORRECTION"
section): neither connector module ever told Tally which company to
answer from, and neither ever checked which company actually answered —
every request silently used whatever happened to be open in the
TallyPrime UI, with no error of any kind on a mismatch. A large share of
Part 2's own Tally-sourced figures turned out to have been read from the
wrong company as a direct result.

Deliberately one small module, imported by both connector files, rather
than a copy of this logic in each — the exact duplication that let the
original bug go unnoticed in two places at once (the outstanding-parser
schema bug) is not repeated here.
"""
from __future__ import annotations

import os
import re
from xml.sax.saxutils import escape

from dotenv import load_dotenv

load_dotenv()


def get_target_company() -> str | None:
    """The configured target company (root .env's TALLY_COMPANY), or None
    if unset/blank. Deliberately does NOT call load_dotenv() on every
    call (only once, at module import time, above) — confirmed the hard
    way while writing this module's own tests: load_dotenv() only fills
    in variables NOT already present in os.environ, so calling it again
    after a test deliberately pops TALLY_COMPANY (to simulate "unset")
    would silently re-load the real value from the real .env file on
    disk, defeating the test. A real process that sets TALLY_COMPANY
    directly in its environment (no .env file at all) is unaffected
    either way."""
    value = os.getenv("TALLY_COMPANY", "").strip()
    return value or None


_STATIC_VARIABLES_OPEN_TAG = re.compile(r"<STATICVARIABLES>", re.IGNORECASE)


def inject_current_company(xml_body: str, company: str | None = None) -> str:
    """Inserts <SVCURRENTCOMPANY>...</SVCURRENTCOMPANY> as the first child
    of the request's <STATICVARIABLES> block — every real request shape
    in both connector files has exactly one such block (confirmed by
    reading every REQUESTDESC/EXPORTDATA-style request in tally_connector.
    py and tally_mcp.py, and the EXPORT/DATA/DESC/TDL-style master-data
    request in tally_connector.py's _fetch_collection_rows()), so one
    string substitution covers every report/collection this app fetches
    without needing to touch each request-building function individually.

    `company` overrides the configured value (mainly for tests); defaults
    to get_target_company(). A request with no STATICVARIABLES block, or
    no company configured at all, is returned UNCHANGED — never an error
    here; a connectivity-only ping (e.g. a bare GET to the Tally root
    URL) has no STATICVARIABLES block and nothing to scope, and an
    unconfigured company is a decision for the caller (see
    verify_target_company below, which DOES treat it as a hard failure
    for a real sync/report run)."""
    if company is None:
        company = get_target_company()
    if not company:
        return xml_body
    tag = f"<SVCURRENTCOMPANY>{escape(company)}</SVCURRENTCOMPANY>"
    return _STATIC_VARIABLES_OPEN_TAG.sub(lambda m: m.group(0) + tag, xml_body, count=1)


class CompanyMismatchError(Exception):
    """Raised by verify_target_company() when Tally answers from a
    different company than TALLY_COMPANY configures, when no company is
    open at all, or when TALLY_COMPANY itself is unset. Every sync/report
    entry point must catch this and abort WITHOUT writing or ingesting
    anything — never proceed against the wrong company."""

    def __init__(self, configured: str | None, actual: str | None):
        self.configured = configured
        self.actual = actual
        if configured is None:
            message = "Tally: wrong company open (TALLY_COMPANY is not configured in .env)"
        elif actual is None:
            message = f"Tally: wrong company open (configured {configured!r}, Tally is unreachable or no company is open)"
        else:
            message = f"Tally: wrong company open (configured {configured!r}, Tally answered {actual!r})"
        super().__init__(message)


def _normalize(name: str) -> str:
    return " ".join(name.strip().split()).lower()


def verify_target_company(get_company_name_fn) -> str:
    """Calls get_company_name_fn() — the caller's own, already-existing
    get_company_name() (injected rather than imported directly, so this
    module never grows a second, competing way to ask Tally who it is) —
    and raises CompanyMismatchError unless the result matches
    TALLY_COMPANY (whitespace/case-insensitive — Tally's own display
    name is otherwise exact). Returns the verified, real company name on
    success, for the caller to record alongside whatever it goes on to
    ingest. Never catches or swallows anything on behalf of the caller
    beyond wrapping get_company_name_fn's own failure into the same
    CompanyMismatchError shape, so every failure mode (unconfigured,
    unreachable, wrong company) is one exception type for callers to
    handle uniformly."""
    configured = get_target_company()
    if not configured:
        raise CompanyMismatchError(None, None)
    try:
        actual = get_company_name_fn()
    except Exception as e:  # noqa: BLE001 — any fetch failure here is a verification failure, not a crash
        raise CompanyMismatchError(configured, None) from e
    if not actual or _normalize(configured) != _normalize(str(actual)):
        raise CompanyMismatchError(configured, actual)
    return actual
