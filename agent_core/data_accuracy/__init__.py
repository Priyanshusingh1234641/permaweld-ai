"""MASTER TASK v3, Part 2 — the Data Accuracy Agent.

Reconciles the app's own existing figures against Tally (via the analytics
store, agent_core.analytics_store) for the areas Part 2 names: sales,
outstanding, stock, and the /invoices double-deduction risk. Follows the
exact MATCHED / DISCREPANCY_DETECTED / DATA_NOT_AVAILABLE vocabulary
agent_core.stock_intelligence.stock_reconciliation already established —
extended here, not reinvented, for a second kind of comparison (app vs
Tally, not two Excel-derived figures against each other).

Never picks a winner between disagreeing sources and never auto-corrects
anything — every number shown remains exactly what its own source says;
a mismatch is reported for a human to judge, per Global Rule 1 (accuracy
first) and Global Rule 6 (writes need a human).
"""
