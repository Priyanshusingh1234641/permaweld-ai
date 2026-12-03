"""Editable quotation number + date (2026-12-02, tender desk blocker).

The tender desk was blocked: the quotation number was auto-allocated and
read-only (e.g. Q-361/12/2026), and the date was always "now" — but they
are entering OLD quotations, which have their own real numbers and dates.

What this covers:
  - the number is pre-filled but overridable on create, and changeable on
    an existing quotation;
  - the date is settable on create and changeable on edit;
  - uniqueness is enforced with the exact English message the desk sees
    ("Quotation number ... already exists");
  - the auto counter is highest-existing + 1 and never reuses a number,
    including after a manually-typed number jumps ahead of it;
  - renumbering renames the live PDF AND every _v1/_v2 backup, and is
    audited as quotation.number_changed with no customer data;
  - format validation stays permissive enough for the real historical
    series (Q-23, 001, QP-01, LL/TN/2026-27/O-QTN/...) while still
    refusing anything that would break the PDF filename.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

_tmp_dir: tempfile.TemporaryDirectory | None = None
_counter_patch = None


def setUpModule():
    """Point the counter file at a throwaway path for the whole module.

    This is not optional hygiene. The quotation counter lives in
    data/quote_counter.json, which is REAL (gitignored) business data, and
    allocating a number writes to it. An earlier version of this file
    silently advanced the live counter by 8 while testing the rejection
    paths, permanently burning quotation numbers Q-361..Q-368 out of the
    desk's series. Nothing in here may touch data/ again."""
    global _tmp_dir, _counter_patch
    from routers import quotation

    _tmp_dir = tempfile.TemporaryDirectory()
    _counter_patch = patch.object(quotation, "COUNTER_FILE", str(Path(_tmp_dir.name) / "quote_counter.json"))
    _counter_patch.start()


def tearDownModule():
    if _counter_patch is not None:
        _counter_patch.stop()
    if _tmp_dir is not None:
        _tmp_dir.cleanup()

EXISTING_FINAL_ENTRY = {
    "quote_no": "Q-170/11/2026",
    "date": "2026-11-20",
    "category": "Product",
    "client": "Old Client",
    "client_name": "Old Client",
    "client_addr": "", "client_city": "", "client_state": "Karnataka",
    "client_pin": "", "client_gstin": "", "client_state_code": "",
    "state": "Karnataka",
    "items": [{"sn_no": "", "product": "OMEGA 51", "description": "", "qty": 1, "uom": "NOS", "hsn": "34031900", "rate": 1000}],
    "is_igst": False,
    "add_pf": False,
    "subtotal": 1000.0,
    "gst_amt": 180.0,
    "grand_total": 1180,
    "terms": [],
    "scope": "",
    "status": "final",
    "file": "Quotation_Q-170_11_2026_Old_Client.pdf",
    "pdf_version": 2,
    "created_at": "2026-11-20 10:00",
    "saved_by": "desk1",
}

EXISTING_DRAFT_ENTRY = {
    **EXISTING_FINAL_ENTRY,
    "quote_no": "Q-180/11/2026",
    "status": "draft",
    "file": "",
    "pdf_version": 0,
}


def _action_body(**overrides):
    from routers.quotation import ClientInfo, QuotationActionRequest, QuoteItem

    defaults = dict(
        category="Product",
        client=ClientInfo(name="New Client Name", state="Karnataka"),
        items=[QuoteItem(product="OMEGA 51", qty=2, rate=1500)],
        add_pf=False,
        terms=["term 1"],
        scope="",
        saved_by="",
        acting_role="desk1",
        actor="desk1 (desk1)",
    )
    defaults.update(overrides)
    return QuotationActionRequest(**defaults)


class TestNumberValidation(unittest.TestCase):
    """Permissive on purpose — the real log already holds these shapes, and
    they have to stay enterable."""

    REAL_HISTORICAL_NUMBERS = [
        "Q-361/12/2026",
        "Q-01/04/2026",
        "001",
        "Q-003",
        "Q-23",
        "QP-01",
        "LL/TN/2026-27/O-QTN/ DEVI/PMB -02",
    ]

    def test_every_real_historical_number_is_accepted(self):
        from routers.quotation import _normalise_quote_no

        for number in self.REAL_HISTORICAL_NUMBERS:
            self.assertEqual(_normalise_quote_no(number), number, number)

    def test_surrounding_whitespace_is_trimmed(self):
        from routers.quotation import _normalise_quote_no

        self.assertEqual(_normalise_quote_no("  Q-361/12/2026  "), "Q-361/12/2026")

    def test_a_blank_number_is_rejected(self):
        from fastapi import HTTPException

        from routers.quotation import _normalise_quote_no

        for blank in ("", "   "):
            with self.assertRaises(HTTPException) as ctx:
                _normalise_quote_no(blank)
            self.assertEqual(ctx.exception.status_code, 400)
            self.assertIn("required", ctx.exception.detail)

    def test_characters_that_would_break_the_pdf_filename_are_rejected(self):
        from fastapi import HTTPException

        from routers.quotation import _normalise_quote_no

        for bad in (r"Q-361\12\2026", "Q-361:12", "Q*361", "Q?361", 'Q"361', "Q<361>", "Q|361"):
            with self.assertRaises(HTTPException) as ctx:
                _normalise_quote_no(bad)
            self.assertEqual(ctx.exception.status_code, 400, bad)

    def test_path_traversal_is_rejected(self):
        from fastapi import HTTPException

        from routers.quotation import _normalise_quote_no

        for bad in ("../secrets", "Q-1/../../x", "/Q-1", "Q-1/"):
            with self.assertRaises(HTTPException):
                _normalise_quote_no(bad)

    def test_an_over_long_number_is_rejected(self):
        from fastapi import HTTPException

        from routers.quotation import QUOTE_NO_MAX_LEN, _normalise_quote_no

        with self.assertRaises(HTTPException) as ctx:
            _normalise_quote_no("Q" * (QUOTE_NO_MAX_LEN + 1))
        self.assertEqual(ctx.exception.status_code, 400)
        self.assertIn("too long", ctx.exception.detail)

    def test_the_pattern_hint_is_a_warning_never_a_rejection(self):
        from routers.quotation import _pattern_warning

        self.assertIsNone(_pattern_warning("Q-361/12/2026"))
        self.assertIsNone(_pattern_warning("Q-23"))
        self.assertIsNone(_pattern_warning("001"))
        warning = _pattern_warning("LL/TN/2026-27/O-QTN/ DEVI/PMB -02")
        self.assertIsNotNone(warning)
        self.assertIn("saved as entered", warning)

    def test_the_warning_survives_an_http_header(self):
        """On the PDF paths this message travels as X-Number-Warning, and
        header values are latin-1. An em dash in it (the first version of
        this message had one) makes both Starlette and Express throw while
        sending, turning a successful PDF generation into a 500."""
        from routers.quotation import _header_safe, _pattern_warning

        warning = _pattern_warning("LL/TN/2026-27/O-QTN/ DEVI/PMB -02")
        warning.encode("latin-1")  # raises if a non-latin-1 character crept back in
        self.assertEqual(_header_safe(warning), warning)
        self.assertEqual(_header_safe("plain - dash"), "plain - dash")
        self.assertEqual(_header_safe("em—dash"), "emdash")


class TestAutoCounterIsHighestExistingPlusOne(unittest.TestCase):
    def test_next_number_is_one_past_the_highest_number_in_the_log(self):
        from routers import quotation

        log = [{"quote_no": "Q-23"}, {"quote_no": "Q-360/12/2026"}, {"quote_no": "QP-01"}]
        with patch.object(quotation, "_counter_last_num", return_value=0):
            self.assertEqual(quotation._peek_quote_no(log), f"Q-361/{quotation.datetime.now().strftime('%m/%Y')}")

    def test_a_number_the_counter_knows_but_the_log_lost_is_still_never_reused(self):
        """A deleted quotation must not free its number up again."""
        from routers import quotation

        with patch.object(quotation, "_counter_last_num", return_value=360):
            self.assertTrue(quotation._peek_quote_no([{"quote_no": "Q-12"}]).startswith("Q-361/"))

    def test_a_free_text_number_never_inflates_the_counter(self):
        """"LL/TN/2026-27/..." contains "2026" — counting that as a running
        number would jump the series to 2027."""
        from routers import quotation

        log = [{"quote_no": "LL/TN/2026-27/O-QTN/ DEVI/PMB -02"}, {"quote_no": "Q-360/12/2026"}]
        with patch.object(quotation, "_counter_last_num", return_value=0):
            self.assertTrue(quotation._peek_quote_no(log).startswith("Q-361/"))

    def test_peek_does_not_consume_the_number_but_commit_does(self):
        from routers import quotation

        log = [{"quote_no": "Q-360/12/2026"}]
        with patch.object(quotation, "_counter_last_num", return_value=360), \
             patch.object(quotation, "_write_counter") as mock_write:
            quotation._peek_quote_no(log)
            mock_write.assert_not_called()
            quotation._commit_quote_no(log)
            mock_write.assert_called_once_with(361)

    def test_a_manually_typed_number_pushes_the_counter_past_itself(self):
        """Otherwise the auto allocator would later hand out a number the
        desk has already used by hand."""
        from routers import quotation

        with patch.object(quotation, "_counter_last_num", return_value=360), \
             patch.object(quotation, "_write_counter") as mock_write:
            quote_no, warning = quotation._resolve_new_number([], "Q-500/12/2026")

        self.assertEqual(quote_no, "Q-500/12/2026")
        self.assertIsNone(warning)
        mock_write.assert_called_once_with(500)

    def test_a_manually_typed_number_below_the_counter_leaves_it_alone(self):
        """Entering an OLD quotation must not wind the live series back."""
        from routers import quotation

        with patch.object(quotation, "_counter_last_num", return_value=360), \
             patch.object(quotation, "_write_counter") as mock_write:
            quote_no, _ = quotation._resolve_new_number([], "Q-120/05/2026")

        self.assertEqual(quote_no, "Q-120/05/2026")
        mock_write.assert_not_called()


class TestUniqueness(unittest.TestCase):
    EXPECTED_MESSAGE = "Quotation number Q-360/12/2026 already exists"

    def test_creating_a_quotation_on_a_taken_number_is_refused_in_plain_english(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[{"quote_no": "Q-360/12/2026"}]), \
             patch.object(quotation, "_save_log") as mock_save:
            with self.assertRaises(HTTPException) as ctx:
                quotation.save_new(_action_body(quote_no="Q-360/12/2026"))

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail, self.EXPECTED_MESSAGE)
        mock_save.assert_not_called()

    def test_renumbering_onto_a_taken_number_is_refused_too(self):
        from fastapi import HTTPException

        from routers import quotation

        log = [dict(EXISTING_DRAFT_ENTRY), {"quote_no": "Q-360/12/2026", "saved_by": "desk1"}]
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log") as mock_save:
            with self.assertRaises(HTTPException) as ctx:
                quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-360/12/2026"))

        self.assertEqual(ctx.exception.status_code, 409)
        self.assertEqual(ctx.exception.detail, self.EXPECTED_MESSAGE)
        mock_save.assert_not_called()

    def test_re_saving_a_quotation_under_its_own_number_is_not_a_duplicate(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log"):
            result = quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-180/11/2026"))
        self.assertEqual(result["quote_no"], "Q-180/11/2026")


class TestEditableDate(unittest.TestCase):
    def test_a_new_quotation_is_stored_on_the_date_the_desk_typed(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "_commit_quote_no", return_value="Q-361/12/2026"):
            result = quotation.save_new(_action_body(quote_date="2026-05-08"))

        self.assertEqual(result["date"], "2026-05-08")
        self.assertEqual(mock_save.call_args[0][0][0]["date"], "2026-05-08")

    def test_a_blank_date_still_means_today(self):
        from routers import quotation

        today = quotation.datetime.now().strftime("%Y-%m-%d")
        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "_commit_quote_no", return_value="Q-361/12/2026"):
            quotation.save_new(_action_body(quote_date=""))

        self.assertEqual(mock_save.call_args[0][0][0]["date"], today)

    def test_an_unparseable_date_is_refused_in_plain_english(self):
        from fastapi import HTTPException

        from routers import quotation

        for bad in ("08/05/2026", "2026-13-01", "not a date", "2026-02-30"):
            with patch.object(quotation, "_load_log", return_value=[]):
                with self.assertRaises(HTTPException) as ctx:
                    quotation.save_new(_action_body(quote_date=bad))
            self.assertEqual(ctx.exception.status_code, 400, bad)
            self.assertIn("YYYY-MM-DD", ctx.exception.detail)

    def test_a_rejected_request_never_burns_a_quotation_number(self):
        """A number, once allocated, is gone for good. Allocating it before
        the rest of the request was validated silently punched gaps in the
        series — which is exactly how Q-361..Q-368 were lost once."""
        from fastapi import HTTPException

        from routers import quotation

        for body in (
            _action_body(quote_date="not a date"),
            _action_body(client=_client("")),
        ):
            with patch.object(quotation, "_load_log", return_value=[]), \
                 patch.object(quotation, "_save_log"), \
                 patch.object(quotation, "_write_counter") as mock_write:
                with self.assertRaises(HTTPException):
                    quotation.save_new(body)
            mock_write.assert_not_called()

    def test_generate_also_validates_the_date_before_allocating(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_write_counter") as mock_write:
            with self.assertRaises(HTTPException) as ctx:
                quotation.generate(_action_body(quote_date="31/12/2026"))

        self.assertEqual(ctx.exception.status_code, 400)
        mock_write.assert_not_called()

    def test_editing_the_date_of_an_existing_quotation_changes_it(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log") as mock_save:
            result = quotation.save_existing("Q-180/11/2026", _action_body(quote_date="2026-05-08"))

        self.assertEqual(result["date"], "2026-05-08")
        self.assertEqual(mock_save.call_args[0][0][0]["date"], "2026-05-08")

    def test_an_edit_that_does_not_touch_the_date_keeps_the_original(self):
        """Editing a quotation fixes its content — it doesn't re-issue it on
        today's date."""
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log") as mock_save:
            quotation.save_existing("Q-180/11/2026", _action_body(quote_date=""))

        self.assertEqual(mock_save.call_args[0][0][0]["date"], "2026-11-20")


class TestRenamingPdfsOnANumberChange(unittest.TestCase):
    """The live PDF and every _v1/_v2 … backup move with the number, so the
    folder never holds a file naming a quotation number that no longer
    exists."""

    def test_the_live_file_and_every_backup_are_renamed(self):
        from routers import quotation

        on_disk = [
            "Quotation_Q-170_11_2026_Old_Client.pdf",
            "Quotation_Q-170_11_2026_Old_Client_v0.pdf",
            "Quotation_Q-170_11_2026_Older_Name_v1.pdf",
            "Quotation_Q-999_12_2026_Someone_Else.pdf",
            "quote_log.json",
        ]
        with patch("os.path.isdir", return_value=True), \
             patch("os.listdir", return_value=on_disk), \
             patch("os.path.exists", return_value=False), \
             patch("os.rename") as mock_rename:
            renamed = quotation._rename_quote_pdfs("Q-170/11/2026", "Q-171/11/2026", ["Q-999/12/2026"])

        self.assertEqual(
            [r["to"] for r in renamed],
            [
                "Quotation_Q-171_11_2026_Old_Client.pdf",
                "Quotation_Q-171_11_2026_Old_Client_v0.pdf",
                "Quotation_Q-171_11_2026_Older_Name_v1.pdf",
            ],
        )
        self.assertEqual(mock_rename.call_count, 3)
        # Never a non-PDF, never another quotation's file.
        for call in mock_rename.call_args_list:
            self.assertNotIn("quote_log.json", call[0][0])
            self.assertNotIn("Q-999", call[0][0])

    def test_a_longer_numbers_file_is_not_dragged_along_by_a_shared_prefix(self):
        """Slugified, "Q-01" is a textual prefix of "Q-01/04/2026" — that
        other quotation's PDF must not be renamed."""
        from routers import quotation

        on_disk = ["Quotation_Q-01_Autoliv.pdf", "Quotation_Q-01_04_2026_NPCIL_-_KAIGA.pdf"]
        with patch("os.path.isdir", return_value=True), \
             patch("os.listdir", return_value=on_disk), \
             patch("os.path.exists", return_value=False), \
             patch("os.rename") as mock_rename:
            renamed = quotation._rename_quote_pdfs("Q-01", "Q-02", ["Q-01/04/2026"])

        self.assertEqual([r["from"] for r in renamed], ["Quotation_Q-01_Autoliv.pdf"])
        self.assertEqual(mock_rename.call_count, 1)

    def test_an_existing_destination_file_is_never_clobbered(self):
        from routers import quotation

        with patch("os.path.isdir", return_value=True), \
             patch("os.listdir", return_value=["Quotation_Q-170_11_2026_Old_Client.pdf"]), \
             patch("os.path.exists", return_value=True), \
             patch("os.rename") as mock_rename:
            renamed = quotation._rename_quote_pdfs("Q-170/11/2026", "Q-171/11/2026", [])

        self.assertEqual(renamed, [])
        mock_rename.assert_not_called()

    def test_save_changes_renumbers_the_entry_and_repoints_its_file(self):
        from routers import quotation

        log = [dict(EXISTING_FINAL_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[
                 {"from": "Quotation_Q-170_11_2026_Old_Client.pdf", "to": "Quotation_Q-171_11_2026_Old_Client.pdf"},
             ]) as mock_rename, \
             patch("agent_core.integrations.audit_log.record_decision"):
            result = quotation.save_existing("Q-170/11/2026", _action_body(quote_no="Q-171/11/2026"))

        mock_rename.assert_called_once()
        self.assertEqual(result["quote_no"], "Q-171/11/2026")
        saved = mock_save.call_args[0][0][0]
        self.assertEqual(saved["quote_no"], "Q-171/11/2026")
        self.assertEqual(saved["file"], "Quotation_Q-171_11_2026_Old_Client.pdf")

    def test_generate_pdf_on_a_renumbered_quotation_writes_the_new_name_and_backs_up_the_renamed_old_one(self):
        from routers import quotation

        log = [dict(EXISTING_FINAL_ENTRY)]  # pdf_version 2
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "generate_quotation_pdf", return_value=b"%PDF-fake"), \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[
                 {"from": "Quotation_Q-170_11_2026_Old_Client.pdf", "to": "Quotation_Q-171_11_2026_Old_Client.pdf"},
             ]), \
             patch("agent_core.integrations.audit_log.record_decision"), \
             patch("os.makedirs"), patch("os.path.exists", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open()), \
             patch("shutil.copy2") as mock_copy, patch("os.remove"):
            response = quotation.update("Q-170/11/2026", _action_body(quote_no="Q-171/11/2026"))

        self.assertEqual(response.headers["X-Quote-No"], "Q-171/11/2026")
        # The backup of the superseded file already carries the NEW number —
        # renaming happens before the version-backup step, so no _v backup
        # is left naming a number that no longer exists.
        self.assertEqual(mock_copy.call_args[0][1].split("\\")[-1].split("/")[-1], "Quotation_Q-171_11_2026_Old_Client_v2.pdf")
        saved = mock_save.call_args[0][0][0]
        self.assertEqual(saved["quote_no"], "Q-171/11/2026")
        self.assertEqual(saved["pdf_version"], 3)

    def test_the_printed_pdf_carries_the_new_number(self):
        from routers import quotation

        log = [dict(EXISTING_FINAL_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "generate_quotation_pdf", return_value=b"%PDF-fake") as mock_pdf, \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[]), \
             patch("agent_core.integrations.audit_log.record_decision"), \
             patch("os.makedirs"), patch("os.path.exists", return_value=False), \
             patch("builtins.open", unittest.mock.mock_open()):
            quotation.update("Q-170/11/2026", _action_body(quote_no="Q-171/11/2026", quote_date="2026-05-08"))

        payload = mock_pdf.call_args[0][0]
        self.assertEqual(payload["quote_no"], "Q-171/11/2026")
        self.assertEqual(payload["quote_date"], "08/05/2026")


class TestNumberChangeIsAudited(unittest.TestCase):
    def test_a_renumber_records_old_and_new_with_who_and_when_and_no_customer_data(self):
        from routers import quotation

        log = [dict(EXISTING_DRAFT_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[]), \
             patch("agent_core.integrations.audit_log.record_decision") as mock_record:
            quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-181/11/2026", actor="priyanshu (md)"))

        number_calls = [c for c in mock_record.call_args_list if c[0][2] == "number_changed"]
        self.assertEqual(len(number_calls), 1)
        source_type, item_id, decision, actor = number_calls[0][0]
        self.assertEqual(source_type, "quotation")
        self.assertEqual(item_id, "Q-181/11/2026")
        self.assertEqual(actor, "priyanshu (md)")
        extra = number_calls[0][1]["extra"]
        self.assertEqual(extra["old_quote_no"], "Q-180/11/2026")
        self.assertEqual(extra["new_quote_no"], "Q-181/11/2026")
        # No customer identity anywhere in the entry — same rule the rest of
        # the quotation audit trail follows.
        blob = repr(number_calls[0]).lower()
        for leaked in ("old client", "new client name", "karnataka"):
            self.assertNotIn(leaked, blob)

    def test_the_renumber_also_lands_in_the_edit_entrys_changed_fields(self):
        from routers import quotation

        log = [dict(EXISTING_DRAFT_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[]), \
             patch("agent_core.integrations.audit_log.record_decision") as mock_record:
            quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-181/11/2026", quote_date="2026-05-08"))

        saved_call = next(c for c in mock_record.call_args_list if c[0][2] == "saved")
        self.assertIn("quote_no", saved_call[1]["extra"]["changed_fields"])
        self.assertIn("date", saved_call[1]["extra"]["changed_fields"])

    def test_an_edit_that_keeps_the_number_records_no_number_change(self):
        from routers import quotation

        log = [dict(EXISTING_DRAFT_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log), \
             patch.object(quotation, "_save_log"), \
             patch("agent_core.integrations.audit_log.record_decision") as mock_record:
            quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-180/11/2026"))

        self.assertEqual([c for c in mock_record.call_args_list if c[0][2] == "number_changed"], [])


class TestRenumberPermissions(unittest.TestCase):
    """Same rule as every other mutating quotation endpoint: a desk may
    only touch its own, md may touch any. Checked BEFORE anything is
    renamed."""

    def test_desk2_cannot_renumber_desk1s_quotation(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_rename_quote_pdfs") as mock_rename:
            with self.assertRaises(HTTPException) as ctx:
                quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-181/11/2026", acting_role="desk2"))

        self.assertEqual(ctx.exception.status_code, 403)
        mock_rename.assert_not_called()

    def test_desk1_can_renumber_their_own(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[]), \
             patch("agent_core.integrations.audit_log.record_decision"):
            result = quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-181/11/2026", acting_role="desk1"))
        self.assertEqual(result["quote_no"], "Q-181/11/2026")

    def test_md_can_renumber_any_desks_quotation(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_rename_quote_pdfs", return_value=[]), \
             patch("agent_core.integrations.audit_log.record_decision"):
            result = quotation.save_existing("Q-180/11/2026", _action_body(quote_no="Q-181/11/2026", acting_role="md"))
        self.assertEqual(result["quote_no"], "Q-181/11/2026")


class TestDeletingADraftQuotation(unittest.TestCase):
    """Found live during PART 0 verification, 2026-12-03: deleting a DRAFT
    quotation was a hard 500. A draft has file == "", and
    os.path.join(QUOTE_DIR, "") is QUOTE_DIR itself, so the delete path
    called os.remove() on the whole quotations directory
    (PermissionError: [WinError 5]). Mani could not delete a draft at all."""

    def test_deleting_a_draft_never_touches_the_quotations_directory(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch("os.remove") as mock_remove, \
             patch("agent_core.integrations.audit_log.record_decision"):
            result = quotation.delete("Q-180/11/2026", role="desk1")

        self.assertEqual(result["status"], "ok")
        mock_remove.assert_not_called()  # there was no PDF to remove
        self.assertEqual(mock_save.call_args[0][0], [])  # entry really is gone

    def test_deleting_a_final_quotation_still_removes_its_pdf(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_FINAL_ENTRY)]), \
             patch.object(quotation, "_save_log"), \
             patch("os.path.isfile", return_value=True), \
             patch("os.remove") as mock_remove, \
             patch("agent_core.integrations.audit_log.record_decision"):
            quotation.delete("Q-170/11/2026", role="desk1")

        mock_remove.assert_called_once()
        self.assertTrue(mock_remove.call_args[0][0].endswith("Quotation_Q-170_11_2026_Old_Client.pdf"))

    def test_a_delete_is_audited_without_customer_data(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log"), \
             patch("agent_core.integrations.audit_log.record_decision") as mock_record:
            quotation.delete("Q-180/11/2026", role="md")

        source_type, item_id, decision, actor = mock_record.call_args[0]
        self.assertEqual((source_type, item_id, decision, actor), ("quotation", "Q-180/11/2026", "deleted", "md"))
        blob = repr(mock_record.call_args).lower()
        for leaked in ("old client", "karnataka"):
            self.assertNotIn(leaked, blob)

    def test_a_desk_still_cannot_delete_another_desks_draft(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch("os.remove") as mock_remove:
            with self.assertRaises(HTTPException) as ctx:
                quotation.delete("Q-180/11/2026", role="desk2")
        self.assertEqual(ctx.exception.status_code, 403)
        mock_remove.assert_not_called()


class TestNextNumberEndpoint(unittest.TestCase):
    def test_it_returns_the_peek_the_pattern_hint_and_today(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[{"quote_no": "Q-360/12/2026"}]), \
             patch.object(quotation, "_counter_last_num", return_value=360):
            payload = quotation.next_number()

        self.assertTrue(payload["quote_no"].startswith("Q-361/"))
        self.assertEqual(payload["pattern_hint"], quotation.CANONICAL_PATTERN_HINT)
        self.assertEqual(payload["today"], quotation.datetime.now().strftime("%Y-%m-%d"))
        self.assertIn("terms", payload["defaults"])

    def test_service_defaults_have_no_packing_and_forwarding_and_a_placeholder_sac_code(self):
        """Multiple-service-lines feature (2026-12-03): Service quotations
        get their own default terms, separate from Product's — no P&F
        line (services aren't packed/forwarded), and an explicit
        "<to be confirmed>" SAC placeholder rather than a guessed code or
        Product's HSN code."""
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_counter_last_num", return_value=0):
            payload = quotation.next_number()

        service_terms = payload["defaults"]["terms_service"]
        self.assertTrue(any("SAC Code" in t and "to be confirmed" in t for t in service_terms))
        self.assertFalse(any("Packing" in t or "Forwarding" in t for t in service_terms))
        self.assertFalse(any("HSN Code" in t for t in service_terms))

        # Product's own defaults are untouched by adding the Service ones.
        product_terms = payload["defaults"]["terms"]
        self.assertTrue(any("Packing & Forwarding" in t for t in product_terms))
        self.assertTrue(any("HSN Code: 34031900" in t for t in product_terms))


class TestCreateWithAnExplicitNumber(unittest.TestCase):
    def test_save_stores_the_typed_number_not_the_auto_one(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "_counter_last_num", return_value=360), \
             patch.object(quotation, "_write_counter"), \
             patch.object(quotation, "_commit_quote_no") as mock_commit:
            result = quotation.save_new(_action_body(quote_no="Q-120/05/2026", quote_date="2026-05-08"))

        mock_commit.assert_not_called()  # an explicit number never burns an auto one
        self.assertEqual(result["quote_no"], "Q-120/05/2026")
        self.assertEqual(mock_save.call_args[0][0][0]["quote_no"], "Q-120/05/2026")

    def test_a_blank_number_still_falls_back_to_the_auto_counter(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_commit_quote_no", return_value="Q-361/12/2026") as mock_commit:
            result = quotation.save_new(_action_body(quote_no=""))

        mock_commit.assert_called_once()
        self.assertEqual(result["quote_no"], "Q-361/12/2026")

    def test_generate_pdf_names_the_file_after_the_typed_number(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "generate_quotation_pdf", return_value=b"%PDF-fake"), \
             patch.object(quotation, "_counter_last_num", return_value=360), \
             patch.object(quotation, "_write_counter"), \
             patch("os.makedirs"), patch("builtins.open", unittest.mock.mock_open()):
            response = quotation.generate(_action_body(quote_no="Q-120/05/2026", quote_date="2026-05-08", client=_client("Backdated Co")))

        self.assertEqual(response.headers["X-Quote-No"], "Q-120/05/2026")
        self.assertIn("Quotation_Q-120_05_2026_Backdated_Co.pdf", response.headers["Content-Disposition"])

    def test_an_odd_but_legal_number_comes_back_with_a_non_blocking_warning(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_counter_last_num", return_value=360), \
             patch.object(quotation, "_write_counter"):
            result = quotation.save_new(_action_body(quote_no="LL/TN/2026-27/O-QTN/ DEVI/PMB -02"))

        self.assertEqual(result["quote_no"], "LL/TN/2026-27/O-QTN/ DEVI/PMB -02")
        self.assertIn("saved as entered", result["number_warning"])


def _client(name: str):
    from routers.quotation import ClientInfo

    return ClientInfo(name=name, state="Karnataka")


if __name__ == "__main__":
    unittest.main()
