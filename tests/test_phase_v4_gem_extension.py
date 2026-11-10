"""MASTER TASK v4, Phase 5 — GeM Chrome Extension backend.

Covers agent_core/gem_tender_extension/* (keyword store + lead store)
and the thin FastAPI router. Every store is pointed at a tmp_path.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
FASTAPI_DIR = REPO_ROOT / "fastapi_service"
for _p in (str(REPO_ROOT), str(FASTAPI_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from agent_core.gem_tender_extension.keyword_store import SEED_KEYWORDS, GemKeywordStore
from agent_core.gem_tender_extension.tender_lead_store import GemTenderLeadStore


class TestGemKeywordStore:
    def test_first_load_seeds_the_real_extension_keyword_list(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        keywords = {e["keyword"] for e in store.list_all()}
        assert keywords == set(SEED_KEYWORDS)

    def test_seeded_keywords_start_unconfirmed(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        assert all(e["owner_confirmed"] is False for e in store.list_all())

    def test_add_a_new_keyword(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        store.add("Steam Trap", "md_user")
        assert "steam trap" in {e["keyword"] for e in store.list_all()}

    def test_add_is_idempotent_and_case_insensitive(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        before = len(store.list_all())
        store.add("GREASE", "md_user")  # already seeded, different case
        assert len(store.list_all()) == before

    def test_add_blank_keyword_raises(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        with pytest.raises(ValueError):
            store.add("   ", "md_user")

    def test_remove_a_keyword(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        assert store.remove("grease") is True
        assert "grease" not in {e["keyword"] for e in store.list_all()}

    def test_remove_unknown_keyword_returns_false(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        assert store.remove("nonexistent") is False

    def test_confirm_a_keyword(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        entry = store.confirm("grease", True)
        assert entry.owner_confirmed is True
        updated = next(e for e in store.list_all() if e["keyword"] == "grease")
        assert updated["owner_confirmed"] is True

    def test_confirm_unknown_keyword_raises(self, tmp_path):
        store = GemKeywordStore(store_dir=tmp_path)
        with pytest.raises(KeyError):
            store.confirm("nonexistent", True)

    def test_persists_across_instances(self, tmp_path):
        store1 = GemKeywordStore(store_dir=tmp_path)
        store1.add("steam trap", "md_user")
        store2 = GemKeywordStore(store_dir=tmp_path)
        assert "steam trap" in {e["keyword"] for e in store2.list_all()}


class TestGemTenderLeadStore:
    def test_add_and_list_a_lead(self, tmp_path):
        store = GemTenderLeadStore(store_dir=tmp_path)
        store.add_lead("GEM/2026/B/1", "ABC Corp", "Industrial grease supply", "https://bidplus.gem.gov.in/x", "Consumables", "90 Days", captured_by="desk2_user")
        leads = store.list_all()
        assert len(leads) == 1
        assert leads[0]["offer_no"] == "GEM/2026/B/1"
        assert leads[0]["status"] == "new"

    def test_add_lead_is_idempotent_by_offer_no(self, tmp_path):
        store = GemTenderLeadStore(store_dir=tmp_path)
        store.add_lead("GEM/2026/B/1", "ABC Corp", "x", None, None, None, captured_by="u")
        store.add_lead("GEM/2026/B/1", "ABC Corp", "x", None, None, None, captured_by="u")
        assert len(store.list_all()) == 1

    def test_mark_reviewed(self, tmp_path):
        store = GemTenderLeadStore(store_dir=tmp_path)
        record = store.add_lead("GEM/2026/B/1", "ABC Corp", "x", None, None, None, captured_by="u")
        updated = store.mark_reviewed(record["lead_id"])
        assert updated["status"] == "reviewed"

    def test_mark_reviewed_missing_lead_raises(self, tmp_path):
        store = GemTenderLeadStore(store_dir=tmp_path)
        with pytest.raises(KeyError):
            store.mark_reviewed("nonexistent")
