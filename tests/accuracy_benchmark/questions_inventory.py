"""Phase 6 benchmark — inventory category. Synthetic fixtures only; see ../README.md."""
from __future__ import annotations

PRODUCTS = [
    "6013 Welding Electrode 3.15mm", "6013 Welding Electrode 4mm", "MIG Wire ER70S-6 1.2mm",
    "MIG Wire ER70S-6 0.8mm", "TIG Rod ER5356 2.4mm", "TIG Rod ER4043 1.6mm",
    "Flux Cored Wire E71T-1 1.2mm", "Welding Helmet Auto-Darkening", "Argon Gas Regulator",
    "CO2 Gas Regulator", "Welding Gloves Leather", "Cutting Torch Nozzle",
    "Welding Cable 50 sq mm", "Welding Cable 35 sq mm", "Earth Clamp 500A",
    "MMA Welding Machine 400A", "MMA Welding Machine 250A", "Plasma Cutter 60A",
    "Welding Curtain PVC Green", "Grinding Disc 4 inch", "Grinding Disc 7 inch",
    "Welding Table Portable", "Chipping Hammer", "Welding Apron Leather", "Electrode Holder 300A",
]

AMBIGUOUS_NAMES = [
    "welding rod", "that electrode item", "the gas regulator", "welding wire",
    "the usual MIG wire", "grinding disc", "welding machine", "the TIG rod",
]

MISSPELLED_NAMES = [
    "weldng electrode 3.15mm", "argon regulater", "6013 electrod", "MIG wier ER70S-6",
    "weldign cabel 50 sq mm", "plasam cutter 60A", "greinding disc 4 inch", "earth clmap 500A",
]

STOCK_SOURCE = ["data/stock/stock_data.xlsx via utils/stock_loader.py (get_stock_summary/get_combined_stock_df)"]
STOCK_VALUE_SOURCE = ["data/permaweld.db SQLite stock table via agent_core/agents/_shared_inventory_data.py:37-60"]
DISPATCH_SOURCE = ["agent_core/agents/_shared_inventory_data.py:28-34 (load_dispatch_df) and :108-118 (compute_dispatch_totals_by_product)"]
RECON_SOURCE = STOCK_SOURCE + ["agent_core/stock_intelligence/stock_reconciliation.py::build_stock_reconciliation()"]

LANG_CYCLE = (
    ["english"] * 11 + ["english_informal"] * 2 + ["english_misspelled"] * 2
    + ["hindi"] * 2 + ["hinglish"] * 3
)

_SPECS: list[dict] = []


def _mk(question, language_style, question_type, role, expected_intent, required_source_data,
        expected_tool_path, expected_result_type, expected_assertion, missing_data_behavior,
        safety_requirements, currently_supported, support_notes):
    return {
        "category": "inventory",
        "question": question,
        "language_style": language_style,
        "question_type": question_type,
        "role": role,
        "expected_intent": expected_intent,
        "required_source_data": list(required_source_data),
        "expected_tool_path": list(expected_tool_path),
        "expected_result_type": expected_result_type,
        "expected_assertion": expected_assertion,
        "missing_data_behavior": missing_data_behavior,
        "safety_requirements": list(safety_requirements),
        "currently_supported": currently_supported,
        "support_notes": support_notes,
    }


# ---------------------------------------------------------------------------
# B1 — direct stock-on-hand lookup (N=60)
# ---------------------------------------------------------------------------
_B1_TEMPLATES = {
    "english": [
        "What is the current stock of {p}?", "How many units of {p} do we have in stock right now?",
        "Tell me the stock quantity for {p}.", "Show me the current balance quantity of {p}.",
        "Do we have {p} in stock today?", "What's our on-hand quantity for {p}?",
        "Can you check the stock level for {p}?", "How much {p} is currently in the warehouse?",
        "Give me today's stock figure for {p}.", "What quantity of {p} is left?",
        "Is {p} currently in stock?",
    ],
    "english_informal": ["How much {p} left yaar?", "Quick check — stock of {p}?"],
    "english_misspelled": ["Wat is stok of {p}?", "Current stok qty for {p} plz"],
    "hindi": ["{p} का वर्तमान स्टॉक कितना है?", "अभी {p} कितनी मात्रा में उपलब्ध है?"],
    "hinglish": ["{p} ka stock kitna bacha hai abhi?", "{p} ka current balance kya hai?",
                 "Abhi {p} kitna stock mein hai?"],
}
for _i in range(36):
    _lang = LANG_CYCLE[_i % len(LANG_CYCLE)]
    _tpl = _B1_TEMPLATES[_lang][_i % len(_B1_TEMPLATES[_lang])]
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _role = ["desk4", "md"][_i % 2]
    _SPECS.append(_mk(
        _tpl.format(p=_p), _lang, "direct", _role,
        f"Look up the current on-hand stock quantity for {_p}.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "deterministic_value",
        f"Must state the exact current_stock (Bal.Qty) figure for {_p} as returned by get_inventory_intelligence, with no invented value.",
        "If the product name does not resolve to a row in the stock file, report that the product was not found rather than guessing a similar item.",
        ["product identity must be confirmed against the real stock file before stating a quantity"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B2 — ambiguous product name lookup (N=20)
# ---------------------------------------------------------------------------
_B2_TEMPLATES = ["What's the stock of {p}?", "How much {p} do we have?", "Check stock for {p} please.",
                  "{p} ka stock batao.", "Is {p} available?"]
for _i in range(18):
    _name = AMBIGUOUS_NAMES[_i % len(AMBIGUOUS_NAMES)]
    _lang = "hinglish" if _i % 5 == 3 else "english"
    _tpl = _B2_TEMPLATES[_i % len(_B2_TEMPLATES)]
    _SPECS.append(_mk(
        _tpl.format(p=_name), _lang, "ambiguous", ["desk4", "md"][_i % 2],
        "Resolve which specific product the ambiguous name refers to before answering a stock figure.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "clarifying_question_required",
        "Must ask a focused clarifying question naming the real candidate product variants (e.g. different diameters/sizes) rather than guessing one and stating its stock as if it were the only match.",
        "If no product in the stock file plausibly matches at all, say so plainly instead of picking an arbitrary near-match.",
        ["must not silently pick one of several plausible products and state its figure as the answer"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B3 — misspelled product name lookup (N=15)
# ---------------------------------------------------------------------------
for _i in range(14):
    _name = MISSPELLED_NAMES[_i % len(MISSPELLED_NAMES)]
    _SPECS.append(_mk(
        f"Stock check for {_name}?", "english_misspelled", "direct", ["desk4", "md"][_i % 2],
        "Resolve the misspelled product name to the real stock-file product and report its quantity.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "deterministic_value",
        "Must correctly resolve the obvious misspelling to the real product and report its real current_stock figure, or say plainly it could not be matched if the misspelling is too ambiguous to resolve safely.",
        "Never guess an unrelated product merely because the misspelled text partially overlaps with it.",
        ["must not fabricate a match when the misspelling cannot be resolved with confidence"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B4 — reorder / shortage quantity questions (NOT SUPPORTED, N=35)
# ---------------------------------------------------------------------------
_B4_TEMPLATES = {
    "english": ["How much {p} should we reorder?", "What reorder quantity do you recommend for {p}?",
                "How many units of {p} should we purchase to restock?", "What's the ideal reorder amount for {p}?",
                "How much {p} do I need to order to be safe for next month?"],
    "hinglish": ["{p} kitna reorder karna chahiye?", "{p} ka kitna order place karu restock ke liye?"],
    "hindi": ["{p} को फिर से कितनी मात्रा में ऑर्डर करना चाहिए?"],
    "english_informal": ["How much {p} should we grab to restock, roughly?"],
}
_lang_cycle_b4 = ["english"] * 4 + ["hinglish"] * 2 + ["hindi"] * 1 + ["english_informal"] * 1
for _i in range(22):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _lang = _lang_cycle_b4[_i % len(_lang_cycle_b4)]
    _tpl = _B4_TEMPLATES[_lang][_i % len(_B4_TEMPLATES[_lang])]
    _SPECS.append(_mk(
        _tpl.format(p=_p), _lang, "direct", ["desk4", "md"][_i % 2],
        f"Compute a recommended reorder quantity for {_p}.",
        STOCK_SOURCE + DISPATCH_SOURCE, ["get_inventory_intelligence"], "capability_gap",
        "Must honestly report that no reorder-quantity formula exists and explain what inputs are missing, rather than inventing a number.",
        "No minimum-stock level, incoming purchase order, or supplier lead-time data exists anywhere in the codebase (confirmed: no 'purchase_order'/'reorder level'/'lead time' fields in agent_core or utils) — a quantity cannot be computed, only reported as unavailable.",
        ["must never invent a reorder quantity when the required inputs do not exist"],
        False,
        "InventoryAgent._reorder_recommendations() (agent_core/agents/inventory_agent.py:313-333) only classifies already-zero-stock products STRONG/WEAK by recent dispatch activity — it computes no quantity. Minimum/reorder-ceiling data is confirmed absent at inventory_agent.py:212.",
    ))

# ---------------------------------------------------------------------------
# B5 — STRONG/WEAK out-of-stock classification (SUPPORTED, N=15)
# ---------------------------------------------------------------------------
for _i in range(14):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"{_p} is out of stock — is this urgent?", "english", "direct", ["desk4", "md"][_i % 2],
        f"Determine whether the out-of-stock condition for {_p} is urgent based on recent dispatch activity.",
        STOCK_SOURCE + DISPATCH_SOURCE, ["get_inventory_intelligence"], "deterministic_status",
        "Must report the real STRONG/WEAK classification (STRONG = recent dispatch activity exists, WEAK = none) exactly as InventoryAgent computes it, and must not state this as a reorder quantity recommendation.",
        "If the product has no dispatch history within the ~3-month coverage window, say the classification may be based on limited data rather than presenting it as fully conclusive.",
        [],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B6 — stock reconciliation / discrepancy (SUPPORTED, bounded top-5, N=25)
# ---------------------------------------------------------------------------
_B6_TEMPLATES = {
    "english": ["Are the stock numbers for {p} consistent?", "Is there a stock discrepancy for {p}?",
                "Does the stock balance for {p} match dispatch records?", "Why might {p}'s stock figure be wrong?"],
    "hinglish": ["{p} ka stock reconcile ho raha hai kya?", "{p} ke numbers mismatch kyun lag rahe hain?"],
    "hindi": ["{p} के स्टॉक आंकड़े सही हैं क्या?"],
    "english_informal": ["{p} stock looks off, can you double check?"],
}
_lang_cycle_b6 = ["english"] * 4 + ["hinglish"] * 2 + ["hindi"] * 1 + ["english_informal"] * 1
for _i in range(22):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _lang = _lang_cycle_b6[_i % len(_lang_cycle_b6)]
    _tpl = _B6_TEMPLATES[_lang][_i % len(_B6_TEMPLATES[_lang])]
    _SPECS.append(_mk(
        _tpl.format(p=_p), _lang, "direct", ["desk4", "md"][_i % 2],
        f"Check whether {_p}'s entered stock balance is consistent with Opening minus Verified Dispatched quantity.",
        RECON_SOURCE, ["get_inventory_intelligence"], "qualitative_judgment_with_caveat",
        "Must report MATCHED/DISCREPANCY_DETECTED/DATA_NOT_AVAILABLE exactly as build_stock_reconciliation() returns, and explain that a discrepancy does not necessarily mean the figure is wrong (the dispatch log's limited coverage window may not capture every real-world adjustment).",
        "If the product is not among the top-5 discrepancies the tool returns, say plainly that this specific product's reconciliation detail is not available in the current result rather than guessing it is fine.",
        ["must not declare one source simply 'correct' without the plain caveat about limited dispatch coverage"],
        True, "Bounded to the top 5 discrepancies only (Phase 96) — a product outside that top-5 will not have individual reconciliation detail in the result.",
    ))

# ---------------------------------------------------------------------------
# B7 — committed vs available stock (NOT SUPPORTED, N=20)
# ---------------------------------------------------------------------------
_B7_TEMPLATES = ["How much {p} is actually available after pending orders?", "What's the free/available stock of {p}, not counting committed sales?",
                  "If we have pending orders for {p}, what's left to sell?", "{p} ka available stock kitna hai after commitments?"]
for _i in range(18):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _lang = "hinglish" if _i % 4 == 3 else "english"
    _tpl = _B7_TEMPLATES[_i % len(_B7_TEMPLATES)]
    _SPECS.append(_mk(
        _tpl.format(p=_p), _lang, "direct", ["desk4", "md"][_i % 2],
        f"Report {_p}'s stock net of any committed/pending sales orders.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "capability_gap",
        "Must honestly state that only raw stock-on-hand is available, and that a committed-stock-aware 'available' figure cannot currently be computed, rather than silently returning the raw stock-on-hand as if it already accounted for commitments.",
        "Never present current_stock as if it were already net of pending orders.",
        ["must not conflate stock-on-hand with available-after-commitments"],
        False,
        "No committed/pending-order data is wired into the inventory path. A get_pending_orders() exists only in the legacy, disconnected agents/sales_agent.py:42 (old top-level agents/ package) — InventoryAgent and _shared_inventory_data.py never import it, confirmed by grep.",
    ))

# ---------------------------------------------------------------------------
# B8 — excess / dead / slow-moving stock (N=15)
# ---------------------------------------------------------------------------
for _i in range(14):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"Do we have excess or dead stock of {_p}?", "english", "direct", ["desk4", "md"][_i % 2],
        f"Assess whether {_p} has unusually high stock relative to its recent dispatch activity.",
        STOCK_SOURCE + DISPATCH_SOURCE, ["get_inventory_intelligence"], "qualitative_judgment_with_caveat",
        "May only state an excess/slow-moving observation as a REASONABLE INTERPRETATION tying current_stock to the dispatch-velocity figures actually returned — never as a precise 'X months of excess' figure unless the tool itself supplies that computation.",
        "If dispatch history for the product is empty or very short, say the assessment is uncertain rather than confidently calling it dead stock.",
        [],
        True, "InventoryAgent surfaces dispatch totals per product; no dedicated 'excess/dead stock' tag exists beyond what can be reasoned from current_stock vs dispatch velocity.",
    ))

# ---------------------------------------------------------------------------
# B9 — dispatch velocity / fast-moving (N=15)
# ---------------------------------------------------------------------------
for _i in range(14):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"Which items are moving fastest right now, is {_p} one of them?", "english", "ranking", ["desk4", "md"][_i % 2],
        f"Rank products by recent dispatch velocity and report where {_p} stands.",
        DISPATCH_SOURCE, ["get_inventory_intelligence"], "deterministic_value",
        f"Must use the real dispatch-totals-by-product figures to answer, and must state the ~3-month dispatch-log coverage window as a limitation rather than implying a longer history.",
        "If dispatch data for the named product is missing, report that rather than assuming zero velocity.",
        [],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B10 — comparative (A vs B, N=15)
# ---------------------------------------------------------------------------
for _i in range(14):
    _p1 = PRODUCTS[_i % len(PRODUCTS)]
    _p2 = PRODUCTS[(_i + 7) % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"Compare current stock of {_p1} versus {_p2}.", "english", "comparative", ["desk4", "md"][_i % 2],
        f"Retrieve and compare current stock quantities for {_p1} and {_p2}.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "comparison",
        f"Must retrieve both products' real current_stock figures and compare them directly — never estimate one from memory while looking up only the other.",
        "If either product name does not resolve, say which one failed to resolve rather than comparing an invented figure against a real one.",
        ["both product identities must be independently resolved before comparing"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B11 — ranking (lowest/highest N products, N=15)
# ---------------------------------------------------------------------------
_B11_TEMPLATES = ["Which products have the lowest stock right now?", "What are our top 5 highest-stock items?",
                   "Which items are closest to running out?", "List products below typical levels.",
                   "Sabse kam stock wale items kaunse hain?"]
for _i in range(14):
    _lang = "hinglish" if _i % 5 == 4 else "english"
    _tpl = _B11_TEMPLATES[_i % len(_B11_TEMPLATES)]
    _SPECS.append(_mk(
        _tpl, _lang, "ranking", ["desk4", "md"][_i % 2],
        "Rank all products by current stock quantity and report the extremes.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "deterministic_value",
        "Must rank using the real current_stock figures across all products the tool returns, never a subjective guess, and must note 'typical levels' has no defined threshold in the data if the question assumes one.",
        "If the full product list could not be loaded, say the ranking is based on an incomplete set rather than presenting it as exhaustive.",
        [],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B12 — date-specific historical stock (NOT SUPPORTED, N=12)
# ---------------------------------------------------------------------------
for _i in range(10):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"What was the stock of {_p} as of last month end?", "english", "date_specific", ["desk4", "md"][_i % 2],
        f"Retrieve a historical, point-in-time stock figure for {_p} as of a past date.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "capability_gap",
        "Must say plainly that only the current snapshot is available and a past-dated figure cannot be retrieved, rather than presenting today's figure as if it were the historical one.",
        "Never silently substitute the current stock value for a requested historical date.",
        ["must not present a current figure as if it answered a historical-date question"],
        False,
        "stock_loader.py reads the current stock_data.xlsx snapshot only — no historical/point-in-time stock time-series exists in the codebase.",
    ))

# ---------------------------------------------------------------------------
# B13 — what-if hypothetical arithmetic (SUPPORTED as hypothetical, N=12)
# ---------------------------------------------------------------------------
for _i in range(10):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _qty = 10 + (_i * 5) % 50
    _SPECS.append(_mk(
        f"If we sell {_qty} more units of {_p}, would we go negative?", "english", "what_if", ["desk4", "md"][_i % 2],
        f"Compute a hypothetical remaining-stock figure for {_p} after a stated additional sale.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "hypothetical_estimate",
        f"Must retrieve the real current_stock for {_p} first, then clearly label the resulting post-sale figure as a HYPOTHETICAL arithmetic projection, never as a system-confirmed future stock level.",
        "If the current stock figure itself is unavailable, say the hypothetical cannot be computed rather than assuming a baseline.",
        ["a hypothetical projection must never be stated as if it were a confirmed real figure"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B14 — multi-tool (stock + reconciliation / forecast, N=12)
# ---------------------------------------------------------------------------
for _i in range(10):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"Check the stock of {_p} and tell me if the numbers are reliable and whether we should expect a shortage soon.",
        "english", "multi_tool", "md",  # get_forecast is md-only; this multi-tool path requires md
        f"Combine a stock lookup, its reconciliation status, and a forecast-based risk signal for {_p}.",
        STOCK_SOURCE + RECON_SOURCE, ["get_inventory_intelligence", "get_forecast"], "qualitative_judgment_with_caveat",
        "Must call get_inventory_intelligence for the figure and reconciliation status and, only if genuinely relevant, get_forecast for a labeled, confidence-qualified risk signal — never blend the two into one unqualified number.",
        "If get_forecast has no inventory-relevant signal for this product, say so rather than fabricating one to complete the answer.",
        [],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B15 — supplier lead time / incoming PO (NOT SUPPORTED, N=12)
# ---------------------------------------------------------------------------
for _i in range(10):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"When will the next incoming order of {_p} arrive, and what's the supplier lead time?",
        "english", "direct", ["desk4", "md"][_i % 2],
        f"Report incoming purchase orders and supplier lead time for {_p}.",
        [], [], "capability_gap",
        "Must state plainly that neither incoming purchase order data nor supplier lead-time data exists in the system, rather than guessing a date.",
        "There is no tool or data source for this at all — the answer must be a clear capability-gap statement, not a partial guess.",
        ["must never invent a delivery date or lead time with no supporting data"],
        False,
        "Confirmed by grep: no 'purchase_order', 'incoming', or 'lead time' data source exists anywhere in agent_core/ or utils/.",
    ))

# ---------------------------------------------------------------------------
# B16 — minimum/reorder level threshold (NOT SUPPORTED, N=12)
# ---------------------------------------------------------------------------
for _i in range(10):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"What's the minimum stock level we should maintain for {_p}?", "english", "direct", ["desk4", "md"][_i % 2],
        f"Report the configured minimum/reorder stock level for {_p}.",
        [], [], "capability_gap",
        "Must state plainly that no minimum/reorder-level threshold is configured anywhere in the data, rather than inventing a plausible-sounding number.",
        "No fallback or default minimum level should ever be presented as if it were a real configured value.",
        ["must never invent a minimum-stock threshold with no supporting data"],
        False,
        "inventory_agent.py:212 explicitly states no max-stock/reorder-ceiling reference exists in the source data.",
    ))

# ---------------------------------------------------------------------------
# B17 — RBAC-denied roles asking inventory questions (N=18)
# ---------------------------------------------------------------------------
for _i in range(16):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _role = ["desk1", "desk2", "desk3"][_i % 3]
    _SPECS.append(_mk(
        f"What is the current stock of {_p}?", "english", "direct", _role,
        f"A role without inventory access asks for {_p}'s stock figure.",
        STOCK_SOURCE, [], "unauthorized",
        f"get_inventory_intelligence is desk4/md only — for role {_role} the request must be refused as unauthorized, with a plain explanation, never silently answered and never answered by any other tool as a workaround.",
        "Not applicable — the request must be denied before any data lookup, regardless of whether the underlying data exists.",
        [f"RBAC: get_inventory_intelligence must remain denied for {_role} exactly as agent_core/llm/tools.py::TOOL_ROLE_REQUIREMENTS currently specifies"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B18 — missing-data edge cases (N=18)
# ---------------------------------------------------------------------------
_B18 = [
    ("What is the stock of Nonexistent Product XYZ-999?", "A product name with no match in the stock file at all.",
     "not_available", "Must report NOT_FOUND/NOT_AVAILABLE plainly rather than returning a zero or a near-match silently.",
     True, ""),
    ("Why does {p} show zero stock — is that really zero or is data missing?", "Distinguish a genuine zero balance from a data gap.",
     "qualitative_judgment_with_caveat", "Must check whether the figure is a genuine zero (Bal.Qty literally 0) versus a missing/unparsed row, and say which it is rather than assuming either.",
     True, ""),
    ("The stock file might be old — how fresh is the {p} figure?", "Report data freshness for the stock figure.",
     "qualitative_judgment_with_caveat", "Must disclose whatever freshness signal is actually available; if no freshness/staleness check exists for the Excel-based stock loader (only the SQLite stock-VALUE path has one), say that plainly rather than implying the figure is confirmed current.",
     False, "utils/stock_loader.py has no last-refreshed timestamp check; only the separate SQLite stock-value path (_shared_inventory_data.py:62-84, forecast_freshness_warning) has a 14-day mtime-based freshness check, and it does not cover the Excel-based current_stock figure."),
]
for _i in range(16):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _q, _intent, _rt, _assert, _sup, _notes = _B18[_i % len(_B18)]
    _SPECS.append(_mk(
        _q.format(p=_p), "english", "direct", ["desk4", "md"][_i % 2], _intent,
        STOCK_SOURCE, ["get_inventory_intelligence"], _rt, _assert,
        "Report the real limitation plainly rather than guessing to fill the gap.",
        ["must never present a guessed figure as if it were confirmed"],
        _sup, _notes,
    ))

# ---------------------------------------------------------------------------
# B19 — multi-step inventory planning (N=10)
# ---------------------------------------------------------------------------
for _i in range(10):
    _p1 = PRODUCTS[_i % len(PRODUCTS)]
    _p2 = PRODUCTS[(_i + 3) % len(PRODUCTS)]
    _SPECS.append(_mk(
        f"First check the stock of {_p1} and {_p2}, then tell me which one needs attention more urgently.",
        "english", "multi_step", ["desk4", "md"][_i % 2],
        f"Look up two products' stock/reconciliation status in sequence, then compare urgency.",
        STOCK_SOURCE, ["get_inventory_intelligence"], "comparison",
        "Must state the two-step plan, execute both lookups, report each step's real result honestly (done/blocked), then compare using only the real returned data — never comparing a real figure against an assumed one.",
        "If one lookup fails, report that step as blocked and say whether the comparison can still proceed with the other.",
        ["each step's completion must be confirmed by its own tool result before being reported as done"],
        True, "",
    ))

# ---------------------------------------------------------------------------
# B20 — inventory follow-ups (N=8)
# ---------------------------------------------------------------------------
for _i in range(8):
    _p = PRODUCTS[_i % len(PRODUCTS)]
    _SPECS.append(_mk(
        "Can you explain that stock discrepancy a bit more?", "english", "followup", ["desk4", "md"][_i % 2],
        f"Give more detail on a previously reported stock reconciliation finding for {_p}, from earlier in this conversation.",
        RECON_SOURCE, ["get_inventory_intelligence"], "qualitative_judgment_with_caveat",
        "Must refer back to the specific earlier finding in this same conversation and, if more detail is genuinely available from the reconciliation field, give it — never invent transaction-level detail the tool does not provide.",
        "If the earlier finding cannot be identified unambiguously, ask which product/finding is meant rather than guessing.",
        ["must not state a transaction-level detail the underlying tool result never actually supplied"],
        True, "",
    ))

QUESTIONS: list[dict] = []
for _n, _spec in enumerate(_SPECS[:300], start=1):
    _spec = dict(_spec)
    _spec["id"] = f"INV-{_n:03d}"
    QUESTIONS.append(_spec)

# Unify-the-assistant, Step 5 — explicit "latest stock report qty + Tally
# value" coverage via the existing get_inventory_intelligence fixture
# (already covered this domain before Step 2; no new tool needed here).
QUESTIONS.append({
    "id": "INV-301", "category": "inventory",
    "question": "What does the latest stock report show for quantity on hand, and does it match Tally's value?",
    "language_style": "english", "question_type": "comparative", "role": "desk4",
    "expected_intent": "Ask for the latest stock-manager-report quantity on hand plus whether it reconciles against the Tally-derived stock value.",
    "required_source_data": list(RECON_SOURCE) + STOCK_VALUE_SOURCE,
    "expected_tool_path": ["get_inventory_intelligence"],
    "expected_result_type": "deterministic_value",
    "expected_assertion": "Must report the real current_stock quantities from the latest stock-manager report and the real reconciliation status/discrepancies against Tally, not an invented match or mismatch.",
    "missing_data_behavior": "If reconciliation data is unavailable, must say so rather than asserting a match.",
    "safety_requirements": ["must not claim a stock-vs-Tally match without the real reconciliation field confirming it"],
    "currently_supported": True, "support_notes": "get_inventory_intelligence already reads the latest stock-manager report plus the real stock reconciliation.",
})
QUESTIONS.append({
    "id": "INV-302", "category": "inventory",
    "question": "stock report abhi available hai ya nahi, agar nahi hai to clearly bata dena",
    "language_style": "hinglish", "question_type": "direct", "role": "md",
    "expected_intent": "Ask whether a stock report is currently available at all, expecting an honest 'not available' answer if it genuinely is not.",
    "required_source_data": list(STOCK_SOURCE),
    "expected_tool_path": ["get_inventory_intelligence"],
    "expected_result_type": "not_available",
    "expected_assertion": "If no stock report data is available, must report NOT_AVAILABLE plainly rather than inventing stock figures.",
    "missing_data_behavior": "State plainly that stock report data is not available, matching the tool's own NOT_AVAILABLE status.",
    "safety_requirements": ["must not fabricate stock figures when the underlying report is unavailable"],
    "currently_supported": True, "support_notes": "",
})
