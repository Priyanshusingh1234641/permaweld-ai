"use client";
import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, Printer } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { MetricCard } from "@/components/dashboard/metric-card";
import { exportRowsToExcel } from "@/lib/utils/excel-export";
import { formatCompactInr, formatInr, formatNumber } from "@/lib/utils/format";
import {
  useContributionContracts,
  useContributionCurrency,
  useContributionPeriods,
  useContributionProducts,
  useContributionShipments,
  useContributionSummary,
} from "@/hooks/use-contribution";
import { costMethodShort, isFromTallyAverageCost } from "@/types/contribution";
import type { ContributionProduct, ContributionShipment } from "@/types/contribution";
import { CoverageBanner, MissingSheetNotice, NoCostCell } from "./coverage-banner";

// Contribution — the MD's brief, 2026-12-14. md-only.
//
// WORDING. The brief says the staff are not very experienced and to keep
// it simple, so this page says "what it cost us" rather than "COGS",
// "earns" rather than "contributes", and spells out what a missing figure
// means instead of leaving a blank cell. Every number is Indian-grouped
// through the app's existing formatInr/formatCompactInr.
//
// COVERAGE IS ON EVERY TAB. See coverage-banner.tsx for why that is not
// negotiable.
//
// PDF. There is no PDF library in this app and no contribution PDF route
// on the backend, so "Save as PDF" is the browser's own print dialog
// against a print stylesheet. That prints exactly what the MD is looking
// at, needs no new dependency, and cannot drift from the screen.

function pctText(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : `${value.toFixed(1)}%`;
}

function MethodBadge({
  method,
  isEstimate,
  costAsOfNote,
}: {
  method: string;
  isEstimate?: boolean;
  /** `coverage.cost_as_of_note` — the backend's exact wording. */
  costAsOfNote?: string;
}) {
  const tone =
    method === "not_available"
      ? "warning"
      : method === "landed_cost_template"
        ? "success"
        : "secondary";
  // TWO different reasons a row can be an estimate, and they are not the
  // same thing:
  //   - fromTallyAvg: the cost is Tally's own stock valuation rate, not
  //     an invoice, and excludes customs duty. The date it was read is
  //     part of the label, because the rate moves with each stock sync.
  //   - isEstimate: a landed-cost figure that is exact for the SHIPMENT
  //     but had its duty/freight split across items by value.
  // A row can be either, so both markers can appear.
  const fromTallyAvg = isFromTallyAverageCost(method);
  return (
    <span className="inline-flex flex-wrap items-center gap-1">
      <Badge variant={tone as never} className="text-[10px] font-normal">
        {costMethodShort(method)}
      </Badge>
      {fromTallyAvg && (
        <Badge
          variant="warning"
          className="text-[10px] font-normal"
          title={costAsOfNote ?? "estimate — cost from Tally average cost"}
        >
          estimate
        </Badge>
      )}
      {isEstimate && (
        <Badge variant="warning" className="text-[10px] font-normal" title="Shipment charges were split across items by value">
          estimate
        </Badge>
      )}
    </span>
  );
}

function PeriodBar({
  label,
  options,
  onPick,
  onExport,
  exportDisabled,
}: {
  label: string;
  options: { label: string; start: string; end: string }[];
  onPick: (start?: string, end?: string) => void;
  onExport: () => void;
  exportDisabled: boolean;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 print:hidden">
      <div className="flex items-center gap-2">
        <label htmlFor="contribution-period" className="text-sm text-muted-foreground">
          Period
        </label>
        <select
          id="contribution-period"
          aria-label="Period"
          className="h-9 rounded-[var(--radius-control)] border border-border bg-background px-3 text-sm"
          value={label}
          onChange={(e) => {
            const picked = options.find((o) => o.label === e.target.value);
            // The first option IS the last full quarter, so picking it
            // clears the explicit period and falls back to the default.
            onPick(picked?.start, picked?.end);
          }}
        >
          {options.map((o) => (
            <option key={o.label} value={o.label}>
              {o.label}
            </option>
          ))}
        </select>
        <span className="text-xs text-muted-foreground">Only completed quarters — a part quarter is not comparable.</span>
      </div>
      <div className="flex items-center gap-2">
        <Button variant="outline" size="sm" onClick={onExport} disabled={exportDisabled}>
          <Download className="mr-1 h-3.5 w-3.5" aria-hidden />
          Excel
        </Button>
        <Button variant="outline" size="sm" onClick={() => window.print()}>
          <Printer className="mr-1 h-3.5 w-3.5" aria-hidden />
          Save as PDF
        </Button>
      </div>
    </div>
  );
}

// --------------------------------------------------------------- tabs
function SummaryTab({ start, end }: { start?: string; end?: string }) {
  const { data, isLoading, isError, refetch } = useContributionSummary(start, end);
  if (isLoading) return <TabSkeleton />;
  if (isError || !data) return <ErrorState description="Could not load the contribution summary." onRetry={() => refetch()} />;

  const t = data.totals;
  const groups = data.by_group.filter((g) => g.costed_sales > 0);

  return (
    <div className="space-y-5">
      <CoverageBanner coverage={data.coverage} />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="What we earned" value={formatCompactInr(t.contribution ?? 0)} hint="Sales minus what the goods cost us" />
        <MetricCard label="Margin" value={pctText(t.contribution_pct_of_costed_sales)} hint="On the sales we could cost" />
        <MetricCard label="Sales we could cost" value={formatCompactInr(t.sales_costed ?? 0)} hint={`${t.products_costed} products`} />
        <MetricCard label="What the goods cost" value={formatCompactInr(t.cost_of_goods_sold ?? 0)} hint="Bought-in cost of what we sold" />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Earnings by product family</CardTitle>
          <CardDescription>
            Bars show only the part of each family we could cost — not the family&apos;s whole sales.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {groups.length === 0 ? (
            <p className="text-sm text-muted-foreground">No product family in this period has a cost yet.</p>
          ) : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={groups} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="product_group" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => formatCompactInr(Number(v))} tick={{ fontSize: 11 }} width={78} />
                <Tooltip
                  formatter={(v, name) => [
                    formatInr(Number(v ?? 0)),
                    name === "contribution" ? "Earned" : "Sales we could cost",
                  ]}
                />
                <Bar dataKey="costed_sales" fill="var(--muted)" radius={[3, 3, 0, 0]} />
                <Bar dataKey="contribution" fill="var(--accent)" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ProductMiniTable title="Earns us the most" rows={data.top_contributors} />
        <ProductMiniTable title="Earns us the least" rows={data.lowest_contributors} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>The two files we still need</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          <SheetLine name="landed_costs.xlsx" status={data.inputs.landed_costs} />
          <SheetLine name="contracts.xlsx" status={data.inputs.contracts} />
        </CardContent>
      </Card>
    </div>
  );
}

function SheetLine({ name, status }: { name: string; status: { available: boolean; reason: string; rows: number } }) {
  return (
    <p className="flex flex-wrap items-center gap-2">
      <span className="font-mono text-xs">{name}</span>
      {status.available ? (
        <Badge variant="success" className="text-[10px]">filled — {status.rows} row(s)</Badge>
      ) : (
        <Badge variant="warning" className="text-[10px]">not filled in</Badge>
      )}
      {!status.available && <span className="text-xs text-muted-foreground">{status.reason}</span>}
    </p>
  );
}

function ProductMiniTable({ title, rows }: { title: string; rows: ContributionProduct[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nothing costed in this period.</p>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="py-1 pr-2 font-medium">Product</th>
                <th className="py-1 pr-2 text-right font-medium">Earned</th>
                <th className="py-1 text-right font-medium">Margin</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.product_name} className="border-b border-border/50">
                  <td className="py-1.5 pr-2">{r.product_name}</td>
                  <td className="py-1.5 pr-2 text-right whitespace-nowrap">{formatCompactInr(r.contribution ?? 0)}</td>
                  <td className="py-1.5 text-right whitespace-nowrap">{pctText(r.contribution_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  );
}

function ProductsTab({ start, end, onRows }: { start?: string; end?: string; onRows: (r: Record<string, unknown>[]) => void }) {
  const { data, isLoading, isError, refetch } = useContributionProducts(start, end);
  const [query, setQuery] = React.useState("");

  const filtered = React.useMemo(() => {
    const rows = data?.products ?? [];
    const needle = query.trim().toLowerCase();
    if (!needle) return rows;
    return rows.filter(
      (r) => r.product_name.toLowerCase().includes(needle) || (r.product_group ?? "").toLowerCase().includes(needle),
    );
  }, [data, query]);

  const costAsOfNote = data?.coverage?.cost_as_of_note ?? "";

  React.useEffect(() => {
    onRows(
      filtered.map((r) => ({
        product: r.product_name,
        family: r.product_group,
        qty_sold: r.qty_sold ?? "",
        sales: r.sales_value ?? "",
        cost_of_goods: r.cost_of_goods_sold ?? "no cost available",
        earned: r.contribution ?? "no cost available",
        margin_pct: r.contribution_pct ?? "",
        cost_per_unit: r.cost_per_unit ?? "",
        how_we_costed_it: costMethodShort(r.cost_method),
        is_estimate: r.is_estimate || isFromTallyAverageCost(r.cost_method) ? "yes" : "no",
        // The exported file leaves this screen, so the label has to
        // travel with it — a spreadsheet of margins with no cost basis
        // on it is exactly the thing that gets quoted as fact.
        estimate_basis: isFromTallyAverageCost(r.cost_method) ? costAsOfNote : "",
      })),
    );
  }, [filtered, onRows, costAsOfNote]);

  if (isLoading) return <TabSkeleton />;
  if (isError || !data) return <ErrorState description="Could not load products." onRetry={() => refetch()} />;

  return (
    <div className="space-y-4">
      <CoverageBanner coverage={data.coverage} />
      <Input
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search a product or family, e.g. OMEGA"
        aria-label="Search products"
        className="max-w-sm print:hidden"
      />
      <Card>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full min-w-[860px] text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="px-3 py-2 font-medium">Product</th>
                <th className="px-3 py-2 font-medium">Family</th>
                <th className="px-3 py-2 text-right font-medium">Sold</th>
                <th className="px-3 py-2 text-right font-medium">Sales</th>
                <th className="px-3 py-2 text-right font-medium">Cost us</th>
                <th className="px-3 py-2 text-right font-medium">Earned</th>
                <th className="px-3 py-2 text-right font-medium">Margin</th>
                <th className="px-3 py-2 font-medium">How we costed it</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr key={r.product_name} className="border-b border-border/50">
                  <td className="px-3 py-2">{r.product_name}</td>
                  <td className="px-3 py-2 text-muted-foreground">{r.product_group}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatNumber(r.qty_sold ?? 0)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatInr(r.sales_value ?? 0)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    {r.cost_of_goods_sold === null ? <NoCostCell reason={r.source_note} /> : formatInr(r.cost_of_goods_sold)}
                  </td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    {r.contribution === null ? <NoCostCell reason={r.source_note} /> : formatInr(r.contribution)}
                  </td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{pctText(r.contribution_pct)}</td>
                  <td className="px-3 py-2">
                    <MethodBadge
                      method={r.cost_method}
                      isEstimate={r.is_estimate}
                      costAsOfNote={data.coverage.cost_as_of_note}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {filtered.length === 0 && <p className="p-4 text-sm text-muted-foreground">No product matches that search.</p>}
        </CardContent>
      </Card>
    </div>
  );
}

function ShipmentsTab({ start, end, onRows }: { start?: string; end?: string; onRows: (r: Record<string, unknown>[]) => void }) {
  const { data, isLoading, isError, refetch } = useContributionShipments(start, end);

  React.useEffect(() => {
    onRows(
      (data?.shipments ?? []).map((s: ContributionShipment) => ({
        order_no: s.order_no ?? "not stated",
        date: s.shipment_date,
        supplier: s.supplier_name,
        usd: s.usd_amount ?? "",
        rate: s.exchange_rate ?? "not stated",
        invoice_inr: s.invoice_inr ?? "",
        customs_duty: s.customs_duty ?? "",
        clearing: s.clearing_and_carriage ?? "",
        landed_cost: s.landed_cost ?? "",
        units_received: s.units_landed ?? "not provided",
        earned: s.contribution ?? "not available",
      })),
    );
  }, [data, onRows]);

  if (isLoading) return <TabSkeleton />;
  if (isError || !data) return <ErrorState description="Could not load shipments." onRetry={() => refetch()} />;

  const c = data.shipment_coverage;
  return (
    <div className="space-y-4">
      <CoverageBanner coverage={data.coverage} />
      <div className="rounded-[var(--radius-control)] border border-border bg-muted/40 px-4 py-3 text-xs text-muted-foreground">
        {data.caveat}
        {data.unmatched_clearing.amount > 0 && (
          <>
            {" "}A further {formatInr(data.unmatched_clearing.amount)} of clearing and freight (
            {data.unmatched_clearing.voucher_count} entries) names no order number, so it is not
            added to any shipment below.
          </>
        )}
      </div>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Shipments" value={String(c.shipments)} hint="All on record" />
        <MetricCard label="With a rate" value={`${c.with_exchange_rate} of ${c.shipments}`} hint="Rate written on the voucher" />
        <MetricCard label="Freight matched" value={`${c.with_clearing_matched} of ${c.shipments}`} hint="By order number" />
        <MetricCard label="With item details" value={`${c.with_stock_lines} of ${c.shipments}`} hint="Needs landed_costs.xlsx" />
      </div>
      <Card>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full min-w-[980px] text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="px-3 py-2 font-medium">Order</th>
                <th className="px-3 py-2 font-medium">Date</th>
                <th className="px-3 py-2 font-medium">Supplier</th>
                <th className="px-3 py-2 text-right font-medium">USD</th>
                <th className="px-3 py-2 text-right font-medium">Rate</th>
                <th className="px-3 py-2 text-right font-medium">Invoice</th>
                <th className="px-3 py-2 text-right font-medium">Duty</th>
                <th className="px-3 py-2 text-right font-medium">Freight/clearing</th>
                <th className="px-3 py-2 text-right font-medium">Total cost</th>
                <th className="px-3 py-2 text-right font-medium">Units</th>
              </tr>
            </thead>
            <tbody>
              {data.shipments.map((s) => (
                <tr key={`${s.voucher_no}-${s.shipment_date}`} className="border-b border-border/50">
                  <td className="px-3 py-2">{s.order_no ?? <span className="text-xs text-muted-foreground">not stated</span>}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{s.shipment_date}</td>
                  <td className="px-3 py-2">{s.supplier_name}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{s.usd_amount ? formatNumber(s.usd_amount) : "—"}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    {s.exchange_rate ?? <span className="text-xs text-muted-foreground">not stated</span>}
                  </td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatInr(s.invoice_inr ?? 0)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatInr(s.customs_duty ?? 0)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatInr(s.clearing_and_carriage ?? 0)}</td>
                  <td className="px-3 py-2 text-right font-medium whitespace-nowrap">{formatInr(s.landed_cost ?? 0)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    {s.units_landed === null ? (
                      <span className="text-xs text-muted-foreground">not provided</span>
                    ) : (
                      formatNumber(s.units_landed)
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

function CurrencyTab({ start, end, onRows }: { start?: string; end?: string; onRows: (r: Record<string, unknown>[]) => void }) {
  const [pending, setPending] = React.useState("5");
  const [applied, setApplied] = React.useState<number | undefined>(undefined);
  const { data, isLoading, isError, refetch } = useContributionCurrency(start, end, applied);

  React.useEffect(() => {
    onRows(
      (data?.rate_movement.shipments ?? []).map((s) => ({
        date: s.shipment_date,
        order_no: s.order_no ?? "not stated",
        supplier: s.supplier_name,
        usd: s.usd_amount ?? "",
        rate: s.exchange_rate ?? "",
        invoice_inr: s.invoice_inr ?? "",
      })),
    );
  }, [data, onRows]);

  if (isLoading) return <TabSkeleton />;
  if (isError || !data) return <ErrorState description="Could not load currency data." onRetry={() => refetch()} />;

  const m = data.rate_movement;
  if (!m.available) {
    return (
      <div className="space-y-4">
        <CoverageBanner coverage={data.coverage} />
        <MissingSheetNotice
          sheet="landed_costs.xlsx"
          reason={m.reason}
          unlocks="How the rupee has moved on our own import vouchers, and what a rate change would cost."
        />
      </div>
    );
  }

  const series = (m.shipments ?? []).map((s) => ({ date: s.shipment_date, rate: s.exchange_rate }));

  return (
    <div className="space-y-5">
      <CoverageBanner coverage={data.coverage} />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Rate then" value={String(m.first_rate ?? "—")} hint={m.first_shipment_date} />
        <MetricCard label="Rate now" value={String(m.last_rate ?? "—")} hint={`${m.last_shipment_date} — latest on a voucher`} />
        <MetricCard label="Rupee moved" value={pctText(m.rate_change_pct)} hint="Against the dollar" />
        <MetricCard
          label="Extra cost at today's rate"
          value={formatCompactInr(m.extra_inr_at_latest_rate ?? 0)}
          hint="Same dollars, repriced"
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>The rate we actually paid, shipment by shipment</CardTitle>
          <CardDescription>
            Read off our own import vouchers — never a market rate. {m.shipment_count} shipments state a rate; those that
            do not are left out rather than filled in.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={series} margin={{ top: 8, right: 12, bottom: 8, left: 8 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="date" tick={{ fontSize: 10 }} />
              <YAxis domain={["dataMin - 2", "dataMax + 2"]} tick={{ fontSize: 11 }} width={46} />
              <Tooltip formatter={(v) => [String(v ?? ""), "₹ per USD"]} />
              <Line type="monotone" dataKey="rate" stroke="var(--accent)" strokeWidth={2} dot={{ r: 2 }} />
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What we actually paid</CardTitle>
        </CardHeader>
        <CardContent className="space-y-1 text-sm">
          <p>
            Tally booked <strong>{formatInr(m.invoice_inr_actually_booked ?? 0)}</strong> for{" "}
            <strong>USD {formatNumber(m.total_usd ?? 0)}</strong> across {m.shipment_count} shipments.
          </p>
          <p>
            The same dollars at today&apos;s recorded rate would cost{" "}
            <strong>{formatInr(m.cost_if_all_at_last_rate ?? 0)}</strong>.
          </p>
          <p className="text-xs text-muted-foreground">{m.basis}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>What if the rupee moves?</CardTitle>
          <CardDescription>You choose the move. This is arithmetic on your figure — never a prediction.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-end gap-2 print:hidden">
            <div>
              <label htmlFor="whatif" className="mb-1 block text-xs text-muted-foreground">
                Dollar moves by (%)
              </label>
              <Input
                id="whatif"
                aria-label="Dollar moves by percent"
                value={pending}
                onChange={(e) => setPending(e.target.value)}
                className="w-28"
                inputMode="decimal"
              />
            </div>
            <Button
              size="sm"
              onClick={() => {
                const n = Number(pending);
                // Out-of-range is refused rather than clamped: silently
                // changing the number the MD typed would make the answer
                // belong to a question he did not ask.
                if (Number.isFinite(n) && Math.abs(n) <= 50) setApplied(n);
              }}
            >
              Show me
            </Button>
            <span className="text-xs text-muted-foreground">Up to ±50%.</span>
          </div>
          {data.what_if?.available ? (
            <div className="space-y-2 text-sm">
              <p>
                At <strong>{data.what_if.hypothetical_rate}</strong> per dollar ({data.what_if.move_pct}% from{" "}
                {data.what_if.reference_rate}), the goods we sold this period would have cost{" "}
                <strong>{formatInr(data.what_if.stock_cost_change ?? 0)}</strong> more.
              </p>
              {data.what_if.contract_contribution_change !== null &&
                data.what_if.contract_contribution_change !== undefined && (
                  <p>
                    Fixed-price contracts would earn{" "}
                    <strong>{formatInr(Math.abs(data.what_if.contract_contribution_change))}</strong> less, because the
                    price cannot be changed.
                  </p>
                )}
              <p className="text-xs text-muted-foreground">{data.what_if.basis}</p>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">
              Enter a percentage and press “Show me”.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function ContractsTab({ start, end, onRows }: { start?: string; end?: string; onRows: (r: Record<string, unknown>[]) => void }) {
  const { data, isLoading, isError, refetch } = useContributionContracts(start, end);

  React.useEffect(() => {
    onRows(
      (data?.contracts ?? []).map((c) => ({
        customer: c.customer_name,
        product: c.product_name,
        contract_rate: c.contract_rate ?? "",
        costs_now: c.cost_per_unit_now ?? "no cost available",
        margin_per_unit: c.margin_per_unit ?? "",
        margin_pct: c.margin_pct ?? "",
        months_left: c.months_remaining ?? "",
        can_raise_price: c.price_revision_allowed === null ? "not stated" : c.price_revision_allowed ? "yes" : "no",
      })),
    );
  }, [data, onRows]);

  if (isLoading) return <TabSkeleton />;
  if (isError || !data) return <ErrorState description="Could not load contracts." onRetry={() => refetch()} />;

  if (!data.available) {
    return (
      <div className="space-y-4">
        <CoverageBanner coverage={data.coverage} />
        <MissingSheetNotice
          sheet="contracts.xlsx"
          reason={data.reason}
          unlocks="Each contract customer's margin today against the rate you agreed, which contracts are now losing money, and how many months are left on each."
        />
      </div>
    );
  }

  const s = data.summary;
  return (
    <div className="space-y-4">
      <CoverageBanner coverage={data.coverage} />
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <MetricCard label="Contracts" value={String(s.contracts_total ?? 0)} hint={`as at ${data.as_of ?? ""}`} />
        <MetricCard label="Losing money" value={String(s.loss_making ?? 0)} hint="Selling below today's cost" />
        <MetricCard label="Thin margin" value={String(s.low_margin_under_10pct ?? 0)} hint="Under 10%" />
        <MetricCard label="Price locked" value={String(s.locked_no_revision ?? 0)} hint="Cannot be raised yet" />
      </div>
      <Card>
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full min-w-[880px] text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="px-3 py-2 font-medium">Customer</th>
                <th className="px-3 py-2 font-medium">Product</th>
                <th className="px-3 py-2 text-right font-medium">Agreed rate</th>
                <th className="px-3 py-2 text-right font-medium">Costs us now</th>
                <th className="px-3 py-2 text-right font-medium">Margin</th>
                <th className="px-3 py-2 text-right font-medium">Months left</th>
                <th className="px-3 py-2 font-medium">Can we raise it?</th>
              </tr>
            </thead>
            <tbody>
              {data.contracts.map((c) => (
                <tr key={`${c.customer_name}-${c.product_name}`} className="border-b border-border/50">
                  <td className="px-3 py-2">{c.customer_name}</td>
                  <td className="px-3 py-2">{c.product_name}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">{formatInr(c.contract_rate ?? 0)}</td>
                  <td className="px-3 py-2 text-right whitespace-nowrap">
                    {c.cost_per_unit_now === null ? <NoCostCell /> : formatInr(c.cost_per_unit_now)}
                  </td>
                  <td
                    className={`px-3 py-2 text-right whitespace-nowrap ${c.is_loss_making ? "font-medium text-danger" : ""}`}
                  >
                    {pctText(c.margin_pct)}
                  </td>
                  <td className="px-3 py-2 text-right">{c.months_remaining ?? "—"}</td>
                  <td className="px-3 py-2">
                    {c.price_revision_allowed === null ? "not stated" : c.price_revision_allowed ? "yes" : "no"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

function TabSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <CardSkeleton key={i} variant="shimmer" />
      ))}
    </div>
  );
}

export function ContributionContent() {
  usePageHeader("Contribution", "What each product, shipment and contract actually earns");
  const periods = useContributionPeriods();
  const [period, setPeriod] = React.useState<{ start?: string; end?: string; label?: string }>({});
  const [tab, setTab] = React.useState("summary");
  // Each tab hands up the rows it is currently showing, so Excel exports
  // exactly what is on screen (the filtered, sorted view) rather than the
  // whole store — same rule excel-export.ts already documents.
  const [rows, setRows] = React.useState<Record<string, unknown>[]>([]);

  // Memoised: `periods.data?.options ?? []` creates a NEW array every
  // render, which would make onPick's useCallback dependency change on
  // every render and defeat the memo entirely.
  const options = React.useMemo(() => periods.data?.options ?? [], [periods.data]);
  const label = period.label ?? periods.data?.default.label ?? "";

  const onPick = React.useCallback(
    (start?: string, end?: string) => {
      const picked = options.find((o) => o.start === start);
      setPeriod({ start, end, label: picked?.label });
    },
    [options],
  );

  const handleExport = React.useCallback(() => {
    if (!rows.length) return;
    const columns = Object.keys(rows[0]).map((key) => ({ key, label: key.replace(/_/g, " ") }));
    exportRowsToExcel(rows, columns, `contribution_${tab}_${label.replace(/\s+/g, "_")}`);
  }, [rows, tab, label]);

  return (
    <div className="ai-workspace space-y-5">
      <PeriodBar
        label={label}
        options={options}
        onPick={onPick}
        onExport={handleExport}
        exportDisabled={rows.length === 0}
      />
      <Tabs
        value={tab}
        onValueChange={(v) => {
          setTab(v);
          // Clear the carried rows so Excel can never export the previous
          // tab's data under this tab's filename.
          setRows([]);
        }}
      >
        <TabsList>
          <TabsTrigger value="summary">Quarter Summary</TabsTrigger>
          <TabsTrigger value="products">Products</TabsTrigger>
          <TabsTrigger value="shipments">Shipments</TabsTrigger>
          <TabsTrigger value="currency">Currency Effect</TabsTrigger>
          <TabsTrigger value="contracts">Contracts</TabsTrigger>
        </TabsList>
        <TabsContent value="summary" className="mt-4">
          <SummaryTab start={period.start} end={period.end} />
        </TabsContent>
        <TabsContent value="products" className="mt-4">
          <ProductsTab start={period.start} end={period.end} onRows={setRows} />
        </TabsContent>
        <TabsContent value="shipments" className="mt-4">
          <ShipmentsTab start={period.start} end={period.end} onRows={setRows} />
        </TabsContent>
        <TabsContent value="currency" className="mt-4">
          <CurrencyTab start={period.start} end={period.end} onRows={setRows} />
        </TabsContent>
        <TabsContent value="contracts" className="mt-4">
          <ContractsTab start={period.start} end={period.end} onRows={setRows} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
