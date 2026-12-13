// PermaBot analyst mode, 2026-12-13 — the FRONTEND's own independent
// re-validation of a chart spec, mirroring agent_core/llm/charts.py's
// validate_chart_spec() exactly.
//
// This is the third of three gates, and it exists for the same reason
// lib/actions/action-registry.ts exists alongside agent_core/llm/
// actions.py: a spec arrives over the network as JSON, and the component
// that renders it must never assume the server already checked. The
// limits here are deliberately the SAME numbers as the Python side
// (MAX_POINTS, MAX_PIE_POINTS, the type and unit sets) — a test on each
// side pins them, so a change to one that is not mirrored fails loudly
// rather than silently letting one gate through while the other refuses.
//
// A spec that fails here renders NOTHING. The answer text always carries
// the same figures in words or a table (the model is required to state
// them there — see system_prompt.py's CHART_NOTE), so a dropped chart
// loses a nicety, never information.

export const CHART_TYPES = ["bar", "line", "pie"] as const;
export type ChartType = (typeof CHART_TYPES)[number];

export const CHART_UNITS = ["rupees", "quantity", "count", "percent", "days"] as const;
export type ChartUnit = (typeof CHART_UNITS)[number];

// Must stay equal to agent_core/llm/charts.py's MAX_POINTS / MAX_PIE_POINTS.
export const MAX_POINTS = 24;
export const MAX_PIE_POINTS = 8;
const MAX_TITLE_CHARS = 120;
const MAX_LABEL_CHARS = 60;
const MAX_SOURCE_CHARS = 200;

export interface ChartSpec {
  chart_type: ChartType;
  title: string;
  unit: ChartUnit;
  labels: string[];
  values: number[];
  series_label?: string;
  source?: string;
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function isBoundedString(value: unknown, max: number): value is string {
  return typeof value === "string" && value.trim().length > 0 && value.length <= max;
}

/**
 * Returns the spec when it is valid, or null. Never throws, never
 * repairs: a malformed spec is dropped, because "render something
 * approximate" is the one behaviour a chart of real business figures
 * must not have.
 */
export function parseChartSpec(candidate: unknown): ChartSpec | null {
  if (!candidate || typeof candidate !== "object") return null;
  const spec = candidate as Record<string, unknown>;

  if (!CHART_TYPES.includes(spec.chart_type as ChartType)) return null;
  if (!CHART_UNITS.includes(spec.unit as ChartUnit)) return null;
  if (!isBoundedString(spec.title, MAX_TITLE_CHARS)) return null;

  const { labels, values } = spec;
  if (!Array.isArray(labels) || !Array.isArray(values)) return null;
  if (labels.length === 0 || labels.length !== values.length) return null;

  const chartType = spec.chart_type as ChartType;
  const limit = chartType === "pie" ? MAX_PIE_POINTS : MAX_POINTS;
  if (labels.length > limit) return null;

  if (!labels.every((label) => isBoundedString(label, MAX_LABEL_CHARS))) return null;
  if (!values.every(isFiniteNumber)) return null;

  // Same two pie-geometry rules as the Python side: a negative slice has
  // no meaning, and a zero-summing pie renders as an empty circle.
  if (chartType === "pie") {
    if ((values as number[]).some((value) => value < 0)) return null;
    if ((values as number[]).reduce((sum, value) => sum + value, 0) <= 0) return null;
  }

  const parsed: ChartSpec = {
    chart_type: chartType,
    title: (spec.title as string).trim(),
    unit: spec.unit as ChartUnit,
    labels: (labels as string[]).map((label) => label.trim()),
    values: values as number[],
  };
  if (isBoundedString(spec.series_label, MAX_LABEL_CHARS)) parsed.series_label = (spec.series_label as string).trim();
  if (isBoundedString(spec.source, MAX_SOURCE_CHARS)) parsed.source = (spec.source as string).trim();
  return parsed;
}

/** Drops every invalid spec from a response's `charts` array. */
export function parseChartSpecs(candidates: unknown): ChartSpec[] {
  if (!Array.isArray(candidates)) return [];
  return candidates.map(parseChartSpec).filter((spec): spec is ChartSpec => spec !== null);
}
