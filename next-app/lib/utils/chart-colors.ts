// Shared chart palette for every Recharts instance across the migrated
// pages (Sales, Accounts, Tender, Tally, Analytics, Forecasting, ...) so
// none of them hardcode ad-hoc hex values the way web/'s pages each did.
// Built from the same design tokens next-app/app/globals.css already
// defines — kept as plain hex here because Recharts' SVG fills need a
// resolved color string, not a CSS var, at render time in some browsers.
export const CHART_PRIMARY = "#A9754C"; // --accent
export const CHART_SECONDARY = "#3B2A20"; // --primary
export const CHART_GRID = "#E7DFD3"; // --border

// A categorical sequence for pie/bar-by-category charts — warm browns
// first, then enough hue variety to stay distinguishable up to ~10
// categories (matching the largest real category counts found in the
// audit, e.g. Tender's 6-category PO status breakdown).
export const CHART_CATEGORICAL = [
  "#A9754C",
  "#3B2A20",
  "#C1631B",
  "#2F5D8A",
  "#1F7A4D",
  "#8A6A2F",
  "#B3261E",
  "#6A4A8A",
  "#4A8A7A",
  "#8A4A2F",
];

export function categoricalColor(index: number): string {
  return CHART_CATEGORICAL[index % CHART_CATEGORICAL.length];
}
