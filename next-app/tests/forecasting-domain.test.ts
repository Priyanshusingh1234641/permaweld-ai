import { describe, expect, it } from "vitest";
import { classifyRiskSource } from "@/lib/domain/forecasting";

// Guards the per-risk-card Data Authority labeling on the Forecasting
// page's Business Risks tab — see BATCH5_COMPLETION_REPORT.md.
describe("classifyRiskSource", () => {
  it("labels FX Risk as REAL (a genuine live USD/INR quote)", () => {
    expect(classifyRiskSource("💱 FX Risk").kind).toBe("REAL");
  });

  it("labels Collection Risk as STALE and names the authoritative figure explicitly", () => {
    const result = classifyRiskSource("💳 Collection Risk");
    expect(result.kind).toBe("STALE");
    expect(result.note).toContain("1,75,34,732.53");
    expect(result.note.toLowerCase()).toContain("never merge");
  });

  it("labels Stock/Customer Concentration risks as STALE (same SQLite snapshot)", () => {
    expect(classifyRiskSource("📦 Stock Concentration").kind).toBe("STALE");
    expect(classifyRiskSource("🏢 Customer Concentration").kind).toBe("STALE");
  });

  it("defaults an unrecognized risk category to STALE rather than REAL", () => {
    expect(classifyRiskSource("Some Future Risk Category").kind).toBe("STALE");
  });
});
