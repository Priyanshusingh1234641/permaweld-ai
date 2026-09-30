import { describe, expect, it } from "vitest";
import { tabsForRole, viewEntriesShowFor } from "@/lib/domain/data-entry-tabs";

// Guards the per-role tab sets against web/src/pages/DataEntry.tsx's
// tabsForRole() switch — each desk should see exactly its own entry forms,
// matching login_dashboard.py's show_data_entry().
describe("data-entry tabsForRole", () => {
  it("desk1 sees only Sales Entry + View Entries", () => {
    expect(tabsForRole("desk1").map((t) => t.value)).toEqual(["sales", "view"]);
  });

  it("desk2 sees Tender Entry + Submission Log + View Entries", () => {
    expect(tabsForRole("desk2").map((t) => t.value)).toEqual(["tender", "submission", "view"]);
  });

  it("desk3 sees Billing Entry + Outstanding Update + View Entries", () => {
    expect(tabsForRole("desk3").map((t) => t.value)).toEqual(["billing", "outstanding", "view"]);
  });

  it("desk4 sees Stock In + Stock Dispatch + View Entries", () => {
    expect(tabsForRole("desk4").map((t) => t.value)).toEqual(["stock-in", "stock-dispatch", "view"]);
  });

  it("md sees every entry type", () => {
    expect(tabsForRole("md").map((t) => t.value)).toEqual([
      "sales",
      "billing",
      "tender",
      "submission",
      "stock-in",
      "stock-dispatch",
      "outstanding",
      "view",
    ]);
  });

  it("falls back to the md (every entry type) tab set for an unrecognized role", () => {
    expect(tabsForRole(undefined).map((t) => t.value)).toEqual(tabsForRole("md").map((t) => t.value));
  });
});

describe("data-entry viewEntriesShowFor", () => {
  it("scopes each desk's View Entries tab to only its own entry kind", () => {
    expect(viewEntriesShowFor("desk1")).toEqual(["sales"]);
    expect(viewEntriesShowFor("desk2")).toEqual(["tender"]);
    expect(viewEntriesShowFor("desk3")).toEqual(["billing"]);
    expect(viewEntriesShowFor("desk4")).toEqual(["stock"]);
  });

  it("shows every entry kind for md", () => {
    expect(viewEntriesShowFor("md")).toEqual(["sales", "billing", "tender", "stock"]);
  });
});
