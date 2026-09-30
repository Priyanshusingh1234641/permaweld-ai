// Port of web/src/pages/Predictions.tsx's AnalysisResult — a real,
// verbatim AI response, never paraphrased or presented as a fact.
export function AnalysisResult({ text }: { text: string }) {
  return (
    <div className="mt-4 whitespace-pre-wrap rounded-[var(--radius-card)] border border-border bg-surface p-5 text-sm leading-relaxed text-foreground">
      {text}
    </div>
  );
}
