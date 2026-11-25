"""Phase 84B — Omega/Magna isolation scaffold.

This package exists to hold a FUTURE Omega/Magna business-unit dataset
completely separately from every existing Permaweld (Valve/TLC/Services)
file. As of this phase it contains ONLY a data contract
(agent_core/omega_magna/contract.py) — no normalize function, no store,
no AI tool, no calculation. See OMEGA_MAGNA_DATA_READINESS_AUDIT.md
Section 8 ("Recommended Next Implementation Step") for why: a real,
validated Omega/Magna sample does not exist yet, and writing parsing or
calculation logic against guessed column names would mean inventing a
schema no one has confirmed. That audit also identified the single
biggest structural blocker — no `business_unit` discriminator exists
anywhere in the existing customer/invoice/quotation/stock schemas — which
is exactly what contract.py's mandatory, default-less `business_unit`
field exists to prevent from ever happening again, for this new domain.

Nothing in this package is imported by, or imports, any existing
Permaweld calculation module (smart_accounts.py,
agent_core/agents/_shared_sales_data.py,
agent_core/agents/_shared_inventory_data.py,
agent_core/stock_intelligence/, agent_core/outstanding_intelligence/,
etc.) — enforced by tests/test_phase84b_omega_magna_isolation.py.
"""
