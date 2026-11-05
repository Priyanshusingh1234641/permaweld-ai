"""MASTER TASK v3, Fix 9 — shared, low-level Tally XML utilities.

Item 9's plan (reference/FIXES_4_9_PROGRESS.md) found three genuinely
duplicate pieces of logic independently written in both
utils/tally_connector.py (the live historical-sync pipeline) and
tally_mcp.py (the separate tally_agent.py mini-agent): host/port config
loading, float parsing, and XML control-character sanitization. Both
modules' own function names stay as thin wrappers around this module —
tests in both tests/test_phase100_tally_readonly_connection.py and
tests/test_phase104_tally_mcp_fixes.py call them directly by name, and
neither module's own callers change.

The higher-level fetch/parse/report functions in both modules are
deliberately NOT touched here — see the plan for why that part of a
full merge is not safe to do in the same pass.
"""
from __future__ import annotations

import json
import os
import re

CONFIG_FILE = r"C:\Users\rajpu\Desktop\permaweld_ai\data\tally_config.json"

_NUMERIC_CHAR_REF_RE = re.compile(r"&#(x?)([0-9A-Fa-f]+);")
_RAW_INVALID_XML_CHAR_RE = re.compile(
    "[^" + "\t\n\r" + chr(0x20) + "-" + chr(0xD7FF) + chr(0xE000) + "-" + chr(0xFFFD) + chr(0x10000) + "-" + chr(0x10FFFF) + "]"
)


def load_config() -> dict:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                return json.load(f)
        except Exception:  # noqa: BLE001 — a bad config file must never crash the caller
            pass
    return {"host": "localhost", "port": 9000}


def get_url() -> str:
    cfg = load_config()
    host = cfg.get("host", "localhost")
    port = cfg.get("port", 9000)
    if not host.startswith("http"):
        host = f"http://{host}"
    return f"{host}:{port}"


def safe_float(txt) -> float:
    """The more robust of the two previously-independent versions —
    also strips spaces (tally_mcp's own version did this, utils.
    tally_connector's did not, so e.g. "1 234.56" silently became 0.0
    there). Fixes that one real, minor inconsistency; never a behavior
    change for any value either version already parsed correctly."""
    try:
        return float(str(txt).replace(",", "").replace(" ", "").strip())
    except Exception:  # noqa: BLE001
        return 0.0


def is_valid_xml_char(codepoint: int) -> bool:
    return (
        codepoint in (0x9, 0xA, 0xD)
        or 0x20 <= codepoint <= 0xD7FF
        or 0xE000 <= codepoint <= 0xFFFD
        or 0x10000 <= codepoint <= 0x10FFFF
    )


def strip_invalid_xml_char_refs(text: str) -> str:
    """Removes only numeric character references (&#N; / &#xN;) that
    resolve to a codepoint XML 1.0 forbids — never touches any other
    text, so a real, valid character in a party/ledger/product name is
    never altered."""
    def _repl(m: "re.Match[str]") -> str:
        is_hex, digits = m.group(1), m.group(2)
        codepoint = int(digits, 16) if is_hex else int(digits)
        return m.group(0) if is_valid_xml_char(codepoint) else ""
    return _NUMERIC_CHAR_REF_RE.sub(_repl, text)


def strip_raw_invalid_xml_chars(text: str) -> str:
    return _RAW_INVALID_XML_CHAR_RE.sub("", text)


def sanitize_xml(text: str) -> str:
    """Strips numeric character references and raw control bytes that
    XML 1.0 forbids but that real, large Tally responses can genuinely
    contain (e.g. a voucher's internal <STATKEY> uses a raw ASCII 0x05
    separator) — without this, ET.fromstring() can raise ParseError on
    an otherwise-valid, real response. Same two-step order both modules
    already used independently."""
    text = strip_invalid_xml_char_refs(text)
    return strip_raw_invalid_xml_chars(text)
