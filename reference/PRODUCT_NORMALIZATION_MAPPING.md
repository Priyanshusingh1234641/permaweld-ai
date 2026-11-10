# Product normalization mapping — Omega/Magna/CTRL/TLV groups

MASTER TASK v3, Part 3 — reviewable product-group mapping. **Not a heuristic guess**: every
mapping below is Tally's own real stock-group hierarchy (the `parent` field already present on
`stock_item_current`/`stock_item_master`), joined onto `sales_detail_lines`/`purchase_detail_lines`
by `agent_core/analytics_store/build.py::_attach_product_groups()` — confirmed in Part 2 to need
no separate mapping table (unlike `utils/stock_loader.py`'s Excel-based `_OMEGA_SUBCATS`/
`_CTRL_SUBCATS` guesswork, which only exists because that Excel sheet has no such column).

**If a product below is grouped wrong**, the fix belongs in Tally itself (correct that stock
item's own Group/Parent) — this app reads Tally's classification, it never invents one.

**Generated**: 2026-11-05, from the live analytics store (147 distinct products actually
sold/purchased, across all periods in the store). **0 unclassified** — every product that has
ever appeared on a real sales/purchase voucher currently resolves to a real Tally stock group.
Regenerate (same query, see `agent_core/analytics_store/query_metric.py`'s own test fixture for
the shape) after any `rebuild_analytics_store()` run if Tally's own groupings change.

**Customer name normalization** has its own existing, dedicated review page —
`/customer-identity-review` — not duplicated here; this file is product-grouping only.

## Alias — "Omega Magna"

**Owner decision, 2026-11-10: "Omega Magna" = OMEGA + MAGNA combined.** There is no third real
Tally stock group by this name — it is a combined alias over the two real groups below, resolved
in code by `agent_core/analytics_store/query_metric.py`'s `_PRODUCT_GROUP_ALIASES` (a
`product_group` filter of "Omega Magna"/"OMEGA MAGNA"/etc. matches both real groups via SQL
`IN(...)`, never a single `=` match that would otherwise match nothing). This is a **filter-only**
alias — `dimension="product_group"` breakdowns still report OMEGA and MAGNA as the two separate
real groups they are; combining them there would double-count against a plain "by product group"
breakdown. Golden eval coverage: `tests/test_phase_v3_golden_eval.py`'s
`TestGoldenEvalOmegaMagnaAlias`.

## CTRL (4 products)

- Charges for Carrying Out Thermography Service
- Charges for Condition Monitoring Service Using
- Charges for Predictive Maintenance Services
- System Sustenance Audit

## Finalloy (2 products)

- Finalloy 5500 Heat Protect
- Finalloy AST 111 10g

## MAGNA (17 products)

- MAGNA 303 10G
- MAGNA 303 12G
- MAGNA 303 16G
- MAGNA 303 8G
- MAGNA 305 8g
- MAGNA 307 10G
- MAGNA 307 12G
- MAGNA 405 10G
- MAGNA 480 10g
- MAGNA 480 12G
- MAGNA 505 10G
- MAGNA 720 10G
- MAGNA 770 10G
- MAGNA 770 12G
- MAGNA 8N12 10g
- MAGNA 8N12 12G
- MAGNA 940 TUBE

## OMEGA (45 products)

- CORIUM 127
- CORIUM Z 190
- CORRIUM Z 128 *(note: "CORRIUM" vs "CORIUM Z 190" above — a real spelling inconsistency in
  Tally's own item names, cosmetic, not a grouping error; both correctly resolve to OMEGA)*
- OMEGA 101 5LT
- OMEGA 22 5KG
- OMEGA 28 CAN
- OMEGA 33 5KG
- OMEGA 35 5KG
- OMEGA 51 5KG
- OMEGA 57NLG3
- OMEGA 58 5KG
- OMEGA 58 CART
- OMEGA 580 - LT
- OMEGA 612-20 (20 LTR)
- OMEGA 612-20 5LT
- OMEGA 612-30 (2O LTR)
- OMEGA 612-30 5LT
- OMEGA 613-20 20LTR
- OMEGA 613-30 20LTR
- OMEGA 636 5LT
- OMEGA 638C
- OMEGA 64 5KG
- OMEGA 646-90 5LT
- OMEGA 65 5KG
- OMEGA 680-140 5LT
- OMEGA 690 VG 460 - 20LT
- OMEGA 690-140 5LT
- OMEGA 690-460 5LT
- OMEGA 690-90 Ltr
- OMEGA 71 5KG
- OMEGA 73 5KG
- OMEGA 73 CART
- OMEGA 77 00GRADE
- OMEGA 77 5KG
- OMEGA 77 CART
- OMEGA 85 5KG
- OMEGA 903 5LT
- OMEGA 904 5LT
- OMEGA 907 5LT
- OMEGA 909 CAN
- OMEGA 917 5LT
- OMEGA 95 5KG
- OMEGA 99 454gm
- Omega 99 5kg *(note: lowercase "Omega" — same cosmetic inconsistency as CORRIUM above, same
  item, correctly grouped)*

## Primary (5 products)

These are real items whose Tally parent group is literally "Primary" (no sub-group assigned) —
mostly survey/mobilisation services, not Omega/Magna/CTRL/TLV products:

- Carrying Out Inert Gases N2 & Hydrocarbon Leak Survey
- Charges for Acoustic Survey of Control Valve
- Charges for Mobilisation & Demo
- Maintenance and repair services
- VLV,BAL,SGL PCE,FULL BOR,DN 65,A182-F22

## Services (12 products)

Real Tally "Services" stock group — correctly excluded from physical-stock calculations
app-wide (see `agent_core/tally_history/business_unit_classification.py`):

- Air Leak Survey
- CV/SDV Healthiness Chechking
- Carrying Out Pressure Leak Survey
- Charges for Carrying Out Compressed Air,
- Commission on Sale
- Condition Monitoring Servey
- Insulation Survey
- Nitrogen Leak Survey
- PSV Survey
- Steam Trap Survey
- Thermal Inspection Survey
- Thermography Survey

## TLV Traps (36 products)

- F46+L21_20mm
- F46_15 ASME-SW CONNECTER+ L21 QUICKTRAP
- F46_20 ASME-SW CONNECTER+ L21 QUICKTRAP
- F46_20 BSPT CONNECTOR + L21
- F46_25 ASME-SW CONNECTER+ L21 QUICKTRAP
- FREE FLOAT STEAM TRAP - 15MM LV21CF8B.
- J3S-X-14 Repair Kit (25mm)
- J3S-X-14 Repair Kit - 15mm
- J3S-X-14_25 NPT STEAM TRAP
- J3S-X-21_15 BSPT STEAM TRAP
- J3S-X-21_20 CF8 RC(PT)/BSPT (IBR) STEAM TRAP
- J3S-X-21_25 BSPT STEAM TRAP
- J3S-X-5_15 BSPT STEAM TRAP
- J3S-X-5_20 BSPT STEAM TRAP
- J3SX 14_15 BSPT STEAM TRAP
- J3SX 14_25 BSPT STEAM TRAP
- J3X-8-20MM FREE FLOAT STEAM TRAP
- J5X-21_40 BSPT STEAM TRAP
- J7.5X-10_80 MM 300#RFSTEAM TRAP
- J7X-14_40 - STEAM TRAP VALVE
- JA3-16_15 BSPT AIR TRAP
- JF5X-16-FLENGED 150RF-50MM
- JF5X-16_25 ASME150#RF STEAM TRAP
- JF5X-16_25MM REPAIR KIT
- JF5X-16_25mm FLOAT
- JF5X-5_25 ASME300#RF STEAM TRAP
- LA21_BSPT AIR VENT
- P46SRN_15 ASME-SW (Ibr) STEAM TRAP
- P46SRN_20ASME-SW(IBR)STEAM TRAP
- Repair Kit J7.2X-10 -40 mm
- SJ6-10_40 FC250 BSPT STEAM TRAP
- SJ6FVX-22 EN5.3103 PN-40 40MM FREE FLOAT STEAM TRAP
- SP: P46SRN 15MM REPAIR KT(000-UB0540)
- SS1NH-21_20 ASME-SW STEAM TRAP
- SS1VH-21 CF8 S.W /ASME 15MM FREE FLOAT STEAM TRAP
- SS5-P_40 CLAMP/ASME BPE CLEAN STEAM TRAP
- STEAM TRAP - 15MM P21S CA40 P.T./BSPT
- STEAM TRAP - 8MM / P21S CA40 P.T./BSPT *(the real item name contains an embedded newline —
  cosmetic Tally data-entry artifact, not a grouping error)*

## VALVES (25 products)

- BALL AND CAP
- C21ALVZZ- 712K0101-001
- J3SX- 21-20 MM -NPT
- U211MAVZ-F11KA101-001
- VALV BALL EMER STEAM VALVTECH DCU
- VALVE SPARES - BALL
- VALVE SPARES - BALL & END CAP
- VALVE SPARES - BODY NUT
- VALVE SPARES - BODY STUD
- VALVE SPARES - EMRV PACKING
- VALVE SPARES - EMRV SEAT
- VALVE SPARES - ENDCAP
- VALVE SPARES - GASKET
- VALVE SPARES - GLAND
- VALVE SPARES - GLAND SPRING
- VALVE SPARES - PACKING
- VALVE SPARES - PACKING NUT
- VALVE SPARES - PACKING STUD
- VALVE SPARES - SEAL BODY
- VALVE SPARES - SEAT
- VALVE SPARES - SPRING
- VALVE SPARES - STEM
- VALVE V53G-RF-FP-B020-005FF-001
- Valve Trap
- Valve-Packing

## Owner review checklist

- [ ] Confirm "Primary" (5 items) and "Services" (12 items) are correctly NOT part of
      Omega/Magna/CTRL/TLV reporting — they currently are not, by design.
- [ ] Spot the two cosmetic naming inconsistencies flagged inline above (CORRIUM/CORIUM,
      Omega/OMEGA casing) — these do NOT affect grouping (both resolve correctly), only visual
      tidiness if the owner wants Tally's own item names cleaned up.
- [ ] If any product above is in the wrong top-level group, correct it in Tally (Stock Item →
      Group) — this app will pick up the change on the next `rebuild_analytics_store()` run,
      no app-side code change needed.
