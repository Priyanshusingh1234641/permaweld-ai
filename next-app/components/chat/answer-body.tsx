// PermaBot analyst mode, 2026-12-13 — MOVED here, verbatim, out of
// components/dashboard/business-ai-chat-panel.tsx, where it had lived
// since the ask-anything phase.
//
// The reason it moved: the owner's instruction is that voice must show
// "the SAME pipeline and answer as text". The voice panel
// (components/voice/voice-transcript.tsx) was rendering a PermaBot
// answer as a bare {responseText} string inside a one-line flex span —
// so once the voice ROUTING bug was fixed and a real analysis answer
// started arriving there, it would have rendered as a wall of literal
// `|` pipes and `**` asterisks. Rather than write a second renderer for
// voice (which would then drift from the text one), both panels now
// import this single component. Nothing about the logic changed in the
// move; the comments below are the original ones, kept with it.

// Verified bug fix — the backend's grounded answer text legitimately
// contains `**bold**` markdown (Claude's own formatting), which was
// rendered completely literally (asterisks and all) since this was a
// plain `{turn.result.answer}` text node. Intentionally NOT a markdown
// library (no new dependency, no change to the AI response itself or how
// it's fetched) — just a minimal, dependency-free `**bold**` splitter for
// the one real pattern actually observed in live answers. Any other
// markdown syntax (lists, headers, links) is left as literal text, same
// as before this fix.

import type { AnswerProvenance } from "@/types/ai-chat";
import { AnswerProvenanceLine } from "./answer-provenance";
export function FormattedAnswerText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((part, i) => {
        const match = /^\*\*([^*]+)\*\*$/.exec(part);
        return match ? <strong key={i}>{match[1]}</strong> : <span key={i}>{part}</span>;
      })}
    </>
  );
}

// PermaBot ask-anything, 2026-12-06 — the backend now asks for a specific
// answer shape (direct answer, a small table, one or two insights, and a
// "How calculated" line — see agent_core/llm/system_prompt.py's
// ANSWER_FORMAT_NOTE), and answers really do come back with markdown
// tables and bullet lists in them. Rendered through FormattedAnswerText
// alone, a table arrived as a wall of literal `|` pipes and `---`
// separators: unreadable, and exactly the kind of thing that makes a
// correct answer look broken.
//
// Deliberately still NOT a markdown library: this handles the three
// block shapes the backend actually asks for — pipe tables, `-`/`*`
// bullet lists, and paragraphs — reusing FormattedAnswerText for inline
// bold inside each. Anything else degrades to a plain paragraph, exactly
// as it did before. Same reasoning as the original `**bold**` splitter's
// own note above: handle the real observed patterns, add no dependency.
const TABLE_ROW_RE = /^\s*\|.*\|\s*$/;
const TABLE_SEPARATOR_RE = /^\s*\|[\s:|-]+\|\s*$/;

function splitTableRow(line: string): string[] {
  return line
    .trim()
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function AnswerTable({ lines }: { lines: string[] }) {
  const rows = lines.filter((line) => !TABLE_SEPARATOR_RE.test(line)).map(splitTableRow);
  if (rows.length === 0) return null;
  const [header, ...body] = rows;
  return (
    // Wide tables scroll inside their own container rather than widening
    // the chat bubble (which would push the whole panel sideways).
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-xs">
        <thead>
          <tr>
            {header.map((cell, i) => (
              <th key={i} className="border-b border-border px-2 py-1 text-left font-semibold text-muted-foreground">
                <FormattedAnswerText text={cell} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, r) => (
            <tr key={r}>
              {row.map((cell, c) => (
                <td key={c} className="border-b border-border/50 px-2 py-1 align-top tabular-nums">
                  <FormattedAnswerText text={cell} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// PermaBot upgrade Phase 1, 2026-12-14 — `provenance` is optional so every
// existing caller keeps working unchanged; the source line simply does not
// render when none is passed. Mounting it HERE rather than in each panel
// means one mount covers the text panel, the voice transcript and the
// floating voice dock, all three of which already share this renderer —
// the same reasoning that moved this component out of the chat panel in
// the first place (see the note at the top of this file).
export function AnswerBody({ text, provenance }: { text: string; provenance?: AnswerProvenance | null }) {
  const lines = (text || "").split("\n");
  const blocks: React.ReactNode[] = [];
  let paragraph: string[] = [];

  const flushParagraph = () => {
    if (paragraph.length === 0) return;
    blocks.push(
      <p key={`p${blocks.length}`} className="whitespace-pre-wrap text-sm text-foreground">
        <FormattedAnswerText text={paragraph.join("\n")} />
      </p>
    );
    paragraph = [];
  };

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    // PermaBot analyst mode, 2026-12-13 — markdown headings. Added after
    // seeing a real analysis answer render "## Sales did not drop this
    // year" with the hashes showing, in a Playwright screenshot. The
    // analysis answer format asks for named sections (Summary, Key
    // Numbers, Why, Suggestions) and Claude writes some of them as
    // headings rather than bold, so this is now a shape the backend
    // genuinely produces — the same reason tables and bullet lists were
    // added here before it. Still not a markdown library: three block
    // shapes plus headings, each one observed in a real answer.
    const heading = /^(#{1,4})\s+(.*)$/.exec(line);
    if (heading) {
      flushParagraph();
      // Rendered at one visual size regardless of level — a chat bubble
      // is not a document, and a real h1-to-h4 scale inside it looks
      // broken. The level still drives the semantic tag for a screen
      // reader.
      const Tag = (["h3", "h4", "h5", "h6"] as const)[heading[1].length - 1];
      blocks.push(
        <Tag key={`h${blocks.length}`} className="pt-1 text-sm font-semibold text-foreground">
          <FormattedAnswerText text={heading[2]} />
        </Tag>
      );
      continue;
    }
    if (TABLE_ROW_RE.test(line)) {
      flushParagraph();
      const tableLines: string[] = [];
      while (i < lines.length && TABLE_ROW_RE.test(lines[i])) {
        tableLines.push(lines[i]);
        i += 1;
      }
      i -= 1;
      blocks.push(<AnswerTable key={`t${blocks.length}`} lines={tableLines} />);
      continue;
    }
    if (/^\s*[-*]\s+/.test(line)) {
      flushParagraph();
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
        i += 1;
      }
      i -= 1;
      blocks.push(
        <ul key={`l${blocks.length}`} className="list-disc space-y-0.5 pl-5 text-sm text-foreground">
          {items.map((item, n) => (
            <li key={n}>
              <FormattedAnswerText text={item} />
            </li>
          ))}
        </ul>
      );
      continue;
    }
    if (!line.trim()) {
      flushParagraph();
      continue;
    }
    paragraph.push(line);
  }
  flushParagraph();
  return (
    <div className="space-y-2">
      {blocks}
      <AnswerProvenanceLine provenance={provenance} />
    </div>
  );
}
