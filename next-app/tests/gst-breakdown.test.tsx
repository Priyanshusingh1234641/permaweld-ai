import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { GstBreakdown } from "@/components/shared/gst-breakdown";

// Same calculation web/src/components/GstBreakdown.tsx uses — verified
// against hand-computed expectations, not just "it renders."
describe("GstBreakdown", () => {
  it("renders nothing for a zero or negative value", () => {
    const { container: a } = render(<GstBreakdown value={0} state="Karnataka" gstPct={18} />);
    expect(a.textContent).toBe("");
    const { container: b } = render(<GstBreakdown value={-100} state="Karnataka" gstPct={18} />);
    expect(b.textContent).toBe("");
  });

  it("splits Karnataka into equal CGST + SGST halves", () => {
    render(<GstBreakdown value={100000} state="Karnataka" gstPct={18} />);
    expect(screen.getByText(/Karnataka → CGST \+ SGST/)).toBeInTheDocument();
    // 9% of 100000 = 9000 each; grand total = 118000.
    expect(screen.getAllByText("₹9,000")).toHaveLength(2); // CGST and SGST both show the same value
    expect(screen.getByText("₹1,18,000")).toBeInTheDocument();
  });

  it("is case/whitespace-insensitive when matching Karnataka", () => {
    render(<GstBreakdown value={1000} state="  karnataka  " gstPct={18} />);
    expect(screen.getByText(/Karnataka → CGST \+ SGST/)).toBeInTheDocument();
  });

  it("uses IGST for any non-Karnataka state", () => {
    render(<GstBreakdown value={100000} state="Maharashtra" gstPct={18} />);
    expect(screen.getByText(/Outside Karnataka → IGST/)).toBeInTheDocument();
    // 18% of 100000 = 18000; grand total = 118000.
    expect(screen.getByText("₹1,18,000")).toBeInTheDocument();
  });
});
