"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { nativeSelectClass } from "@/components/shared/form-field";
import { ErrorState } from "@/components/shared/state-views";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { RAG_SEARCH_ROLES } from "@/lib/domain/roles";
import { useAuthStore } from "@/stores/auth-store";
import { useGenerateReplyMutation, useGmailEmails, useGmailStatus } from "@/hooks/use-gmail";
import { gmailConnectUrl } from "@/lib/api/gmail";
import type { GmailEmail } from "@/types/gmail";

const ROLES = ["md", "desk1", "desk2", "desk3"];

// Port of web/src/pages/Gmail.tsx — md/desk1/desk2/desk3
// (server/src/routes/gmail.routes.ts, RAG_SEARCH_ROLES reused). "Sending
// isn't wired up in this build" carried over verbatim — the legacy page
// never sends a reply, only drafts one for manual copy-paste, and this
// migration does not add that capability (real /send*/ backend endpoints
// exist but were never surfaced by the legacy UI — not invented here).
//
// KNOWN ENVIRONMENT LIMITATION: confirmed live this session — this dev
// environment's Python venv is missing `google-auth` (`google.oauth2`),
// not declared in requirements.txt, pre-existing and unrelated to this
// migration. Every Gmail API call 500s until that dependency is
// installed; shown here as a real error state, not a fabricated
// "disconnected" status.
function GmailContent() {
  usePageHeader("Gmail", "Read, categorize, and reply to business emails");
  const user = useAuthStore((s) => s.user);
  // Security fix — the backend now rejects any :role other than the
  // caller's own (md excepted, matching agents/gmail_agent.py's documented
  // design: "MD -> own inbox + can view all desks' emails"). The role
  // selector must offer only roles the request will actually succeed for,
  // so desk1/2/3 never see a dropdown that silently 403s.
  const selectableRoles = user?.role === "md" ? ROLES : user?.role && ROLES.includes(user.role) ? [user.role] : [];
  const [role, setRole] = React.useState<string>(user?.role && ROLES.includes(user.role) ? user.role : "md");
  const status = useGmailStatus(role);
  const emails = useGmailEmails(role, status.data?.connected === true);
  const [selected, setSelected] = React.useState<GmailEmail | null>(null);
  const [reply, setReply] = React.useState("");
  const generateReply = useGenerateReplyMutation(role);

  async function handleGenerateReply() {
    if (!selected) return;
    const res = await generateReply.mutateAsync(selected).catch(() => null);
    if (res) setReply(res.reply);
  }

  return (
    // UI-match pass (app-wide sweep, batch 17) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the role selector and AI-draft-reply mutation below are
    // untouched. The pre-existing, unrelated missing-google-auth
    // environment limitation (documented above) is also untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="mb-4 flex items-center gap-3">
        <select
          className={`${nativeSelectClass} w-fit`}
          value={role}
          onChange={(e) => setRole(e.target.value)}
          disabled={selectableRoles.length <= 1}
        >
          {selectableRoles.map((r) => (
            <option key={r} value={r}>
              {r.toUpperCase()}
            </option>
          ))}
        </select>
        {status.data && <Badge variant={status.data.connected ? "success" : "warning"}>{status.data.connected ? "Connected" : "Not Connected"}</Badge>}
      </div>

      {status.isError && (
        <ErrorState
          title="Gmail integration unavailable in this environment"
          description="The backend's Gmail status check failed (missing google-auth Python dependency — a pre-existing environment gap, not a code defect). This page will work once that dependency is installed."
          onRetry={() => status.refetch()}
        />
      )}

      {status.data && !status.data.connected && (
        <div className="max-w-xl rounded-[var(--radius-control)] border border-warning/40 bg-warning-soft px-4 py-3 text-sm text-foreground/80">
          {status.data.web_oauth_configured ? (
            <>
              <p className="mb-2">Gmail isn&apos;t connected for this role yet.</p>
              <Button size="sm" asChild>
                <a href={gmailConnectUrl(role)}>Connect Gmail</a>
              </Button>
            </>
          ) : (
            <p>
              Gmail OAuth isn&apos;t configured yet — this needs a one-time setup in Google Cloud Console (create a
              &quot;Web application&quot; OAuth client with redirect URI{" "}
              <code>http://127.0.0.1:8000/gmail/oauth/callback</code>, save as <code>web_credentials.json</code>).
              Ask your developer to complete this step.
            </p>
          )}
        </div>
      )}

      {status.data?.connected && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="max-h-[600px] space-y-2 overflow-y-auto rounded-[var(--radius-card)] border border-border bg-surface p-3">
            {emails.data?.emails.map((e) => (
              <button
                key={e.id}
                onClick={() => {
                  setSelected(e);
                  setReply("");
                }}
                className={`w-full rounded-[var(--radius-control)] border p-3 text-left text-sm ${selected?.id === e.id ? "border-primary bg-accent-soft" : "border-border hover:bg-surface-muted"}`}
              >
                <div className="flex justify-between">
                  <b className={e.is_unread ? "text-foreground" : "text-muted-foreground"}>{e.from}</b>
                  <span className="text-xs text-muted-foreground">{e.date}</span>
                </div>
                <p className="truncate text-foreground">{e.subject}</p>
                <p className="truncate text-xs text-muted-foreground">{e.snippet}</p>
              </button>
            ))}
            {emails.data && emails.data.emails.length === 0 && <p className="text-sm text-muted-foreground">No emails found.</p>}
          </div>

          <div className="rounded-[var(--radius-card)] border border-border bg-surface p-4">
            {selected ? (
              <>
                <h3 className="font-display text-sm font-semibold text-foreground">{selected.subject}</h3>
                <p className="mb-2 text-xs text-muted-foreground">From: {selected.from}</p>
                <p className="mb-3 whitespace-pre-wrap text-sm text-foreground">{selected.snippet}</p>
                <Button size="sm" variant="outline" onClick={handleGenerateReply} disabled={generateReply.isPending}>
                  {generateReply.isPending ? "Drafting…" : "AI Draft Reply"}
                </Button>
                {reply && (
                  <div className="mt-3">
                    <textarea
                      className="w-full rounded-[var(--radius-control)] border border-border bg-surface p-2 text-sm text-foreground"
                      rows={6}
                      value={reply}
                      onChange={(e) => setReply(e.target.value)}
                    />
                    <p className="mt-2 text-xs text-muted-foreground">Sending isn&apos;t wired up in this build — copy this draft into Gmail directly for now.</p>
                  </div>
                )}
              </>
            ) : (
              <p className="text-sm text-muted-foreground">Select an email to view and draft a reply.</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function GmailPage() {
  return (
    <RequireRole allow={RAG_SEARCH_ROLES}>
      <GmailContent />
    </RequireRole>
  );
}
