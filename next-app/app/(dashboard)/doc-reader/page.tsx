"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { RAG_SEARCH_ROLES } from "@/lib/domain/roles";
import { useExtractDocumentMutation, useSaveExtractedMutation } from "@/hooks/use-doc-reader";
import { describeError } from "@/lib/utils/error";

// Port of web/src/pages/DocReader.tsx — md/desk1/desk2/desk3
// (server/src/routes/docReader.routes.ts, RAG_SEARCH_ROLES reused —
// identical role set). Live-verified this session with a real PDF: a
// genuine Claude-vision extraction (doc type, client, GSTIN, line items),
// not a stub.
function DocReaderContent() {
  usePageHeader("Document Reader", "Extract structured data from invoices/POs (PDF or photo)");
  const [file, setFile] = React.useState<File | null>(null);
  const extract = useExtractDocumentMutation();
  const save = useSaveExtractedMutation();
  const [status, setStatus] = React.useState<{ type: "success" | "error"; text: string } | null>(null);

  async function handleExtract() {
    if (!file) return;
    setStatus(null);
    try {
      await extract.mutateAsync(file);
    } catch {
      setStatus({ type: "error", text: "Extraction failed — try a clearer scan/photo." });
    }
  }

  async function handleSave(target: "billing" | "tender") {
    if (!extract.data) return;
    try {
      await save.mutateAsync({ target, data: extract.data });
      setStatus({ type: "success", text: `Saved to ${target === "billing" ? "Billing" : "Tender"} sheet!` });
    } catch (err) {
      setStatus({ type: "error", text: `Save failed — ${describeError(err).description}` });
    }
  }

  return (
    // UI-match pass (app-wide sweep, batch 13) — same `.ai-workspace`
    // token scope as the other pages. Purely a token-cascade change;
    // the extract/save mutations below are untouched.
    <div className="ai-workspace rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <div className="flex max-w-xl items-center gap-3">
        <input
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.webp"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="text-sm text-foreground"
        />
        <Button onClick={handleExtract} disabled={!file || extract.isPending}>
          {extract.isPending ? "Extracting…" : "Extract"}
        </Button>
      </div>

      {extract.data && (
        <Card className="mt-6 max-w-2xl">
          <CardContent className="p-5">
            <h3 className="font-display mb-3 text-sm font-semibold text-foreground">Extracted Data — review before saving</h3>
            <pre className="max-h-96 overflow-auto rounded-[var(--radius-control)] bg-surface-muted p-3 text-xs text-foreground">
              {JSON.stringify(extract.data, null, 2)}
            </pre>
            <div className="mt-3 flex gap-2">
              <Button size="sm" variant="outline" onClick={() => handleSave("billing")} disabled={save.isPending}>
                Save to Billing
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleSave("tender")} disabled={save.isPending}>
                Save to Tender
              </Button>
            </div>
          </CardContent>
        </Card>
      )}
      {status && <p className={`mt-3 text-sm ${status.type === "success" ? "text-success" : "text-danger"}`}>{status.text}</p>}
    </div>
  );
}

export default function DocReaderPage() {
  return (
    <RequireRole allow={RAG_SEARCH_ROLES}>
      <DocReaderContent />
    </RequireRole>
  );
}
