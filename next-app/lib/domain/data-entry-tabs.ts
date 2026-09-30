import type { Role } from "@/types/auth";

export type DataEntryTabKey =
  | "sales"
  | "billing"
  | "tender"
  | "submission"
  | "stock-in"
  | "stock-dispatch"
  | "outstanding"
  | "view";

export interface DataEntryTabDef {
  value: DataEntryTabKey;
  label: string;
}

// Pure, render-free port of web/src/pages/DataEntry.tsx's tabsForRole() —
// mirrors login_dashboard.py's show_data_entry() per-role tab sets exactly:
// each desk only sees the entry forms relevant to its own work. Kept
// side-effect-free and independent of any JSX so role→tab-set logic is
// unit-testable without rendering the page (see tests/data-entry-tabs.test.ts).
export function tabsForRole(role: Role | undefined): DataEntryTabDef[] {
  switch (role) {
    case "desk1":
      return [
        { value: "sales", label: "Sales Entry" },
        { value: "view", label: "View Entries" },
      ];
    case "desk2":
      return [
        { value: "tender", label: "Tender Entry" },
        { value: "submission", label: "Submission Log" },
        { value: "view", label: "View Entries" },
      ];
    case "desk3":
      return [
        { value: "billing", label: "Billing Entry" },
        { value: "outstanding", label: "Outstanding Update" },
        { value: "view", label: "View Entries" },
      ];
    case "desk4":
      return [
        { value: "stock-in", label: "Stock In" },
        { value: "stock-dispatch", label: "Stock Dispatch" },
        { value: "view", label: "View Entries" },
      ];
    default: // md — every entry type
      return [
        { value: "sales", label: "Sales" },
        { value: "billing", label: "Billing" },
        { value: "tender", label: "Tender" },
        { value: "submission", label: "Submission" },
        { value: "stock-in", label: "Stock In" },
        { value: "stock-dispatch", label: "Stock Out" },
        { value: "outstanding", label: "Outstanding" },
        { value: "view", label: "View All" },
      ];
  }
}

// Which entry kinds a given role's "View Entries" tab should show —
// mirrors each ViewEntriesTab show={[...]} call in the legacy switch above.
export function viewEntriesShowFor(role: Role | undefined): ("sales" | "billing" | "tender" | "stock")[] {
  switch (role) {
    case "desk1":
      return ["sales"];
    case "desk2":
      return ["tender"];
    case "desk3":
      return ["billing"];
    case "desk4":
      return ["stock"];
    default:
      return ["sales", "billing", "tender", "stock"];
  }
}
