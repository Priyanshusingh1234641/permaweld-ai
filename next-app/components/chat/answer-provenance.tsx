// PermaBot upgrade Phase 1, 2026-12-14 — the "source + data up to <date>"
// line under every answer.
//
// Rendered as its own element rather than as words inside the answer text
// on purpose: the block is computed in code from the real tool payloads
// (agent_core/llm/provenance.py), so showing it here means the guarantee
// does not depend on the model remembering to write the sentence. The
// system prompt still asks for a "How calculated" line in the answer
// body — that one explains the METHOD; this one states the SOURCE and
// how current it is, and it is always present when the turn read data.
//
// Mounted in <AnswerBody>, which is the single renderer both the text
// panel and the voice dock already share, so one mount covers every
// place a PermaBot answer appears.
import type { AnswerProvenance } from "@/types/ai-chat";

// "2026-11-25" -> "25 Nov 2026". Parsed by splitting the ISO string
// rather than with new Date(): a bare "YYYY-MM-DD" is parsed as UTC
// midnight, which renders as the PREVIOUS day for any viewer behind UTC.
// The backend guarantees ISO (it refuses anything else), so an
// unparseable value here means something upstream changed and the raw
// string is shown rather than a wrong date.
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function formatAsOfDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return iso;
  const [, year, month, day] = match;
  const monthName = MONTHS[Number(month) - 1];
  if (!monthName) return iso;
  return `${Number(day)} ${monthName} ${year}`;
}

export function AnswerProvenanceLine({ provenance }: { provenance?: AnswerProvenance | null }) {
  // A turn that called no tool has no data behind it, so it makes no
  // source claim at all — showing "source not recorded" on a greeting
  // would be noise, not honesty.
  if (!provenance || !provenance.sources?.length) return null;

  const labels = Array.from(new Set(provenance.sources.map((s) => s.label)));

  return (
    <div className="mt-3 border-t border-border/60 pt-2 text-[11px] leading-relaxed text-muted-foreground">
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
        <span className="font-medium">Source:</span>
        <span>{labels.join(" · ")}</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
        {provenance.data_as_of ? (
          <span>Data up to {formatAsOfDate(provenance.data_as_of)}</span>
        ) : (
          // Never today's date, and never silence — the honest statement
          // is that no source reported how current it is.
          <span>Data date not reported by this source</span>
        )}
        {provenance.cost_basis?.label ? (
        // Shown whenever the turn used a cost, on every answer, in the
        // backend's own words. Not reformatted and not re-dated here:
        // the date inside the sentence is the stock-valuation sync date,
        // which is a different date from "data up to" above and must not
        // be collapsed into it.
        <div className="text-amber-600 dark:text-amber-500">{provenance.cost_basis.label}</div>
      ) : null}
      {provenance.as_of_conflict ? (
          <span className="text-amber-600 dark:text-amber-500">
            · sources differ, showing the oldest
          </span>
        ) : null}
      </div>
      {provenance.as_of_conflict ? (
        <ul className="mt-1 space-y-0.5 pl-3">
          {provenance.sources.map((source) => (
            <li key={source.source}>
              {source.label}:{" "}
              {source.data_as_of ? formatAsOfDate(source.data_as_of) : "date not reported"}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
