"""Tally AI Agent — native Tally intelligence inside Permaweld AI.

Deterministic-first (Part 8 of the phase spec): every business figure this
package returns is computed by plain aggregation over
agent_core.tally_history's real, persisted store — never invented, never
interpreted by an open-ended LLM call. The natural-language layer
(agent_core.tally_intelligence.agent) only ever ROUTES a question to one of
a fixed set of grounded intents and phrases the REAL numbers those intents
already computed — it never generates a number itself.

Deliberately scoped to TALLY-SOURCED data specifically (agent_core.
tally_history), not a re-export of the existing Excel-sourced Pattern
Intelligence (agent_core.pattern_intelligence) — this module answers "what
does Tally say", which may legitimately be NOT_AVAILABLE today (Tally has
been unavailable throughout this environment's real usage so far) even
while Excel-sourced business data exists elsewhere in Permaweld AI.
Customer-scoped questions are the one exception: a single customer's real
Customer 360 already safely and efficiently merges Tally + Excel sources
for that one customer (see agent_core.customer_identity.customer_360),
so customer-scoped answers use it directly.
"""
