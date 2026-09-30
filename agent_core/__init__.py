"""Agent Core — Phase 1 foundation.

This package is intentionally isolated from the rest of the codebase: nothing
under fastapi_service/, server/, agents/, or the root-level business modules
imports from here yet, and nothing here imports from them. It exists purely
as a stable, reusable foundation (interfaces + data models) for future agent
work. See PHASE1_COMPLETION_REPORT.md for what was verified and decided
before this package was created.
"""
