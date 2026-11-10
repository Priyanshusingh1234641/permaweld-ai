"""Global test isolation — MASTER TASK v3, multi-company fix.

TALLY_COMPANIES (root .env) is loaded into os.environ once, at
utils.tally_company's own import time, and stays there for the whole
pytest process. Every test written before the multi-company fix
patches only TALLY_COMPANY (via patch.dict(os.environ, ..., clear=
False)) and assumes that alone controls get_target_company()/
verify_target_company() — true before TALLY_COMPANIES existed, no
longer true now that TALLY_COMPANIES takes priority over it (confirmed
live: a real .env with TALLY_COMPANIES set made test_phase_v3_company_
guard.py, test_phase27_tally_ingestion.py, test_phase31_tally_customer_
history_linkage.py, and test_phase_v3_voucher_detail_ingestion.py all
fail — none of them patch TALLY_COMPANIES, so they kept seeing the
real configured companies instead of their own intended test values).

Popped for the duration of EVERY test in this suite (not just the
Tally-related ones — cheap, and avoids re-auditing every single test
file in this large suite one at a time for this exact pattern) and
restored after, so a test later in the same pytest run that genuinely
wants the real multi-company config (see tests/test_phase_v3_multi_
company.py, which always sets its own value explicitly) still works."""
import os

import pytest


@pytest.fixture(autouse=True)
def _isolate_tally_companies_env():
    saved = os.environ.pop("TALLY_COMPANIES", None)
    try:
        yield
    finally:
        if saved is not None:
            os.environ["TALLY_COMPANIES"] = saved


# MASTER TASK v4, Phase 7 — the hash-chained audit log
# (agent_core/integrations/audit_log.py) is now called directly from
# every Phase 1-6 approve/reject service function. Without this, every
# test exercising one of those (and there are many, across many files)
# would append real entries to the real data/audit_log/audit_log.jsonl
# — same "cheap, avoids re-auditing every test file" reasoning as the
# TALLY_COMPANIES isolation above, applied here instead of patching
# agent_core.integrations.audit_log._LOG in a dozen separate test files.
@pytest.fixture(autouse=True)
def _isolate_audit_log(tmp_path):
    import agent_core.integrations.audit_log as audit_log_module

    saved = audit_log_module._LOG
    audit_log_module._LOG = audit_log_module.AuditLog(log_dir=tmp_path / "_autouse_audit_log")
    try:
        yield
    finally:
        audit_log_module._LOG = saved
