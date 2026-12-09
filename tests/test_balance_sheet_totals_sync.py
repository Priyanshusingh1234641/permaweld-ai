"""Balance Sheet group-total sync — the headline receivables figure.

Regression cover for the 2026-12-09 incident: Tally answered
get_company_name() with "Unknown Company" shortly after the laptop
restarted (while the restored company was still settling). In that state
the "Balance Sheet" report still returns a well-formed, status-"success"
response — just not for these books, so neither tracked group appears in
it. fetch_and_store() counted that as {"status": "OK", "groups_stored":
0}, and ingestion.py only records an error when status != "OK", so the
sync reported success while silently keeping the previous day's
receivables headline: ₹1,22,96,036.68 persisted while Tally's live
Sundry Debtors was ₹1,38,87,990.71.

Hermetic: tally_mcp is replaced with a stub, the store is a tmp_path, no
network and no real data store is touched.
"""
from __future__ import annotations

import json
import sys
import types

import pytest

import agent_core.tally_history.balance_sheet_totals as bst

COMPANY = "Permaweld Private Limited 2026-27"
STALE_DEBTORS = 12296036.68
LIVE_DEBTORS = 13887990.71
LIVE_CREDITORS = 1706449.04


@pytest.fixture
def stub_tally(monkeypatch):
    """Installs a fake `tally_mcp` whose Balance Sheet answer the test
    chooses. fetch_and_store() imports it inside the function, so
    patching sys.modules is enough and nothing real is imported."""

    def _install(answer):
        module = types.ModuleType("tally_mcp")
        module.get_balance_sheet_group_totals = lambda from_date, to_date: answer
        monkeypatch.setitem(sys.modules, "tally_mcp", module)

    return _install


@pytest.fixture
def seeded_store(tmp_path, monkeypatch):
    """A store already holding yesterday's (now stale) headline."""
    monkeypatch.setattr(bst, "_current_company", lambda: COMPANY)
    (tmp_path / bst.DEFAULT_STORE_FILE).write_text(
        json.dumps(
            {
                "companies": {
                    COMPANY: {
                        bst.SUNDRY_DEBTORS: {
                            "amount": STALE_DEBTORS,
                            "synced_at": "2026-12-08T05:43:13+00:00",
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def _stored(store_dir) -> dict:
    return json.loads((store_dir / bst.DEFAULT_STORE_FILE).read_text(encoding="utf-8"))


# ── the bug ──────────────────────────────────────────────────────────


def test_balance_sheet_without_tracked_groups_is_not_reported_ok(seeded_store, stub_tally):
    """The regression. A parsed-but-wrong-company Balance Sheet must not
    come back as status OK — that is what made the stale headline
    silent."""
    stub_tally({"status": "success", "groups": {"Profit & Loss A/c": {"amount": 1.0, "raw_amount": 1.0}}})

    result = bst.fetch_and_store(store_dir=seeded_store)

    assert result["status"] == "FAILED", (
        "a Balance Sheet containing none of the tracked groups stored nothing, "
        "so it must not report OK — ingestion.py records an error only on non-OK"
    )
    assert result["groups_stored"] == 0
    assert bst.SUNDRY_DEBTORS in result["reason"]
    assert bst.SUNDRY_CREDITORS in result["reason"]


def test_stale_values_are_kept_but_flagged_when_the_fetch_finds_nothing(seeded_store, stub_tally):
    """Stale-but-real beats blank: the previous amount survives. What
    changed is that the caller is now told it is stale."""
    stub_tally({"status": "success", "groups": {}})

    result = bst.fetch_and_store(store_dir=seeded_store)

    assert result["status"] == "FAILED"
    assert "stale" in result["reason"].lower()
    kept = _stored(seeded_store)["companies"][COMPANY][bst.SUNDRY_DEBTORS]
    assert kept["amount"] == STALE_DEBTORS, "the real previous value must not be blanked"
    assert kept["synced_at"] == "2026-12-08T05:43:13+00:00", (
        "a failed fetch must not re-stamp synced_at — that would hide the staleness"
    )


def test_attempt_is_recorded_even_when_nothing_was_stored(seeded_store, stub_tally):
    """The attempt itself is still visible, so a repeatedly-failing
    refresh can be distinguished from one that never ran."""
    stub_tally({"status": "success", "groups": {}})

    bst.fetch_and_store(store_dir=seeded_store)

    assert _stored(seeded_store).get("last_attempt_at"), "the attempt must be timestamped"


# ── the healthy paths, unchanged ─────────────────────────────────────


def test_both_groups_present_stores_and_reports_ok(seeded_store, stub_tally):
    stub_tally(
        {
            "status": "success",
            "groups": {
                bst.SUNDRY_DEBTORS: {"amount": LIVE_DEBTORS, "raw_amount": -LIVE_DEBTORS},
                bst.SUNDRY_CREDITORS: {"amount": LIVE_CREDITORS, "raw_amount": LIVE_CREDITORS},
            },
        }
    )

    result = bst.fetch_and_store(store_dir=seeded_store)

    assert result["status"] == "OK"
    assert result["groups_stored"] == 2
    assert result["groups_missing"] == []
    entry = _stored(seeded_store)["companies"][COMPANY]
    assert entry[bst.SUNDRY_DEBTORS]["amount"] == LIVE_DEBTORS
    assert entry[bst.SUNDRY_CREDITORS]["amount"] == LIVE_CREDITORS


def test_partial_fetch_stores_what_it_got_and_names_what_it_missed(seeded_store, stub_tally):
    """One group present is a real, usable refresh — not a failure — but
    the missing one is named rather than passed over in silence."""
    stub_tally(
        {
            "status": "success",
            "groups": {bst.SUNDRY_DEBTORS: {"amount": LIVE_DEBTORS, "raw_amount": -LIVE_DEBTORS}},
        }
    )

    result = bst.fetch_and_store(store_dir=seeded_store)

    assert result["status"] == "OK"
    assert result["groups_stored"] == 1
    assert result["groups_missing"] == [bst.SUNDRY_CREDITORS]


def test_tally_error_status_still_fails_without_touching_the_store(seeded_store, stub_tally):
    stub_tally({"status": "error", "message": "connection refused"})

    result = bst.fetch_and_store(store_dir=seeded_store)

    assert result["status"] == "FAILED"
    kept = _stored(seeded_store)["companies"][COMPANY][bst.SUNDRY_DEBTORS]
    assert kept["amount"] == STALE_DEBTORS


def test_the_headline_read_surfaces_the_stale_timestamp(seeded_store, stub_tally):
    """get_group_total() must keep reporting the OLD synced_at after a
    failed refresh, so the UI can show how stale the headline is."""
    stub_tally({"status": "success", "groups": {}})

    total = bst.get_group_total(bst.SUNDRY_DEBTORS, store_dir=seeded_store, allow_live_refresh=True)

    assert total.available is True
    assert total.amount == STALE_DEBTORS
    assert total.synced_at == "2026-12-08T05:43:13+00:00"
