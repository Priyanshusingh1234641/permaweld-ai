"""Team activity in the 7 PM report — the MD's brief, 2026-12-14.

HERMETIC: `build_team_activity` is a pure function over injected audit
entries, so no test here reads the real audit log. Each class still
fingerprints it and fails in teardown if it moved, per CLAUDE.md.

Synthetic actors throughout except where a real NAME is unavoidable to
pin a real parsing bug — and even then only a first name that already
appears in the committed codebase's own fixtures.
"""
from __future__ import annotations

import hashlib
import unittest

from agent_core.contribution.config import REPO_ROOT
from agent_core.daily_reporting.business_report_digest import (
    _SECTION_TITLES,
    build_extended_daily_report,
    format_extended_daily_report_email,
)
from agent_core.daily_reporting.team_activity import (
    build_team_activity,
    build_team_activity_section,
    parse_actor,
)

REAL_LOG = REPO_ROOT / "data" / "audit_log" / "audit_log.jsonl"


def _fp():
    if not REAL_LOG.exists():
        return (-1, "")
    data = REAL_LOG.read_bytes()
    return (len(data), hashlib.sha256(data).hexdigest())


class _Hermetic(unittest.TestCase):
    def setUp(self):
        self._before = _fp()
        self.addCleanup(lambda: self.assertEqual(
            _fp(), self._before, "the real audit log changed during a team-activity test"
        ))


def _entry(ts, actor, action):
    return {"timestamp": ts, "actor": actor, "action": action, "details": {}}


class TestActorParsing(_Hermetic):
    def test_the_bracketed_word_is_the_role_not_the_username(self):
        """The bug this pins, found against the real log.

        For desk1/desk2/desk3 the username and the role are the same
        word, so a parser with them swapped looks right on every desk
        entry. It fails only on an actor where they differ — and the one
        such actor, the QA account, then vanished from the report
        entirely instead of appearing under MD.
        """
        parsed = parse_actor("test_qa (md) - QA")
        self.assertEqual(parsed["username"], "test_qa")
        self.assertEqual(parsed["role"], "md")
        self.assertEqual(parsed["person"], "QA")

    def test_a_desk_actor_parses_into_all_three_parts(self):
        parsed = parse_actor("desk2 (desk2) - Mani")
        self.assertEqual((parsed["role"], parsed["username"], parsed["person"]), ("desk2", "desk2", "Mani"))

    def test_a_bare_role_name_is_accepted(self):
        self.assertEqual(parse_actor("desk1")["role"], "desk1")

    def test_a_bare_person_name_is_never_given_a_desk(self):
        # Attributing a person to the wrong desk in a report the MD reads
        # would be worse than leaving them unattributed.
        parsed = parse_actor("Some Person")
        self.assertIsNone(parsed["role"])
        self.assertEqual(parsed["person"], "Some Person")

    def test_the_system_actor_has_no_desk(self):
        self.assertIsNone(parse_actor("system (Priyanshu)")["role"])

    def test_an_empty_actor_does_not_crash(self):
        self.assertEqual(parse_actor(None)["display"], "unknown")
        self.assertEqual(parse_actor("")["display"], "unknown")


class TestActivityCounts(_Hermetic):
    def setUp(self):
        super().setUp()
        self.entries = [
            _entry("2026-12-14T04:00:00+00:00", "desk1 (desk1) - Test Person A", "quotation.created"),
            _entry("2026-12-14T05:00:00+00:00", "desk1 (desk1) - Test Person A", "quotation.created"),
            _entry("2026-12-14T06:00:00+00:00", "desk2 (desk2) - Test Person B", "awarded.created"),
            _entry("2026-12-14T06:30:00+00:00", "desk2 (desk2) - Test Person B", "awarded.updated"),
            _entry("2026-12-14T07:00:00+00:00", "desk3 (desk3) - Test Person C", "login.code_sent"),
            # Admin — must be excluded from desk counts.
            _entry("2026-12-14T08:00:00+00:00", "system (Priyanshu)", "user.active_changed"),
            # An action with no group — counted as "other", never dropped.
            _entry("2026-12-14T09:00:00+00:00", "desk1 (desk1) - Test Person A", "rfq.rejected"),
            # A different day — must not appear.
            _entry("2026-12-13T04:00:00+00:00", "desk1 (desk1) - Test Person A", "quotation.created"),
        ]

    def activity(self, for_date="2026-12-14", **kw):
        return build_team_activity(self.entries, for_date=for_date, **kw)

    def test_only_the_requested_date_is_counted(self):
        act = self.activity()
        self.assertEqual(act["audit_entries_on_date"], 7)
        self.assertEqual(act["desks"]["desk1"]["counts"]["quotations_created"], 2)

    def test_each_desk_is_counted_separately(self):
        desks = self.activity()["desks"]
        self.assertEqual(set(desks), {"desk1", "desk2", "desk3"})
        self.assertEqual(desks["desk2"]["counts"], {"awards_created": 1, "awards_edited": 1})

    def test_people_are_broken_out_under_their_desk(self):
        people = self.activity()["people"]
        self.assertIn("Test Person A (Desk 1 — Sales)", people)
        self.assertEqual(people["Test Person A (Desk 1 — Sales)"]["counts"]["quotations_created"], 2)

    def test_admin_actions_are_excluded_from_desk_counts_and_reported(self):
        act = self.activity()
        self.assertEqual(act["admin_actions_excluded"], 1)
        for info in act["desks"].values():
            self.assertNotIn("user.active_changed", info["counts"])

    def test_an_ungrouped_action_is_counted_not_dropped(self):
        # A silently ignored action class is how a report starts
        # under-reporting without anyone noticing.
        self.assertEqual(self.activity()["other_recorded_actions"], {"rfq.rejected": 1})

    def test_a_login_code_is_never_reported_as_a_login(self):
        lines = build_team_activity_section(self.activity())
        text = " ".join(lines)
        self.assertIn("login codes sent", text)
        self.assertNotIn("logged in", text)

    def test_a_day_with_no_activity_says_so_without_implying_idleness(self):
        lines = build_team_activity_section(self.activity(for_date="2020-01-01"))
        text = " ".join(lines)
        self.assertIn("No audited desk activity", text)
        self.assertIn("not an attendance record", text)

    def test_an_unattributable_actor_is_reported_as_such(self):
        entries = [_entry("2026-12-14T04:00:00+00:00", "Some Person", "quotation.created")]
        act = build_team_activity(entries, for_date="2026-12-14")
        self.assertEqual(act["unattributed"], {"quotations_created": 1})
        self.assertIn("could not be attributed", " ".join(build_team_activity_section(act)))

    def test_the_basis_names_its_sources_and_disclaims_monitoring(self):
        basis = self.activity()["basis"]
        self.assertIn("audit log", basis)
        self.assertIn("no screen, keystroke or idle tracking", basis)
        self.assertIn("not attendance", basis)


class TestPendingItems(_Hermetic):
    def test_expired_quotations_are_the_pending_list(self):
        act = build_team_activity(
            [], for_date="2026-12-14",
            quotation_status={
                "Q-1": {"quote_no": "Q-1", "status": "EXPIRED", "updated_at": "2026-09-30T00:00:00+00:00"},
                "Q-2": {"quote_no": "Q-2", "status": "EXPIRED", "updated_at": "2026-10-30T00:00:00+00:00"},
                "Q-3": {"quote_no": "Q-3", "status": "WON", "updated_at": "2026-11-30T00:00:00+00:00"},
            },
        )
        self.assertEqual(act["pending"]["expired_quotations"], 2)
        self.assertEqual(act["pending"]["quotation_status_counts"], {"EXPIRED": 2, "WON": 1})

    def test_only_three_are_listed_for_chasing(self):
        status = {
            f"Q-{i}": {"quote_no": f"Q-{i}", "status": "EXPIRED", "updated_at": f"2026-01-{i:02d}T00:00:00+00:00"}
            for i in range(1, 9)
        }
        act = build_team_activity([], for_date="2026-12-14", quotation_status=status)
        self.assertEqual(act["pending"]["expired_quotations"], 8)
        self.assertEqual(len(act["pending"]["top_3_expired"]), 3)

    def test_nothing_pending_is_stated_positively(self):
        act = build_team_activity([], for_date="2026-12-14", quotation_status={})
        self.assertIn("no quotations are past validity", " ".join(build_team_activity_section(act)))

    def test_a_malformed_status_record_does_not_crash(self):
        act = build_team_activity(
            [], for_date="2026-12-14",
            quotation_status={"Q-1": "not a dict", "Q-2": {"status": "EXPIRED"}},
        )
        self.assertEqual(act["pending"]["expired_quotations"], 1)


class TestReportIntegration(_Hermetic):
    def _report(self, team_activity=None):
        kwargs = dict(
            briefing={"sections": {"sales": ["Sales line"]}, "generated_by": "test"},
            outstanding_data={}, tender_summary={}, pending_approval_reasons=[],
            dispatch_rows=[], dispatch_as_of_date=None, recommendation_feed=[],
        )
        if team_activity is not None:
            kwargs["team_activity"] = team_activity
        return build_extended_daily_report(**kwargs)

    def test_the_section_is_absent_unless_asked_for(self):
        # Every existing caller must keep the exact report it already
        # produces — the parameter defaults to None for that reason.
        self.assertNotIn("team_activity", self._report()["sections"])

    def test_the_section_appears_when_activity_is_passed(self):
        act = build_team_activity(
            [_entry("2026-12-14T04:00:00+00:00", "desk1 (desk1) - Test Person A", "quotation.created")],
            for_date="2026-12-14",
        )
        report = self._report(act)
        self.assertIn("team_activity", report["sections"])
        self.assertTrue(report["sections"]["team_activity"])

    def test_it_has_a_title_and_is_marked_md_only(self):
        self.assertIn("team_activity", _SECTION_TITLES)
        self.assertIn("MD ONLY", _SECTION_TITLES["team_activity"])

    def test_it_renders_into_the_email_body(self):
        act = build_team_activity(
            [_entry("2026-12-14T04:00:00+00:00", "desk2 (desk2) - Test Person B", "awarded.created")],
            for_date="2026-12-14",
        )
        subject, body = format_extended_daily_report_email(
            self._report(act), "2026-12-14 19:00", "14 December 2026"
        )
        self.assertIn("TEAM ACTIVITY TODAY (MD ONLY)", body)
        self.assertIn("award entries created", body)
        self.assertIn("Permaweld Daily Business Report", subject)

    def test_the_section_sits_before_the_risks_section(self):
        # Ordering is by _SECTION_TITLES; activity belongs with the
        # operational detail, above the risk commentary.
        keys = list(_SECTION_TITLES)
        self.assertLess(keys.index("team_activity"), keys.index("risks"))


if __name__ == "__main__":
    unittest.main()
