export type RiskSourceKind = "REAL" | "STALE";

// Pure port of the per-risk-card source classification in
// components/forecasting/risks-tab.tsx — separated for unit testing (see
// tests/forecasting-domain.test.ts). The Collection Risk card reads
// data/permaweld.db's `outstanding` table, confirmed live this session to
// be the same non-authoritative SQLite figure DATA_AUTHORITY_FINAL_AUDIT.md
// warns about — this must never be confused with the authoritative
// Accounts > Outstanding total.
export function classifyRiskSource(category: string): { kind: RiskSourceKind; note: string } {
  if (category.includes("FX Risk")) {
    return { kind: "REAL", note: "USD/INR is a live quote." };
  }
  if (category.includes("Collection Risk")) {
    return {
      kind: "STALE",
      note: "Reads a separate SQLite snapshot table — NOT the authoritative Outstanding figure (₹1,75,34,732.53, Accounts > Outstanding). Never merge these two numbers.",
    };
  }
  return { kind: "STALE", note: "Reads the same stale SQLite stock/sales snapshot used elsewhere on this page." };
}
