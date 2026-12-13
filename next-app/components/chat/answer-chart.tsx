"use client";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { formatCompactInr, formatInr, formatNumber } from "@/lib/utils/format";
import { parseChartSpec, type ChartSpec, type ChartUnit } from "@/lib/charts/chart-spec";

// PermaBot analyst mode, 2026-12-13 — renders ONE validated chart spec
// inside a chat bubble, under the answer text.
//
// The spec reaching this component has already passed two independent
// gates (agent_core/llm/charts.py when the tool ran, and again in
// agent_core/llm/client.py before it was attached to the response). This
// component runs parseChartSpec() anyway as the third — see
// lib/charts/chart-spec.ts for why a renderer must never trust that the
// server checked. An invalid spec renders null, and the answer text
// still carries every figure.
//
// LAYOUT DECISIONS, and why:
//
// * SINGLE SERIES, so no legend and no categorical palette for bar/line
//   — the title names what the values are, which is the whole job a
//   legend would do for one series. The mark uses the app's own
//   --accent token, the same way components/charts/revenue-trend-chart.tsx
//   and every other chart in this app already does, so a chart in chat
//   looks like a chart on a page. Reading it as a CSS var also means it
//   follows the light/dark theme with no second palette to keep in step.
//
// * PIE is the one multi-series form, and it gets the validated
//   categorical palette below rather than the app's existing
//   CHART_CATEGORICAL. That existing sequence fails a colourblind-safety
//   check outright (measured: worst adjacent pair ΔE 3.6 for deuteranopia,
//   and a normal-vision floor of 12.6, i.e. two slices a full-colour
//   reader cannot reliably tell apart). The slices here are a validated
//   8-hue set that passes every check in both light and dark mode. It is
//   NOT applied to bar/line, so nothing already on screen elsewhere in the
//   app changes appearance.
//
// * HORIZONTAL BARS whenever the labels are real names rather than
//   periods. A customer or product ranking has labels like "BHARAT
//   PETROLEUM CORPORATION LTD.- Mumbai"; on a vertical axis inside a
//   ~320px chat bubble those collide into illegibility at any rotation.
//   Laid out horizontally the label has the full width of a row.
//
// * MOBILE FIRST. The container is responsive, the height grows with the
//   row count for a horizontal bar chart (a fixed height squeezes 10
//   bars into slivers), the axis uses lakh/crore-compact rupees and the
//   tooltip the exact figure — the same split the rest of the app uses.

// The pie slice hues live as --chat-chart-N tokens in app/globals.css
// (see that file's own comment for the validation results and for why
// they are tokens rather than hex here: this app themes via a `.dark`
// CLASS, while Tailwind v4's `dark:` variant keys off the OS preference,
// so a `dark:[fill:...]` utility would follow the wrong signal).
// Validated 2026-12-13 against the dataviz six-checks validator in both
// modes — lightness band, chroma floor, CVD separation (worst adjacent
// ΔE 9.1 protan light / 8.4 protan dark) and the normal-vision floor all
// PASS. Light mode returns one WARN: three hues fall below 3:1 against
// the chart surface, which obliges visible labels rather than colour
// alone. The legend and the per-slice percentage label below are that
// relief, and the answer's own table is the table view.
const PIE_SLOTS = 8;

// Labels longer than this read as names, not periods ("2026-04" is 7,
// "Nov 2026" is 8, a real customer name is far longer).
const NAME_LABEL_CHARS = 12;

function formatValue(value: number, unit: ChartUnit): string {
  switch (unit) {
    case "rupees":
      return formatInr(value);
    case "percent":
      return `${formatNumber(Number(value.toFixed(2)))}%`;
    case "days":
      return `${formatNumber(value)} days`;
    case "quantity":
    case "count":
    default:
      return formatNumber(value);
  }
}

function formatAxisValue(value: number, unit: ChartUnit): string {
  // Rupees get the lakh/crore-compact form on the axis so the tick labels
  // fit; every other unit is already short.
  return unit === "rupees" ? formatCompactInr(value) : formatValue(value, unit);
}

/** Enough of a long name to identify it, with the tooltip carrying the rest. */
function truncateLabel(label: string, max: number): string {
  return label.length <= max ? label : `${label.slice(0, max - 1)}…`;
}

const AXIS_TICK = { fontSize: 11, fill: "var(--muted-foreground)" } as const;
const TOOLTIP_STYLE = {
  background: "var(--popover, var(--card))",
  border: "1px solid var(--border)",
  borderRadius: 8,
  color: "var(--foreground)",
  fontSize: 12,
} as const;

function ChartFrame({ spec, children }: { spec: ChartSpec; children: React.ReactElement }) {
  return (
    <figure className="my-2 rounded-lg border border-border bg-card/40 p-2.5">
      <figcaption className="mb-1.5 px-0.5 text-xs font-semibold text-foreground">{spec.title}</figcaption>
      {children}
      {spec.source ? (
        <p className="mt-1.5 px-0.5 text-[10px] leading-snug text-muted-foreground">{spec.source}</p>
      ) : null}
    </figure>
  );
}

export function AnswerChart({ spec: candidate }: { spec: unknown }) {
  const spec = parseChartSpec(candidate);
  if (!spec) return null;

  const seriesName = spec.series_label ?? "Value";
  // True when the values cross zero — see the ReferenceLine below.
  const diverging = spec.values.some((value) => value < 0);
  const data = spec.labels.map((label, i) => ({ label, value: spec.values[i] }));
  const tooltipFormatter = (value: unknown) => [formatValue(Number(value ?? 0), spec.unit), seriesName] as [string, string];

  if (spec.chart_type === "pie") {
    const total = spec.values.reduce((sum, value) => sum + value, 0);
    return (
      <ChartFrame spec={spec}>
        <ResponsiveContainer width="100%" height={240}>
          <PieChart>
            <Pie
              data={data}
              dataKey="value"
              nameKey="label"
              innerRadius={44}
              outerRadius={78}
              // A 2px surface-coloured gap between adjacent slices, so two
              // similar hues never touch — the secondary encoding the
              // light-mode contrast WARN obliges, alongside the legend.
              paddingAngle={1}
              stroke="var(--card)"
              strokeWidth={2}
              label={({ value }: { value?: number }) =>
                total > 0 ? `${(((value ?? 0) / total) * 100).toFixed(0)}%` : ""
              }
              labelLine={false}
            >
              {data.map((_, i) => (
                <Cell key={i} fill={`var(--chat-chart-${(i % PIE_SLOTS) + 1})`} />
              ))}
            </Pie>
            <Legend
              verticalAlign="bottom"
              iconSize={8}
              formatter={(value) => (
                <span className="text-[11px] text-muted-foreground">{truncateLabel(String(value), 22)}</span>
              )}
            />
            <Tooltip formatter={tooltipFormatter} contentStyle={TOOLTIP_STYLE} />
          </PieChart>
        </ResponsiveContainer>
      </ChartFrame>
    );
  }

  if (spec.chart_type === "line") {
    return (
      <ChartFrame spec={spec}>
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={data} margin={{ top: 6, right: 10, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
            <XAxis dataKey="label" tick={AXIS_TICK} axisLine={{ stroke: "var(--border)" }} tickLine={false} interval="preserveStartEnd" minTickGap={16} />
            <YAxis tickFormatter={(v) => formatAxisValue(Number(v), spec.unit)} tick={AXIS_TICK} axisLine={false} tickLine={false} width={56} />
            <Tooltip formatter={tooltipFormatter} contentStyle={TOOLTIP_STYLE} />
            <Line
              type="monotone"
              dataKey="value"
              name={seriesName}
              stroke="var(--accent)"
              strokeWidth={2}
              // >= 8px markers, per the mark spec — and a surface-coloured
              // ring so a marker sitting on the grid line stays readable.
              dot={{ r: 4, fill: "var(--accent)", stroke: "var(--card)", strokeWidth: 2 }}
              activeDot={{ r: 5 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
    );
  }

  // bar — horizontal whenever the labels are names rather than periods.
  const horizontal = spec.labels.some((label) => label.length > NAME_LABEL_CHARS);
  if (horizontal) {
    // 26px a row keeps a 10-row ranking readable instead of squeezing it
    // into a fixed height; floored so a 2-row chart is not a sliver.
    const height = Math.max(120, data.length * 26 + 24);
    return (
      <ChartFrame spec={spec}>
        <ResponsiveContainer width="100%" height={height}>
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 12, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
            <XAxis type="number" tickFormatter={(v) => formatAxisValue(Number(v), spec.unit)} tick={AXIS_TICK} axisLine={false} tickLine={false} />
            <YAxis
              type="category"
              dataKey="label"
              tick={AXIS_TICK}
              axisLine={false}
              tickLine={false}
              width={104}
              tickFormatter={(value: string) => truncateLabel(value, 16)}
            />
            <Tooltip formatter={tooltipFormatter} contentStyle={TOOLTIP_STYLE} cursor={{ fill: "var(--accent-soft)" }} />
            {/* The zero line, only when the data actually crosses it.
                The commonest chart analysis mode draws is "change by
                contributor", where some bars are negative — without an
                explicit baseline a reader cannot see which side of zero
                a short bar is on. Omitted for an all-positive ranking,
                where the axis itself already is the baseline. */}
            {diverging && <ReferenceLine x={0} stroke="var(--border-strong, var(--border))" strokeWidth={1} />}
            {/* 4px rounded data-end, square against the baseline — and
                mirrored for a negative bar, whose data-end is on the
                LEFT of zero rather than the right. */}
            <Bar dataKey="value" name={seriesName} fill="var(--accent)" maxBarSize={18}
              // recharts types `value` as number | [number, number]
              // (a stacked/range bar can carry a pair). This chart is
              // always single-series, so the pair form never occurs —
              // but it is narrowed rather than asserted away.
              shape={(props: { x?: number; y?: number; width?: number; height?: number; value?: number | [number, number] }) => {
                const { x = 0, y = 0, width = 0, height = 0 } = props;
                const raw = props.value;
                const value = Array.isArray(raw) ? raw[1] : (raw ?? 0);
                const r = Math.min(4, Math.abs(width));
                const d = value < 0
                  ? `M${x + width},${y} h${-(width - r)} a${r},${r} 0 0 0 ${-r},${r} v${height - 2 * r} a${r},${r} 0 0 0 ${r},${r} h${width - r} z`
                  : `M${x},${y} h${width - r} a${r},${r} 0 0 1 ${r},${r} v${height - 2 * r} a${r},${r} 0 0 1 ${-r},${r} h${-(width - r)} z`;
                return <path d={d} fill="var(--accent)" />;
              }}
            />
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
    );
  }

  return (
    <ChartFrame spec={spec}>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} margin={{ top: 6, right: 10, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
          <XAxis dataKey="label" tick={AXIS_TICK} axisLine={{ stroke: "var(--border)" }} tickLine={false} interval="preserveStartEnd" minTickGap={8} />
          <YAxis tickFormatter={(v) => formatAxisValue(Number(v), spec.unit)} tick={AXIS_TICK} axisLine={false} tickLine={false} width={56} />
          <Tooltip formatter={tooltipFormatter} contentStyle={TOOLTIP_STYLE} cursor={{ fill: "var(--accent-soft)" }} />
          {diverging && <ReferenceLine y={0} stroke="var(--border-strong, var(--border))" strokeWidth={1} />}
          <Bar dataKey="value" name={seriesName} fill="var(--accent)" radius={[4, 4, 0, 0]} maxBarSize={32} />
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

/** Every valid chart on one turn, in order. Renders nothing when there are none. */
export function AnswerCharts({ charts }: { charts: unknown }) {
  if (!Array.isArray(charts) || charts.length === 0) return null;
  return (
    <>
      {charts.map((spec, i) => (
        <AnswerChart key={i} spec={spec} />
      ))}
    </>
  );
}
