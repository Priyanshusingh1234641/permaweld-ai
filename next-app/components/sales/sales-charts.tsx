"use client";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { MetricCard } from "@/components/dashboard/metric-card";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCompactInr, formatNumber } from "@/lib/utils/format";
import { categoricalColor } from "@/lib/utils/chart-colors";
import type { SalesOverview } from "@/types/sales";

// Port of web/src/pages/Sales.tsx's chart grid — same 4 charts (Monthly
// trend, Top Clients, Product Mix, Quarterly), same data shape.
//
// Visual acceptance audit — the Area/Bar fills here were still the
// hardcoded CHART_PRIMARY/CHART_SECONDARY hex constants, missed by the
// Sales page's own UI-match batch (batch 2): that batch's hardcoded-
// color check predated the CHART_PRIMARY pattern being discovered
// (first found on P&L, batch 4) and didn't grep for it. Found via live
// screenshot comparison against the reference's indigo accent — fixed
// to var(--accent)/var(--primary), same pattern as every other chart
// in the app. categoricalColor's Product Mix pie palette is untouched,
// same out-of-scope rationale as every other multi-category chart.
export function SalesCharts({ data }: { data: SalesOverview }) {
  return (
    <>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Total Revenue" value={formatCompactInr(data.total_revenue)} tone="success" />
        <MetricCard label="Total Clients" value={formatNumber(data.total_clients)} />
        <MetricCard label="Transactions" value={formatNumber(data.total_transactions)} tone="warning" />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Monthly Revenue Trend</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={data.monthly}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Area type="monotone" dataKey="revenue" stroke="var(--primary)" fill="var(--accent)" fillOpacity={0.4} />
              </AreaChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Top Clients</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.top_clients} layout="vertical" margin={{ left: 60 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <YAxis type="category" dataKey="client" tick={{ fontSize: 10 }} width={100} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="revenue" fill="var(--accent)" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Product Mix</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <PieChart>
                <Pie data={data.product_mix} dataKey="revenue" nameKey="product" innerRadius={50} outerRadius={90}>
                  {data.product_mix.map((_, i) => (
                    <Cell key={i} fill={categoricalColor(i)} />
                  ))}
                </Pie>
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Quarterly Revenue</CardTitle>
          </CardHeader>
          <CardContent>
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={data.quarterly}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="quarter" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => formatCompactInr(Number(v))} />
                <Tooltip formatter={(v) => formatCompactInr(Number(v ?? 0))} />
                <Bar dataKey="revenue" fill="var(--accent)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>
    </>
  );
}
