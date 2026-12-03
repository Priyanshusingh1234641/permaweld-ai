// Live invoice/quotation totals for the browser.
//
// This is a deliberate mirror of agent_core/portal/{money,gst,states}.py.
// The backend recomputes everything on save and is the authority — this
// exists only so the figures update as the user types. The two MUST agree,
// so tests/portal-totals.test.ts asserts the same cases as
// tests/test_portal_shared_rules.py (same inputs, same expected numbers).

export const GST_RATES = [0, 5, 12, 18, 28];
export const DEFAULT_GST_RATE = 18;

export const HOME_STATE = "Karnataka";

/** Round to 2 decimals half-UP, like an invoice — not JS's toFixed, and
 *  not banker's rounding. Math.round(2.675 * 100) / 100 gives 2.67 in
 *  binary float; an invoice must show 2.68. The epsilon nudge corrects
 *  the representation error before rounding. */
export function money2(value: number | string | null | undefined): number {
  const n = typeof value === "string" ? parseFloat(value) : value;
  if (n === null || n === undefined || Number.isNaN(n)) return 0;
  const scaled = n * 100;
  // Pull the value back onto the decimal it was meant to be before
  // rounding, so 2.675 * 100 (= 267.49999999999997) becomes 267.5.
  const corrected = Math.round(scaled * 1e6) / 1e6;
  return (Math.sign(corrected) * Math.round(Math.abs(corrected))) / 100;
}

const ONES = [
  "", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
  "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
  "Seventeen", "Eighteen", "Nineteen",
];
const TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"];

function underThousand(n: number): string {
  if (n < 20) return ONES[n];
  if (n < 100) {
    const rest = n % 10;
    return (TENS[Math.floor(n / 10)] + (rest ? " " + ONES[rest] : "")).trim();
  }
  const rest = n % 100;
  return (ONES[Math.floor(n / 100)] + " Hundred" + (rest ? " " + underThousand(rest) : "")).trim();
}

/** Indian numbering: thousand, lakh, crore — never million/billion. */
export function numberToIndianWords(n: number): string {
  if (n === 0) return "Zero";
  const parts: string[] = [];
  const crore = Math.floor(n / 10000000);
  let rest = n % 10000000;
  const lakh = Math.floor(rest / 100000);
  rest %= 100000;
  const thousand = Math.floor(rest / 1000);
  rest %= 1000;

  if (crore) {
    // Above 99 crore, Indian usage keeps counting in crore ("One Thousand
    // Crore"), so recurse rather than cap.
    parts.push((crore > 999 ? numberToIndianWords(crore) : underThousand(crore)) + " Crore");
  }
  if (lakh) parts.push(underThousand(lakh) + " Lakh");
  if (thousand) parts.push(underThousand(thousand) + " Thousand");
  if (rest) parts.push(underThousand(rest));
  return parts.join(" ");
}

/** "Rupees One Lakh … and Fifty Paise Only". Paise appear only when there
 *  actually are any, which is how a real invoice reads. */
export function amountInWords(amount: number): string {
  const value = money2(amount);
  const negative = value < 0;
  const abs = Math.abs(value);
  const rupees = Math.floor(abs);
  // Round, don't truncate: money2 already fixed the representation, but
  // (1180.05 - 1180) * 100 is 4.999999999 in float.
  const paise = Math.round((abs - rupees) * 100);

  let words = `Rupees ${numberToIndianWords(rupees)}`;
  if (paise) words += ` and ${numberToIndianWords(paise)} Paise`;
  words += " Only";
  return negative ? "Minus " + words : words;
}

/** True => CGST + SGST, false => IGST. An unrecognised state is NOT home:
 *  defaulting it to Karnataka would under-collect tax on an inter-state
 *  sale. Mirrors states.py's is_home_state, including the trim/case
 *  tolerance, but not its full alias table — the state always arrives from
 *  the backend-supplied dropdown here. */
export function isHomeState(state: string): boolean {
  return (state || "").trim().toLowerCase() === HOME_STATE.toLowerCase();
}

export interface TotalsLine {
  qty?: number | null;
  rate?: number | null;
}

export interface PortalTotals {
  lineTotals: number[];
  subtotal: number;
  applyGst: boolean;
  gstRate: number;
  gstType: "CGST+SGST" | "IGST" | "NONE";
  cgstRate: number;
  cgstAmount: number;
  sgstRate: number;
  sgstAmount: number;
  igstRate: number;
  igstAmount: number;
  gstAmount: number;
  grandTotal: number;
  grandTotalInWords: string;
}

export function lineTotal(qty: number | null | undefined, rate: number | null | undefined): number {
  return money2((qty || 0) * (rate || 0));
}

export function computeTotals(
  items: TotalsLine[],
  { state, applyGst = true, gstRate = DEFAULT_GST_RATE }: { state: string; applyGst?: boolean; gstRate?: number }
): PortalTotals {
  const lineTotals = items.map((i) => lineTotal(i.qty, i.rate));
  const subtotal = money2(lineTotals.reduce((s, t) => s + t, 0));
  const rate = applyGst ? gstRate : 0;

  if (!applyGst || rate === 0) {
    return {
      lineTotals, subtotal, applyGst, gstRate: rate, gstType: "NONE",
      cgstRate: 0, cgstAmount: 0, sgstRate: 0, sgstAmount: 0, igstRate: 0, igstAmount: 0,
      gstAmount: 0, grandTotal: subtotal, grandTotalInWords: amountInWords(subtotal),
    };
  }

  if (isHomeState(state)) {
    const half = money2((subtotal * (rate / 2)) / 100);
    // Derived from the two halves so CGST + SGST always equals GST Amount
    // exactly, even when rate/2 rounds.
    const gstAmount = money2(half * 2);
    const grandTotal = money2(subtotal + gstAmount);
    return {
      lineTotals, subtotal, applyGst: true, gstRate: rate, gstType: "CGST+SGST",
      cgstRate: rate / 2, cgstAmount: half, sgstRate: rate / 2, sgstAmount: half,
      igstRate: 0, igstAmount: 0,
      gstAmount, grandTotal, grandTotalInWords: amountInWords(grandTotal),
    };
  }

  const gstAmount = money2((subtotal * rate) / 100);
  const grandTotal = money2(subtotal + gstAmount);
  return {
    lineTotals, subtotal, applyGst: true, gstRate: rate, gstType: "IGST",
    cgstRate: 0, cgstAmount: 0, sgstRate: 0, sgstAmount: 0,
    igstRate: rate, igstAmount: gstAmount,
    gstAmount, grandTotal, grandTotalInWords: amountInWords(grandTotal),
  };
}
