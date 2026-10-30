"use client";
import * as React from "react";
import { Brain, Trash2 } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter, DialogClose } from "@/components/ui/dialog";
import {
  useConsent,
  useConversationMemory,
  useDeleteAllConversationMemoryMutation,
  useDeleteAllPreferencesMutation,
  useDeletePreferenceMutation,
  usePreferences,
  useSetConsentMutation,
  useSetPreferenceMutation,
} from "@/hooks/use-memory";
import { useProposeExampleMutation } from "@/hooks/use-learning-review";
import { PREFERENCE_KEYS } from "@/lib/api/memory";
import { formatDateTime } from "@/lib/utils/format";
import { describeError } from "@/lib/utils/error";

// Phase 66 — AI Memory & Continuous Learning Foundation. This page is the
// ONE user-facing surface for the consent/inspect/delete requirements
// Part 2-4 explicitly ask for — nothing is remembered, text or voice,
// until the toggles below are turned on here, and everything shown here
// can be deleted here. Every read/write is already scoped to the CURRENT
// user server-side (see lib/api/memory.ts) — this page has no "whose
// data" selector because it is always the viewer's own.
function ConsentSection() {
  const { data, isLoading, isError, refetch } = useConsent();
  const setConsentMutation = useSetConsentMutation();
  const [error, setError] = React.useState<string | null>(null);

  if (isLoading) return <CardSkeleton />;
  if (isError || !data) return <ErrorState description="Could not load your memory settings." onRetry={() => refetch()} />;

  async function toggle(field: "text_memory_enabled" | "voice_history_enabled") {
    setError(null);
    try {
      await setConsentMutation.mutateAsync({ [field]: !data![field] });
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Memory &amp; History Consent</CardTitle>
        <CardDescription>
          Nothing is remembered — text or voice — until you turn it on here. Turning a toggle off pauses saving
          immediately; your existing saved history is kept until you delete it below.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex items-center justify-between rounded-[var(--radius-control)] border border-border px-4 py-3">
          <div>
            <p className="text-sm font-medium text-foreground">Remember my text conversations</p>
            <p className="text-xs text-muted-foreground">Lets the assistant recall earlier text chats in future conversations.</p>
          </div>
          <Switch checked={data.text_memory_enabled} onClick={() => toggle("text_memory_enabled")} disabled={setConsentMutation.isPending} />
        </div>
        <div className="flex items-center justify-between rounded-[var(--radius-control)] border border-border px-4 py-3">
          <div>
            <p className="text-sm font-medium text-foreground">Remember my voice conversations</p>
            <p className="text-xs text-muted-foreground">Saves voice transcripts and metadata only — never raw audio.</p>
          </div>
          <Switch checked={data.voice_history_enabled} onClick={() => toggle("voice_history_enabled")} disabled={setConsentMutation.isPending} />
        </div>
        <p className="text-xs text-muted-foreground">
          Retention: saved entries are automatically removed after {data.retention_days} days.
          {data.updated_at && <> Last changed {formatDateTime(data.updated_at)}.</>}
        </p>
        {error && <p className="text-sm text-danger">{error}</p>}
      </CardContent>
    </Card>
  );
}

// Phase 67 Part 2B — "propose as example" from the existing memory
// surface, with its own explicit confirmation (never automatic) and copy
// that keeps the three stages distinct: this is SAVED conversation memory
// right up until the button below is clicked; clicking it creates a
// CANDIDATE proposal (pending MD review, changes nothing on its own); only
// an MD approval, followed by a dataset snapshot, ever makes it part of an
// APPROVED training dataset. There is no way for this page to show "did I
// already propose this" (proposal listing is MD-only, by design — see
// fastapi_service/routers/memory.py's own comment on that), so the
// per-entry proposed state here is local/ephemeral, not persisted.
function ProposeExampleButton({ entryId }: { entryId: string }) {
  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [proposed, setProposed] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const propose = useProposeExampleMutation();

  async function handleConfirm() {
    setError(null);
    try {
      await propose.mutateAsync({ source: "conversation_memory", sourceRecordId: entryId });
      setProposed(true);
      setDialogOpen(false);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  if (proposed) {
    return <span className="text-xs text-muted-foreground">Proposed for review</span>;
  }

  return (
    <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
      <Button variant="ghost" size="sm" onClick={() => { setError(null); setDialogOpen(true); }}>
        Propose as training example
      </Button>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Propose this as a training example?</DialogTitle>
          <DialogDescription>
            This submits this one saved conversation entry for MD review as a candidate training example. It stays
            saved conversation memory exactly as it is now — nothing changes about it today. It only becomes part of
            an actual training dataset if an MD explicitly approves it <em>and</em> then creates a dataset snapshot;
            the AI&apos;s behaviour is never changed automatically by this action.
          </DialogDescription>
        </DialogHeader>
        {error && <p className="mt-2 text-sm text-danger">{error}</p>}
        <DialogFooter>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button onClick={handleConfirm} disabled={propose.isPending}>
            {propose.isPending ? "Submitting…" : "Confirm propose"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ConversationMemorySection() {
  const { data, isLoading, isError, refetch } = useConversationMemory(20);
  const deleteAll = useDeleteAllConversationMemoryMutation();
  const [dialogOpen, setDialogOpen] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  async function handleDeleteAll() {
    setError(null);
    try {
      await deleteAll.mutateAsync();
      setDialogOpen(false);
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between space-y-0">
        <div>
          <CardTitle>Saved Conversation Memory</CardTitle>
          <CardDescription>Your most recent saved entries, text and voice. Historical information only — never a current business fact.</CardDescription>
        </div>
        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <Button variant="destructive" size="sm" onClick={() => { setError(null); setDialogOpen(true); }}>
            <Trash2 className="size-3.5" />
            Delete all my memory
          </Button>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Delete all saved conversation memory?</DialogTitle>
              <DialogDescription>
                This permanently deletes every saved text and voice conversation entry for your account. This cannot
                be undone.
              </DialogDescription>
            </DialogHeader>
            {error && <p className="mt-2 text-sm text-danger">{error}</p>}
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button variant="destructive" onClick={handleDeleteAll} disabled={deleteAll.isPending}>
                {deleteAll.isPending ? "Deleting…" : "Confirm delete"}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <CardSkeleton />
        ) : isError || !data ? (
          <ErrorState description="Could not load your conversation memory." onRetry={() => refetch()} />
        ) : data.entries.length === 0 ? (
          <EmptyState icon={Brain} title="No saved memory yet" description="Nothing has been saved — either memory is off, or you haven't had a conversation since turning it on." />
        ) : (
          <div className="space-y-2">
            <p className="text-xs text-muted-foreground">{data.total_stored} entries stored, most recent shown first.</p>
            <ul className="divide-y divide-border rounded-[var(--radius-card)] border border-border bg-surface">
              {data.entries.map((e) => (
                <li key={e.entry_id} className="flex items-start gap-3 px-4 py-3">
                  <Badge variant={e.channel === "voice" ? "info" : "neutral"}>{e.channel}</Badge>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-foreground">
                      <span className="font-medium capitalize">{e.turn_role}:</span> {e.content}
                    </p>
                    <p className="text-xs text-muted-foreground">{formatDateTime(e.created_at)}</p>
                  </div>
                  <ProposeExampleButton entryId={e.entry_id} />
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function PreferencesSection() {
  const { data, isLoading, isError, refetch } = usePreferences();
  const setPref = useSetPreferenceMutation();
  const deletePref = useDeletePreferenceMutation();
  const deleteAllPrefs = useDeleteAllPreferencesMutation();
  const [key, setKey] = React.useState<string>(PREFERENCE_KEYS[0].key);
  const [value, setValue] = React.useState("");
  const [error, setError] = React.useState<string | null>(null);

  async function handleSave() {
    setError(null);
    if (!value.trim()) return;
    try {
      await setPref.mutateAsync({ key, value: value.trim() });
      setValue("");
    } catch (err) {
      setError(describeError(err).description);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Communication Preferences</CardTitle>
        <CardDescription>
          Preferences you confirm here are applied as your actual stated wishes. Anything the assistant merely
          noticed as a pattern is shown separately as &quot;suggested&quot;, never applied automatically.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex-1 space-y-1.5">
            <Label>Preference</Label>
            <Select value={key} onValueChange={setKey}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {PREFERENCE_KEYS.map((p) => (
                  <SelectItem key={p.key} value={p.key}>
                    {p.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex-1 space-y-1.5">
            <Label>Value</Label>
            <Input value={value} onChange={(e) => setValue(e.target.value)} placeholder="e.g. brief, English, formal" />
          </div>
          <Button onClick={handleSave} disabled={setPref.isPending || !value.trim()}>
            {setPref.isPending ? "Saving…" : "Confirm"}
          </Button>
        </div>
        {error && <p className="text-sm text-danger">{error}</p>}

        {isLoading ? (
          <CardSkeleton />
        ) : isError || !data ? (
          <ErrorState description="Could not load your preferences." onRetry={() => refetch()} />
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">Confirmed by you</p>
              {data.confirmed.length === 0 ? (
                <p className="text-sm text-muted-foreground">None yet.</p>
              ) : (
                <ul className="space-y-2">
                  {data.confirmed.map((p) => (
                    <li key={p.key} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
                      <span>
                        <span className="font-medium text-foreground">{p.key.replace(/_/g, " ")}:</span> {p.value}
                      </span>
                      <Button variant="ghost" size="sm" onClick={() => deletePref.mutate(p.key)} disabled={deletePref.isPending}>
                        <Trash2 className="size-3.5" />
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-muted-foreground">Suggested (not yet confirmed)</p>
              {data.inferred.length === 0 ? (
                <p className="text-sm text-muted-foreground">None yet.</p>
              ) : (
                <ul className="space-y-2">
                  {data.inferred.map((p) => (
                    <li key={p.key} className="flex items-center justify-between rounded-[var(--radius-control)] border border-border px-3 py-2 text-sm">
                      <span>
                        <span className="font-medium text-foreground">{p.key.replace(/_/g, " ")}:</span> {p.value}
                      </span>
                      <Button variant="ghost" size="sm" onClick={() => deletePref.mutate(p.key)} disabled={deletePref.isPending}>
                        <Trash2 className="size-3.5" />
                      </Button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        )}
        {data && (data.confirmed.length > 0 || data.inferred.length > 0) && (
          <Button variant="outline" size="sm" onClick={() => deleteAllPrefs.mutate()} disabled={deleteAllPrefs.isPending}>
            Delete all preferences
          </Button>
        )}
      </CardContent>
    </Card>
  );
}

function AiMemoryContent() {
  usePageHeader("AI Memory & Privacy", "Control what the AI assistant remembers about your conversations and preferences");
  return (
    // UI-match pass (app-wide rollout, batch 8) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; every consent toggle, delete-all confirmation dialog, and
    // preference mutation below is untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <ConsentSection />
      <ConversationMemorySection />
      <PreferencesSection />
    </div>
  );
}

export default function AiMemoryPage() {
  return (
    <RequireRole allow={["md", "desk1", "desk2", "desk3", "desk4"]}>
      <AiMemoryContent />
    </RequireRole>
  );
}
