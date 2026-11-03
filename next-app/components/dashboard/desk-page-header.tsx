// MASTER TASK v2, Part A.3 — TopBar (components/layout/topbar.tsx) now
// renders the greeting + role header row for every page via
// usePageHeader's `greeting` flag (the DeskPageHeader component this file
// used to export is retired); `greeting`/firstNameTitleCase/ROLE_LABEL
// stay here and exported since TopBar imports them directly.
export function greeting(): string {
  const h = new Date().getHours();
  if (h < 12) return "Good morning";
  if (h < 17) return "Good afternoon";
  return "Good evening";
}

// Visual review pass — "Good afternoon, Demo Person 02 QA" (a full real name,
// or an all-caps one like "Demo Person 02" straight from a legacy record)
// read worse than a plain first name. Title-cases just the first word —
// never invents a name, never drops information the user can't still see
// (the full name/role still appear in the sidebar's own profile block and
// TopBar's avatar dropdown).
export function firstNameTitleCase(name: string): string {
  const first = name.trim().split(/\s+/)[0] ?? "";
  if (!first) return "there";
  return first[0].toUpperCase() + first.slice(1).toLowerCase();
}

// Live-review fix — the sidebar's own full-name display showed the raw
// record verbatim (e.g. an all-caps "Demo Person 02" straight from
// the source data). Title-cases every word, same per-word rule
// firstNameTitleCase already applies to the first one — never invents or
// drops a word, just normalizes casing.
export function fullNameTitleCase(name: string): string {
  return name
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w[0].toUpperCase() + w.slice(1).toLowerCase())
    .join(" ");
}

export const ROLE_LABEL: Record<string, string> = {
  md: "Managing Director",
  desk1: "Sales Desk",
  desk2: "Tender Desk",
  desk3: "Accounts Desk",
  desk4: "Stock Desk",
};
