// Port of web/src/pages/Tally.tsx's NoDataWarning — shown per-tab when
// the corresponding Tally Excel export hasn't been loaded yet. This is a
// real empty state, not an error: the backend responds successfully with
// zeroed/empty data when a file is missing.
export function NoDataWarning({ hint }: { hint: string }) {
  return (
    <div className="rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-4 py-3 text-sm text-foreground/80">
      No data yet. {hint}
    </div>
  );
}
