import { describe, expect, it } from "vitest";
import {
  EMPTY_FILTERS,
  applyFilters,
  applySort,
  filterOptions,
  hasActiveFilter,
  paginate,
  visibleRows,
  type ListColumn,
} from "@/lib/domain/record-list";
import { CSV_BOM, csvCell, exportFilename, toCsv } from "@/lib/utils/excel-export";

// PART 5 — the shared filter/sort/paginate/export rules behind the three
// Portal list pages. Pure functions, so these run without rendering.

interface Row {
  number: string;
  date: string;
  client: string;
  category: string;
  state: string;
  status: string;
  total: number;
  // toCsv takes Record<string, unknown>, which needs an index signature.
  [key: string]: unknown;
}

const COLUMNS: ListColumn<Row>[] = [
  { key: "number", label: "Number", value: (r) => r.number },
  { key: "date", label: "Date", value: (r) => r.date, isDate: true },
  { key: "client", label: "Client", value: (r) => r.client, filter: "client" },
  { key: "category", label: "Category", value: (r) => r.category, filter: "category" },
  { key: "state", label: "State", value: (r) => r.state, filter: "state" },
  { key: "status", label: "Status", value: (r) => r.status, filter: "status" },
  { key: "total", label: "Total", value: (r) => r.total, numeric: true },
];

const ROWS: Row[] = [
  { number: "Q-1", date: "2026-01-10", client: "JA Engineering", category: "Product", state: "Karnataka", status: "Final", total: 1000 },
  { number: "Q-2", date: "2026-06-15", client: "Hikal Limited", category: "Service", state: "Maharashtra", status: "Awarded", total: 20000 },
  { number: "Q-3", date: "2026-12-01", client: "JA Engineering", category: "Product", state: "Tamil Nadu", status: "Draft", total: 9 },
];

const nums = (rows: Row[]) => rows.map((r) => r.number);

describe("filters", () => {
  it("no filters shows everything", () => {
    expect(applyFilters(ROWS, COLUMNS, EMPTY_FILTERS)).toHaveLength(3);
  });

  it("filters by category, state, client and status", () => {
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, category: "Product" }))).toEqual(["Q-1", "Q-3"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, state: "Maharashtra" }))).toEqual(["Q-2"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, client: "JA Engineering" }))).toEqual(["Q-1", "Q-3"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, status: "Awarded" }))).toEqual(["Q-2"]);
  });

  it("combines filters with AND, not OR", () => {
    const out = applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, category: "Product", state: "Karnataka" });
    expect(nums(out)).toEqual(["Q-1"]);
  });

  it("filters by date range, inclusive at both ends", () => {
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, dateFrom: "2026-06-15", dateTo: "2026-06-15" }))).toEqual(["Q-2"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, dateFrom: "2026-06-01" }))).toEqual(["Q-2", "Q-3"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, dateTo: "2026-06-01" }))).toEqual(["Q-1"]);
  });

  it("a record with no date is excluded from a date range rather than assumed in", () => {
    const rows = [...ROWS, { ...ROWS[0], number: "Q-NODATE", date: "" }];
    expect(nums(applyFilters(rows, COLUMNS, { ...EMPTY_FILTERS, dateFrom: "2026-01-01" }))).not.toContain("Q-NODATE");
  });

  it("search looks across every visible column", () => {
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, search: "hikal" }))).toEqual(["Q-2"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, search: "tamil" }))).toEqual(["Q-3"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, search: "Q-1" }))).toEqual(["Q-1"]);
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, search: "20000" }))).toEqual(["Q-2"]);
  });

  it("search is case and whitespace tolerant", () => {
    expect(nums(applyFilters(ROWS, COLUMNS, { ...EMPTY_FILTERS, search: "  JA ENGINEERING " }))).toEqual(["Q-1", "Q-3"]);
  });

  it("a filter with no column behind it matches nothing rather than everything", () => {
    const columnsWithoutStatus = COLUMNS.filter((c) => c.filter !== "status");
    expect(applyFilters(ROWS, columnsWithoutStatus, { ...EMPTY_FILTERS, status: "Final" })).toEqual([]);
  });

  it("hasActiveFilter tells the UI whether to offer a Clear button", () => {
    expect(hasActiveFilter(EMPTY_FILTERS)).toBe(false);
    expect(hasActiveFilter({ ...EMPTY_FILTERS, search: "x" })).toBe(true);
    expect(hasActiveFilter({ ...EMPTY_FILTERS, search: "   " })).toBe(false);
  });
});

describe("filter dropdown options", () => {
  it("are distinct, sorted, and derived from the data", () => {
    expect(filterOptions(ROWS, COLUMNS, "client")).toEqual(["Hikal Limited", "JA Engineering"]);
    expect(filterOptions(ROWS, COLUMNS, "category")).toEqual(["Product", "Service"]);
    expect(filterOptions(ROWS, COLUMNS, "state")).toEqual(["Karnataka", "Maharashtra", "Tamil Nadu"]);
  });

  it("skip blanks and the dash placeholder older records use", () => {
    const rows = [...ROWS, { ...ROWS[0], number: "Q-4", state: "" }, { ...ROWS[0], number: "Q-5", state: "-" }];
    expect(filterOptions(rows, COLUMNS, "state")).toEqual(["Karnataka", "Maharashtra", "Tamil Nadu"]);
  });

  it("are empty when no column feeds that filter", () => {
    expect(filterOptions(ROWS, COLUMNS.filter((c) => c.filter !== "state"), "state")).toEqual([]);
  });
});

describe("sorting", () => {
  it("sorts text both ways", () => {
    expect(nums(applySort(ROWS, COLUMNS, "client", "asc"))[0]).toBe("Q-2");
    expect(nums(applySort(ROWS, COLUMNS, "client", "desc"))[0]).not.toBe("Q-2");
  });

  it("sorts money numerically, not as text", () => {
    // As text, "9" would sort after "20000".
    expect(nums(applySort(ROWS, COLUMNS, "total", "asc"))).toEqual(["Q-3", "Q-1", "Q-2"]);
    expect(nums(applySort(ROWS, COLUMNS, "total", "desc"))).toEqual(["Q-2", "Q-1", "Q-3"]);
  });

  it("sorts dates correctly", () => {
    expect(nums(applySort(ROWS, COLUMNS, "date", "desc"))).toEqual(["Q-3", "Q-2", "Q-1"]);
  });

  it("never mutates the caller's array — that would corrupt the query cache", () => {
    const original = [...ROWS];
    applySort(ROWS, COLUMNS, "total", "desc");
    expect(ROWS).toEqual(original);
  });

  it("an unknown sort key leaves the order alone", () => {
    expect(nums(applySort(ROWS, COLUMNS, "nope", "asc"))).toEqual(["Q-1", "Q-2", "Q-3"]);
  });
});

describe("pagination", () => {
  it("slices and reports the range", () => {
    const page = paginate(ROWS, 1, 2);
    expect(nums(page.rows)).toEqual(["Q-1", "Q-2"]);
    expect([page.page, page.pageCount, page.total, page.from, page.to]).toEqual([1, 2, 3, 1, 2]);
  });

  it("the last page can be short", () => {
    const page = paginate(ROWS, 2, 2);
    expect(nums(page.rows)).toEqual(["Q-3"]);
    expect([page.from, page.to]).toEqual([3, 3]);
  });

  it("clamps a page beyond the end instead of showing a blank page", () => {
    const page = paginate(ROWS, 99, 2);
    expect(page.page).toBe(2);
    expect(page.rows).toHaveLength(1);
  });

  it("clamps a page below 1", () => {
    expect(paginate(ROWS, 0, 2).page).toBe(1);
    expect(paginate(ROWS, -5, 2).page).toBe(1);
  });

  it("no rows is one empty page, not zero pages", () => {
    const page = paginate([], 1, 10);
    expect([page.pageCount, page.total, page.from, page.to]).toEqual([1, 0, 0, 0]);
  });
});

describe("visibleRows — what the export writes", () => {
  it("is filtered and sorted but NOT paginated", () => {
    const out = visibleRows(ROWS, COLUMNS, { ...EMPTY_FILTERS, client: "JA Engineering" }, "total", "desc");
    expect(nums(out)).toEqual(["Q-1", "Q-3"]);
  });
});

describe("CSV export", () => {
  const cols = [
    { key: "number" as const, label: "Number" },
    { key: "client" as const, label: "Client" },
    { key: "total" as const, label: "Total" },
  ];

  it("writes a BOM so Excel reads UTF-8 rather than the system codepage", () => {
    expect(toCsv(ROWS, cols).startsWith(CSV_BOM)).toBe(true);
  });

  it("writes the header labels then one CRLF-separated row each", () => {
    const lines = toCsv(ROWS, cols).replace(CSV_BOM, "").split("\r\n");
    expect(lines[0]).toBe("Number,Client,Total");
    expect(lines[1]).toBe("Q-1,JA Engineering,1000");
    expect(lines).toHaveLength(4);
  });

  it("quotes cells containing a comma, quote or newline", () => {
    expect(csvCell("Plain")).toBe("Plain");
    expect(csvCell("A, B")).toBe('"A, B"');
    expect(csvCell('He said "hi"')).toBe('"He said ""hi"""');
    expect(csvCell("line1\nline2")).toBe('"line1\nline2"');
  });

  it("neutralises a leading =, +, - or @ so Excel does not treat it as a formula", () => {
    // An offer number like "-02" must stay text, and "=cmd" must never
    // become a live formula.
    expect(csvCell("-02")).toBe("'-02");
    expect(csvCell("=SUM(A1)")).toBe("'=SUM(A1)");
    expect(csvCell("+1")).toBe("'+1");
    expect(csvCell("@x")).toBe("'@x");
  });

  it("renders blanks as empty cells, never 'null' or 'undefined'", () => {
    expect(csvCell(null)).toBe("");
    expect(csvCell(undefined)).toBe("");
    expect(csvCell(0)).toBe("0");
  });

  it("names the file with the date so a folder of exports stays sortable", () => {
    expect(exportFilename("quotations", new Date("2026-12-03T10:00:00Z"))).toBe("quotations_2026-12-03.csv");
  });

  it("exports an empty list as just the header, not an error", () => {
    expect(toCsv([] as Row[], cols).replace(CSV_BOM, "")).toBe("Number,Client,Total");
  });
});
