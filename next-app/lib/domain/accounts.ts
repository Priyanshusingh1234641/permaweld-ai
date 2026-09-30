import { AGING_BUCKET_ORDER } from "@/types/accounts";

// The backend's `aging`/`monthly_*` dicts are plain objects — object key
// order is not a guaranteed contract. These helpers put them in the
// correct display order (day-range ascending, or chronological for
// month keys) without altering any value.
export function sortedAgingEntries(aging: Record<string, number>): { label: string; value: number }[] {
  return AGING_BUCKET_ORDER.filter((label) => label in aging).map((label) => ({ label, value: aging[label] }));
}

// smart_accounts.py's `month` column holds full fiscal-month names
// (MONTH_DISPLAY: "April".."March", an Indian April-start fiscal year),
// not a sortable date string — so a plain alphabetical sort would put
// "April" after "August". Order explicitly by fiscal-year position
// instead; any unrecognized label sorts after all known months rather
// than being dropped.
const FISCAL_MONTH_ORDER = [
  "April", "May", "June", "July", "August", "September",
  "October", "November", "December", "January", "February", "March",
];

export function sortedMonthEntries(monthly: Record<string, number>): { month: string; value: number }[] {
  return Object.entries(monthly)
    .sort(([a], [b]) => {
      const ia = FISCAL_MONTH_ORDER.indexOf(a);
      const ib = FISCAL_MONTH_ORDER.indexOf(b);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    })
    .map(([month, value]) => ({ month, value }));
}
