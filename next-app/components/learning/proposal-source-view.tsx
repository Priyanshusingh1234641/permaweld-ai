"use client";
import * as React from "react";
import { Eye, EyeOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { useExampleProposalSource } from "@/hooks/use-learning-review";

// Phase 67 Part 2A — "view the source/context necessary to evaluate a
// proposal". Fetches on demand only (enabled={open}), never eagerly for
// every row in a list — Phase 2A's own "do not expose unnecessary private
// conversation content" instruction.
export function ProposalSourceView({ proposalId }: { proposalId: string }) {
  const [open, setOpen] = React.useState(false);
  const { data, isLoading, isError } = useExampleProposalSource(proposalId, open);

  return (
    <div>
      <Button variant="ghost" size="sm" onClick={() => setOpen((o) => !o)}>
        {open ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
        {open ? "Hide source" : "View source"}
      </Button>
      {open && (
        <div className="mt-2 rounded-[var(--radius-control)] border border-border bg-surface-muted px-3 py-2 text-sm">
          {isLoading && <p className="text-xs text-muted-foreground">Loading…</p>}
          {isError && <p className="text-xs text-danger">Could not load the source for this proposal.</p>}
          {data && !data.available && (
            <p className="text-xs italic text-muted-foreground">
              No longer available — the underlying record was since deleted (e.g. the user deleted this conversation memory entry).
            </p>
          )}
          {data?.available && data.source === "conversation_memory" && (
            <>
              <Badge variant={data.channel === "voice" ? "info" : "neutral"}>{data.channel}</Badge>{" "}
              <span className="font-medium capitalize">{data.turn_role}:</span> {data.content}
            </>
          )}
          {data?.available && data.source === "ai_feedback" && (
            <div className="space-y-1">
              <p>
                <span className="font-medium">Question:</span> {data.question}
              </p>
              <p className="text-xs text-muted-foreground">
                Status: {data.grounded_answer_status} · {data.accepted ? "Accepted by reviewer" : "Not accepted by reviewer"}
                {data.question_category && <> · {data.question_category}</>}
              </p>
              {data.explanation && <p className="text-xs text-muted-foreground">Reviewer note: {data.explanation}</p>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
