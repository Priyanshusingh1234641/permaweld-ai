"""Production Reliability and Automation Operations Layer — Phase 7.

Makes the existing automation system (agent_core/automation,
agent_core/orchestration, agent_core/approval, agent_core/actions) safe,
observable, and resilient. Adds NO new autonomous financial execution and
NO new SafeActionType — see action_types.py, unchanged by this package.

Everything here is in-process and deterministic, per explicit instruction:
no Redis/Kafka, no external infrastructure. Where state must survive a
FastAPI restart (the kill switch — see kill_switch.py's own docstring for
why), it is persisted using the exact durable-JSON-file convention
agent_core/integrations/activity_logging.py already established. Everything
else (failure tracking, circuit breakers, rate limiting, workflow tracking)
is in-memory only, matching agent_core/automation/event_deduplication.py's
and agent_core/approval/approval_engine.py's own documented precedent.
"""
