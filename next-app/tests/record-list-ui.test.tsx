import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { RecordList } from "@/components/shared/record-list";
import * as exportUtil from "@/lib/utils/excel-export";
import type { ListColumn } from "@/lib/domain/record-list";

// PART 5 — the shared list surface behind Quotations, Awarded and Sales
// Invoices. The filter/sort/paginate rules themselves are tested without
// rendering in record-list.test.ts; this covers the wiring: that the
// controls appear, act on the rows, and that Export writes the FILTERED
// list rather than everything.

interface Row {
  number: string;
  date: string;
  client: string;
  status: string;
  total: number;
}

const COLUMNS: ListColumn<Row>[] = [
  { key: "number", label: "Number", value: (r) => r.number },
  { key: "date", label: "Date", value: (r) => r.date, isDate: true },
  { key: "client", label: "Client", value: (r) => r.client, filter: "client" },
  { key: "status", label: "Status", value: (r) => r.status, filter: "status" },
  { key: "total", label: "Total", value: (r) => r.total, numeric: true },
];

function rows(n: number): Row[] {
  return Array.from({ length: n }, (_, i) => ({
    number: `Q-${i + 1}`,
    date: `2026-01-${String((i % 28) + 1).padStart(2, "0")}`,
    client: i % 2 === 0 ? "JA Engineering" : "Hikal Limited",
    status: i % 3 === 0 ? "Awarded" : "Draft",
    total: (i + 1) * 100,
  }));
}

function renderList(data: Row[], extra: Partial<React.ComponentProps<typeof RecordList<Row>>> = {}) {
  return render(
    <RecordList
      rows={data}
      columns={COLUMNS}
      exportName="quotations"
      emptyMessage="Nothing here yet."
      rowKey={(r) => r.number}
      defaultSortKey="date"
      {...extra}
    />
  );
}

function bodyRowNumbers(): string[] {
  const body = document.querySelector("tbody")!;
  return Array.from(body.querySelectorAll("tr")).map((tr) => tr.querySelector("td")?.textContent ?? "");
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("RecordList — controls", () => {
  it("shows the search box, the filters that have columns, and the date range", () => {
    renderList(rows(3));
    expect(screen.getByLabelText("Search quotations")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by client")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter by status")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter from date")).toBeInTheDocument();
    expect(screen.getByLabelText("Filter to date")).toBeInTheDocument();
  });

  it("does not show a filter with no column behind it", () => {
    renderList(rows(3));
    // No column declares filter: "state" or "category" here.
    expect(screen.queryByLabelText("Filter by state")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Filter by category")).not.toBeInTheDocument();
  });

  it("builds the filter options from the data", () => {
    renderList(rows(4));
    const clientFilter = screen.getByLabelText("Filter by client");
    expect(Array.from(clientFilter.querySelectorAll("option")).map((o) => o.textContent)).toEqual([
      "All clients", "Hikal Limited", "JA Engineering",
    ]);
  });

  it("filters the visible rows and says how many were filtered out", async () => {
    renderList(rows(4));
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Filter by client"), "Hikal Limited");

    // Default sort is date DESC, so Q-4 (Jan 4) precedes Q-2 (Jan 2).
    expect(bodyRowNumbers()).toEqual(["Q-4", "Q-2"]);
    expect(screen.getByText(/Showing 1–2 of 2/)).toBeInTheDocument();
    expect(screen.getByText(/filtered from 4/)).toBeInTheDocument();
  });

  it("searches across every column", async () => {
    renderList(rows(4));
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Search quotations"), "Awarded");
    expect(bodyRowNumbers()).toEqual(["Q-4", "Q-1"]);
  });

  it("offers Clear only once something is filtered, and it resets everything", async () => {
    renderList(rows(4));
    const user = userEvent.setup();
    expect(screen.queryByLabelText("Clear filters")).not.toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filter by client"), "Hikal Limited");
    await user.click(screen.getByLabelText("Clear filters"));

    expect(bodyRowNumbers()).toHaveLength(4);
    expect(screen.getByLabelText("Filter by client")).toHaveValue("");
  });

  it("says plainly when filters match nothing, without hiding the controls", async () => {
    renderList(rows(4));
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Search quotations"), "nothing-matches-this");

    expect(screen.getByText("No records match these filters.")).toBeInTheDocument();
    expect(screen.getByLabelText("Search quotations")).toBeInTheDocument();
  });

  it("shows the module's own empty message when there is no data at all", () => {
    renderList([]);
    expect(screen.getByText("Nothing here yet.")).toBeInTheDocument();
  });
});

describe("RecordList — sorting", () => {
  it("sorts by a clicked column and flips direction on a second click", async () => {
    renderList(rows(3));
    const user = userEvent.setup();

    await user.click(screen.getByLabelText("Sort by Total"));
    expect(bodyRowNumbers()).toEqual(["Q-1", "Q-2", "Q-3"]);

    await user.click(screen.getByLabelText("Sort by Total"));
    expect(bodyRowNumbers()).toEqual(["Q-3", "Q-2", "Q-1"]);
  });

  it("sorts money numerically — 9 before 100, not after", async () => {
    render(
      <RecordList
        rows={[
          { number: "A", date: "2026-01-01", client: "X", status: "Draft", total: 100 },
          { number: "B", date: "2026-01-02", client: "X", status: "Draft", total: 9 },
        ]}
        columns={COLUMNS}
        exportName="quotations"
        emptyMessage="-"
        rowKey={(r) => r.number}
        defaultSortKey="date"
      />
    );
    const user = userEvent.setup();
    await user.click(screen.getByLabelText("Sort by Total"));
    expect(bodyRowNumbers()).toEqual(["B", "A"]);
  });
});

describe("RecordList — pagination", () => {
  it("pages at 25 rows and reports the range", () => {
    renderList(rows(30));
    expect(screen.getByText(/Showing 1–25 of 30/)).toBeInTheDocument();
    expect(screen.getByText("Page 1 of 2")).toBeInTheDocument();
    expect(bodyRowNumbers()).toHaveLength(25);
  });

  it("has no pager when everything fits on one page", () => {
    renderList(rows(5));
    expect(screen.queryByText(/Page 1 of/)).not.toBeInTheDocument();
  });

  it("moves between pages and disables the ends", async () => {
    renderList(rows(30));
    const user = userEvent.setup();
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();
    expect(bodyRowNumbers()).toHaveLength(5);
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("filtering returns to page 1 — staying on a now-empty page looks like data loss", async () => {
    renderList(rows(30));
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Page 2 of 2")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Filter by client"), "Hikal Limited");
    expect(screen.getByText(/Showing 1–/)).toBeInTheDocument();
  });
});

describe("RecordList — Excel export", () => {
  it("exports the filtered, sorted rows — not the whole list", async () => {
    const spy = vi.spyOn(exportUtil, "exportRowsToExcel").mockImplementation(() => {});
    renderList(rows(4));
    const user = userEvent.setup();

    await user.selectOptions(screen.getByLabelText("Filter by client"), "Hikal Limited");
    await user.click(screen.getByLabelText("Export to Excel"));

    const [exported, columns, name] = spy.mock.calls[0];
    expect(exported.map((r) => r.number)).toEqual(["Q-4", "Q-2"]);
    expect(columns.map((c) => c.label)).toEqual(["Number", "Date", "Client", "Status", "Total"]);
    expect(name).toBe("quotations");
  });

  it("exports every visible column, using the on-screen value", async () => {
    const spy = vi.spyOn(exportUtil, "exportRowsToExcel").mockImplementation(() => {});
    renderList(rows(1));
    const user = userEvent.setup();
    await user.click(screen.getByLabelText("Export to Excel"));

    expect(spy.mock.calls[0][0][0]).toEqual({
      number: "Q-1", date: "2026-01-01", client: "JA Engineering", status: "Awarded", total: 100,
    });
  });

  it("the export button is disabled when nothing matches", async () => {
    renderList(rows(4));
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Search quotations"), "nothing-matches");
    expect(screen.getByLabelText("Export to Excel")).toBeDisabled();
  });
});

describe("RecordList — rows", () => {
  it("calls back with the clicked row", async () => {
    const onRowClick = vi.fn();
    renderList(rows(3), { onRowClick });
    const user = userEvent.setup();

    const body = document.querySelector("tbody")!;
    await user.click(within(body).getByText("Q-2"));
    expect(onRowClick).toHaveBeenCalledWith(expect.objectContaining({ number: "Q-2" }));
  });

  it("shows a loading state instead of an empty table", () => {
    renderList([], { isLoading: true });
    expect(screen.queryByText("Nothing here yet.")).not.toBeInTheDocument();
  });

  it("shows an error state with a retry", async () => {
    const onRetry = vi.fn();
    renderList([], { isError: true, onRetry });
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: /retry/i }));
    expect(onRetry).toHaveBeenCalled();
  });
});
