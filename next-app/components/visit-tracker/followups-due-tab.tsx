"use client";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useFollowupsDue } from "@/hooks/use-visit-tracker";

// Port of web/src/pages/VisitTracker.tsx's FollowupsDueTab — same 7-day
// window (GET /api/visit-tracker/followups-due?days=7), same
// overdue/due-soon split.
export function FollowupsDueTab() {
  const { data, isLoading, isError, refetch } = useFollowupsDue(7);

  if (isLoading) return <SectionSkeleton rows={4} />;
  if (isError || !data) return <ErrorState description="Could not load follow-ups." onRetry={() => refetch()} />;

  return (
    <div>
      {data.overdue.length > 0 && (
        <div className="mb-4">
          <h3 className="font-display mb-2 text-sm font-semibold text-danger">Overdue Follow-ups</h3>
          {data.overdue.map((v, i) => (
            <div key={i} className="mb-1 rounded-[var(--radius-control)] border border-danger/40 bg-danger-soft px-3 py-2 text-sm text-foreground">
              {v["Client Name"]} — {v["Next Action"]} (due {v["Next Follow-up Date"]})
            </div>
          ))}
        </div>
      )}
      <h3 className="font-display mb-2 text-sm font-semibold text-foreground">Due in Next 7 Days</h3>
      {data.due.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nothing due.</p>
      ) : (
        data.due.map((v, i) => (
          <div key={i} className="mb-1 rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-3 py-2 text-sm text-foreground">
            {v["Client Name"]} — {v["Next Action"]} (due {v["Next Follow-up Date"]})
          </div>
        ))
      )}
    </div>
  );
}
