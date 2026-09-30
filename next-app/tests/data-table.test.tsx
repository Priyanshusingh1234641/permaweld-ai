import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { DataTable } from "@/components/shared/data-table";

describe("DataTable", () => {
  it("shows an empty state for zero rows, never a fabricated placeholder row", () => {
    render(<DataTable rows={[]} emptyLabel="No entries yet." />);
    expect(screen.getByText("No entries yet.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
  });

  it("renders columns from the first row's real keys when none are given", () => {
    render(<DataTable rows={[{ client: "Acme", value: 100 }]} />);
    expect(screen.getByText("client")).toBeInTheDocument();
    expect(screen.getByText("value")).toBeInTheDocument();
    expect(screen.getByText("Acme")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
  });

  it("respects an explicit column subset/order", () => {
    render(<DataTable rows={[{ a: 1, b: 2, c: 3 }]} columns={["c", "a"]} />);
    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers).toEqual(["c", "a"]);
  });

  it("caps rendered rows at maxRows and says so", () => {
    const rows = Array.from({ length: 5 }, (_, i) => ({ n: i }));
    render(<DataTable rows={rows} maxRows={2} />);
    expect(screen.getAllByRole("row")).toHaveLength(3); // header + 2 data rows
    expect(screen.getByText(/Showing 2 of 5 rows/)).toBeInTheDocument();
  });

  it("filters rows by search text when searchable", async () => {
    const user = userEvent.setup();
    render(<DataTable rows={[{ client: "Acme" }, { client: "Globex" }]} searchable />);
    await user.type(screen.getByPlaceholderText("Search…"), "acme");
    expect(screen.getByText("Acme")).toBeInTheDocument();
    expect(screen.queryByText("Globex")).not.toBeInTheDocument();
  });
});
