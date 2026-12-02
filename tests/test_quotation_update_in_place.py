"""Regression tests for the quotation save/edit rework (2026-12-02):

  - desk1/desk2 reported editing a quotation always opened a brand-new
    one instead of saving over it, and there was no way to save without
    generating a PDF at all.
  - Fix: POST /save (new, no PDF, status "draft") and PUT
    /{quote_no}/save (existing, no PDF, stays "draft") for the "Save
    Quotation"/"Save Changes" button; POST /generate and PUT
    /{quote_no} (both "final", both now version-backup the PDF they
    replace) for "Generate PDF". Every mutating endpoint now also
    enforces ownership (desk1/desk2 may only touch their own
    quotations; md may touch any) via the real session role, which
    quotation.routes.ts stamps server-side — never trusted from the
    original HTTP client.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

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
    "pdf_version": 1,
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
        acting_role="",
        actor="",
    )
    defaults.update(overrides)
    return QuotationActionRequest(**defaults)


class TestSaveNewQuotation(unittest.TestCase):
    def test_save_allocates_a_real_quote_number_and_is_draft(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "_commit_quote_no", return_value="Q-200/12/2026") as mock_commit:
            result = quotation.save_new(_action_body(saved_by="desk1", acting_role="desk1", actor="desk1"))

        mock_commit.assert_called_once()  # the SAME counter POST /generate uses
        self.assertEqual(result["quote_no"], "Q-200/12/2026")
        self.assertEqual(result["status"], "draft")

        saved_log = mock_save.call_args[0][0]
        self.assertEqual(len(saved_log), 1)
        self.assertEqual(saved_log[0]["quote_no"], "Q-200/12/2026")
        self.assertEqual(saved_log[0]["status"], "draft")
        self.assertEqual(saved_log[0]["file"], "")
        self.assertEqual(saved_log[0]["pdf_version"], 0)
        self.assertEqual(saved_log[0]["saved_by"], "desk1")

    def test_save_never_requires_a_priced_item_unlike_generate(self):
        """A draft is work-in-progress — it must be saveable with
        incomplete pricing, unlike Generate PDF which issues a real
        document."""
        from routers.quotation import ClientInfo, QuotationActionRequest
        from routers import quotation

        body = QuotationActionRequest(client=ClientInfo(name="Incomplete Co"), items=[], saved_by="desk1", acting_role="desk1", actor="desk1")
        with patch.object(quotation, "_load_log", return_value=[]), \
             patch.object(quotation, "_save_log"), \
             patch.object(quotation, "_commit_quote_no", return_value="Q-201/12/2026"):
            result = quotation.save_new(body)
        self.assertEqual(result["status"], "draft")

    def test_save_still_requires_a_client_name(self):
        from fastapi import HTTPException

        from routers.quotation import ClientInfo
        from routers import quotation

        with self.assertRaises(HTTPException) as ctx:
            quotation.save_new(_action_body(client=ClientInfo(name="")))
        self.assertEqual(ctx.exception.status_code, 400)


class TestSaveAgainOnAnExistingDraft(unittest.TestCase):
    def test_save_again_updates_the_same_entry_never_a_new_number(self):
        from routers import quotation

        log_copy = [dict(EXISTING_DRAFT_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log_copy), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "_commit_quote_no") as mock_commit:
            result = quotation.save_existing("Q-180/11/2026", _action_body(acting_role="desk1", actor="desk1"))

        mock_commit.assert_not_called()
        self.assertEqual(result["quote_no"], "Q-180/11/2026")
        self.assertEqual(result["status"], "draft")
        saved_log = mock_save.call_args[0][0]
        self.assertEqual(len(saved_log), 1)  # replaced, never appended
        self.assertEqual(saved_log[0]["quote_no"], "Q-180/11/2026")
        self.assertEqual(saved_log[0]["client_name"], "New Client Name")

    def test_saving_an_existing_final_quotation_without_a_pdf_reverts_status_to_draft(self):
        """The stored PDF no longer reflects freshly-saved content, so it
        can no longer honestly be called "final" until Generate PDF
        regenerates it."""
        from routers import quotation

        log_copy = [dict(EXISTING_FINAL_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log_copy), \
             patch.object(quotation, "_save_log") as mock_save:
            quotation.save_existing("Q-170/11/2026", _action_body(acting_role="desk1", actor="desk1"))

        self.assertEqual(mock_save.call_args[0][0][0]["status"], "draft")

    def test_save_existing_404s_on_an_unknown_quote_no(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[]):
            with self.assertRaises(HTTPException) as ctx:
                quotation.save_existing("Q-999/11/2026", _action_body(acting_role="desk1"))
            self.assertEqual(ctx.exception.status_code, 404)


class TestGeneratePdfFromADraft(unittest.TestCase):
    def test_generating_from_a_draft_becomes_final_same_number_no_prior_pdf_to_back_up(self):
        from routers import quotation

        log_copy = [dict(EXISTING_DRAFT_ENTRY)]
        with patch.object(quotation, "_load_log", return_value=log_copy), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "generate_quotation_pdf", return_value=b"%PDF-fake"), \
             patch("os.makedirs"), patch("os.path.exists", return_value=False), \
             patch("builtins.open", unittest.mock.mock_open()), \
             patch("shutil.copy2") as mock_copy:
            response = quotation.update("Q-180/11/2026", _action_body(acting_role="desk1", actor="desk1"))

        mock_copy.assert_not_called()  # draft never had a PDF — nothing to back up
        self.assertEqual(response.headers["X-Quote-No"], "Q-180/11/2026")
        self.assertEqual(response.headers["X-Pdf-Version"], "1")
        saved = mock_save.call_args[0][0][0]
        self.assertEqual(saved["status"], "final")
        self.assertEqual(saved["pdf_version"], 1)

    def test_regenerating_an_already_final_quotation_backs_up_the_old_pdf_as_v1(self):
        from routers import quotation

        log_copy = [dict(EXISTING_FINAL_ENTRY)]  # pdf_version already 1
        with patch.object(quotation, "_load_log", return_value=log_copy), \
             patch.object(quotation, "_save_log") as mock_save, \
             patch.object(quotation, "generate_quotation_pdf", return_value=b"%PDF-fake"), \
             patch("os.makedirs"), patch("os.path.exists", return_value=True), \
             patch("builtins.open", unittest.mock.mock_open()), \
             patch("shutil.copy2") as mock_copy, patch("os.remove") as mock_remove:
            response = quotation.update("Q-170/11/2026", _action_body(acting_role="desk1", actor="desk1"))

        mock_copy.assert_called_once()
        backup_dest = mock_copy.call_args[0][1]
        self.assertIn("_v1.pdf", backup_dest)  # labeled with the version it WAS
        saved = mock_save.call_args[0][0][0]
        self.assertEqual(saved["status"], "final")
        self.assertEqual(saved["pdf_version"], 2)  # bumped past the backed-up version
        self.assertEqual(response.headers["X-Pdf-Version"], "2")

    def test_update_rejects_a_missing_client_name_same_as_generate(self):
        from fastapi import HTTPException

        from routers import quotation
        from routers.quotation import ClientInfo

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_FINAL_ENTRY)]):
            with self.assertRaises(HTTPException) as ctx:
                quotation.update("Q-170/11/2026", _action_body(client=ClientInfo(name=""), acting_role="desk1"))
            self.assertEqual(ctx.exception.status_code, 400)

    def test_update_404s_on_an_unknown_quote_no(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_FINAL_ENTRY)]):
            with self.assertRaises(HTTPException) as ctx:
                quotation.update("Q-999/11/2026", _action_body(acting_role="desk1"))
            self.assertEqual(ctx.exception.status_code, 404)


class TestOwnershipPermissions(unittest.TestCase):
    """desk1/desk2 may only touch their own quotations (saved_by); md may
    touch any. The acting_role is the real session role — Express stamps
    it server-side, this layer enforces it regardless of what the caller
    claims the content should be."""

    def test_desk2_cannot_edit_desk1s_quotation(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_FINAL_ENTRY)]):  # saved_by=desk1
            with self.assertRaises(HTTPException) as ctx:
                quotation.update("Q-170/11/2026", _action_body(acting_role="desk2", actor="desk2"))
            self.assertEqual(ctx.exception.status_code, 403)

    def test_desk2_cannot_save_desk1s_quotation_without_a_pdf_either(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]):  # saved_by=desk1
            with self.assertRaises(HTTPException) as ctx:
                quotation.save_existing("Q-180/11/2026", _action_body(acting_role="desk2"))
            self.assertEqual(ctx.exception.status_code, 403)

    def test_desk2_cannot_delete_desk1s_quotation(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_FINAL_ENTRY)]):
            with self.assertRaises(HTTPException) as ctx:
                quotation.delete("Q-170/11/2026", role="desk2")
            self.assertEqual(ctx.exception.status_code, 403)

    def test_desk2_cannot_download_desk1s_quotation(self):
        from fastapi import HTTPException

        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_FINAL_ENTRY)]):
            with self.assertRaises(HTTPException) as ctx:
                quotation.download("Q-170/11/2026", role="desk2")
            self.assertEqual(ctx.exception.status_code, 403)

    def test_desk1_can_edit_their_own_quotation(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log"):
            result = quotation.save_existing("Q-180/11/2026", _action_body(acting_role="desk1"))
        self.assertEqual(result["status"], "draft")

    def test_md_can_edit_any_desks_quotation(self):
        from routers import quotation

        with patch.object(quotation, "_load_log", return_value=[dict(EXISTING_DRAFT_ENTRY)]), \
             patch.object(quotation, "_save_log"):
            result = quotation.save_existing("Q-180/11/2026", _action_body(acting_role="md"))
        self.assertEqual(result["status"], "draft")

    def test_history_filters_to_the_callers_own_role_but_md_sees_all(self):
        from routers import quotation

        log = [dict(EXISTING_FINAL_ENTRY), {**EXISTING_DRAFT_ENTRY, "saved_by": "desk2"}]
        with patch.object(quotation, "_load_log", return_value=log):
            desk1_view = quotation.history(role="desk1")
            desk2_view = quotation.history(role="desk2")
            md_view = quotation.history(role="md")

        self.assertEqual([q["quote_no"] for q in desk1_view["quotes"]], ["Q-170/11/2026"])
        self.assertEqual([q["quote_no"] for q in desk2_view["quotes"]], ["Q-180/11/2026"])
        self.assertEqual(len(md_view["quotes"]), 2)

    def test_an_unowned_legacy_quotation_is_md_only_never_guessed_open(self):
        """An entry backfilled as unresolvable (empty saved_by) must stay
        restricted to md, not fall open to any desk."""
        from fastapi import HTTPException

        from routers import quotation

        unowned = {**EXISTING_FINAL_ENTRY, "saved_by": ""}
        with patch.object(quotation, "_load_log", return_value=[unowned]):
            with self.assertRaises(HTTPException) as ctx:
                quotation.download("Q-170/11/2026", role="desk1")
            self.assertEqual(ctx.exception.status_code, 403)


class TestSavedByIsNeverTrustedFromTheClient(unittest.TestCase):
    def test_a_client_supplied_saved_by_cannot_change_who_owns_an_edit(self):
        """Even if a caller's body carries a different saved_by, editing
        an existing entry must keep the ORIGINAL owner — ownership comes
        from the stored entry, never the edit payload."""
        from routers import quotation

        log_copy = [dict(EXISTING_DRAFT_ENTRY)]  # saved_by=desk1
        with patch.object(quotation, "_load_log", return_value=log_copy), \
             patch.object(quotation, "_save_log") as mock_save:
            quotation.save_existing("Q-180/11/2026", _action_body(saved_by="md", acting_role="desk1", actor="desk1"))

        self.assertEqual(mock_save.call_args[0][0][0]["saved_by"], "desk1")


if __name__ == "__main__":
    unittest.main()
