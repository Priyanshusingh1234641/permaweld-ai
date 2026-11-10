"use client";
import * as React from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { SectionSkeleton, ErrorState } from "@/components/shared/state-views";
import { useAuthStore } from "@/stores/auth-store";
import { useAddGemKeywordMutation, useConfirmGemKeywordMutation, useGemKeywords, useRemoveGemKeywordMutation } from "@/hooks/use-gem-extension";

// MASTER TASK v4, Phase 5 — GeM Chrome Extension. The keyword list the
// extension's content script matches GeM bid text against — editable
// here (md-only) instead of hardcoded in the extension, fetched live
// by the extension on every scan. Seeded keywords start unconfirmed;
// the owner should review and confirm each one.
export function GemKeywordsTab() {
  const role = useAuthStore((s) => s.user?.role);
  const isMd = role === "md";
  const keywords = useGemKeywords();
  const addMutation = useAddGemKeywordMutation();
  const removeMutation = useRemoveGemKeywordMutation();
  const confirmMutation = useConfirmGemKeywordMutation();
  const [newKeyword, setNewKeyword] = React.useState("");

  async function handleAdd() {
    if (!newKeyword.trim()) return;
    await addMutation.mutateAsync(newKeyword.trim());
    setNewKeyword("");
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>GeM Extension Keywords</CardTitle>
        <CardDescription>
          The keyword list the Chrome extension matches GeM bid pages against — fetched live on every scan, no extension
          reload needed. {!isMd && "md-only to edit."}
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {isMd && (
          <div className="flex items-center gap-2">
            <Input
              value={newKeyword}
              onChange={(e) => setNewKeyword(e.target.value)}
              placeholder="Add a keyword"
              className="max-w-xs"
              onKeyDown={(e) => e.key === "Enter" && handleAdd()}
            />
            <Button size="sm" onClick={handleAdd} disabled={!newKeyword.trim() || addMutation.isPending}>
              Add
            </Button>
          </div>
        )}

        {keywords.isLoading && <SectionSkeleton rows={2} />}
        {keywords.isError && <ErrorState description="Could not load keywords." onRetry={() => keywords.refetch()} />}
        {keywords.data && (
          <ul className="flex flex-wrap gap-2">
            {keywords.data.keywords.map((k) => (
              <li key={k.keyword} className="flex items-center gap-1.5 rounded-full border border-border bg-surface-muted px-3 py-1 text-xs">
                <span className="text-foreground">{k.keyword}</span>
                {k.owner_confirmed ? (
                  <Badge variant="success">confirmed</Badge>
                ) : (
                  <Badge variant="warning">needs confirmation</Badge>
                )}
                {isMd && (
                  <div className="flex items-center gap-1">
                    {!k.owner_confirmed && (
                      <button
                        className="text-success underline"
                        onClick={() => confirmMutation.mutate({ keyword: k.keyword, confirmed: true })}
                        disabled={confirmMutation.isPending}
                      >
                        confirm
                      </button>
                    )}
                    <button
                      className="text-danger underline"
                      onClick={() => removeMutation.mutate(k.keyword)}
                      disabled={removeMutation.isPending}
                    >
                      remove
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
