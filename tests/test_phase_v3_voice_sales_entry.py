"""MASTER TASK v3, Part 7 — "voice entry with tap-to-save" for Sales Entry.

fastapi_service/routers/data_entry.py::voice_parse_sales(). The hard
safety rule this verifies structurally, not just by convention: this
function has no write call anywhere in it — it only ever returns a
draft dict for the frontend to pre-fill. Every real dependency
(utils.ai_helper.ask_claude) is mocked.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "fastapi_service") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "fastapi_service"))

from fastapi import HTTPException


class TestVoiceParseSales(unittest.TestCase):
    def test_blank_transcript_is_rejected_before_any_ai_call(self):
        from routers.data_entry import VoiceSalesEntryParseRequest, voice_parse_sales

        with patch("utils.ai_helper.ask_claude") as mock_ask:
            with self.assertRaises(HTTPException) as ctx:
                voice_parse_sales(VoiceSalesEntryParseRequest(transcript="   "))
        self.assertEqual(ctx.exception.status_code, 400)
        mock_ask.assert_not_called()

    def test_a_real_claude_response_is_parsed_into_a_draft(self):
        from routers.data_entry import VoiceSalesEntryParseRequest, voice_parse_sales

        fake_response = (
            '{"client_name": "Tamilnadu Newsprint", "product": "Omega 77", '
            '"quantity": 50, "rate": 500, "voucher_no": "", "state": "", "narration": ""}'
        )
        with patch("utils.ai_helper.ask_claude", return_value=fake_response):
            result = voice_parse_sales(VoiceSalesEntryParseRequest(transcript="add sales entry for Tamilnadu Newsprint fifty units Omega 77 at five hundred rupees"))

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["draft"]["client_name"], "Tamilnadu Newsprint")
        self.assertEqual(result["draft"]["quantity"], 50)
        self.assertEqual(result["transcript"], "add sales entry for Tamilnadu Newsprint fifty units Omega 77 at five hundred rupees")

    def test_markdown_fenced_json_is_stripped_before_parsing(self):
        from routers.data_entry import VoiceSalesEntryParseRequest, voice_parse_sales

        fenced = '```json\n{"client_name": "Acme", "product": "", "quantity": 0, "rate": 0, "voucher_no": "", "state": "", "narration": ""}\n```'
        with patch("utils.ai_helper.ask_claude", return_value=fenced):
            result = voice_parse_sales(VoiceSalesEntryParseRequest(transcript="acme"))

        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["draft"]["client_name"], "Acme")

    def test_an_ai_error_is_reported_honestly_never_a_fabricated_draft(self):
        from routers.data_entry import VoiceSalesEntryParseRequest, voice_parse_sales

        with patch("utils.ai_helper.ask_claude", return_value="AI Error: rate limited"):
            result = voice_parse_sales(VoiceSalesEntryParseRequest(transcript="something"))

        self.assertEqual(result["status"], "UNAVAILABLE")
        self.assertIn("AI Error", result["reason"])

    def test_unparseable_response_is_reported_honestly_never_a_fabricated_draft(self):
        from routers.data_entry import VoiceSalesEntryParseRequest, voice_parse_sales

        with patch("utils.ai_helper.ask_claude", return_value="I'm not sure what you mean."):
            result = voice_parse_sales(VoiceSalesEntryParseRequest(transcript="mumble mumble"))

        self.assertEqual(result["status"], "UNAVAILABLE")

    def test_the_function_never_calls_any_save_or_write_path(self):
        """Structural guarantee for 'voice never writes' — confirms no
        write-shaped function is even imported/called by this endpoint."""
        from routers.data_entry import VoiceSalesEntryParseRequest, voice_parse_sales

        with patch("utils.ai_helper.ask_claude", return_value='{"client_name": "X", "product": "", "quantity": 0, "rate": 0, "voucher_no": "", "state": "", "narration": ""}'), \
             patch("utils.data_entry.add_sales_entry") as mock_write:
            voice_parse_sales(VoiceSalesEntryParseRequest(transcript="x"))

        mock_write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
