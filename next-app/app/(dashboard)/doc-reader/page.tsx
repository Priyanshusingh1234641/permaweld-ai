"use client";
import * as React from "react";
import { usePageHeader } from "@/hooks/use-page-header";
import { RequireRole } from "@/components/shared/auth-guard";
import { useAuthStore } from "@/stores/auth-store";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DATA_ENTRY_ROLES, RAG_SEARCH_ROLES } from "@/lib/domain/roles";
import { useExtractDocumentMutation, useSaveExtractedMutation } from "@/hooks/use-doc-reader";
import { ChallanOcrTab } from "@/components/doc-reader/challan-ocr-tab";
import { describeError } from "@/lib/utils/error";

// Port of web/src/pages/DocReader.tsx — md/desk1/desk2/desk3
// (server/src/routes/docReader.routes.ts, RAG_SEARCH_ROLES reused —
// identical role set). Live-verified this session with a real PDF: a
// genuine Claude-vision extraction (doc type, client, GSTIN, line items),
// not a stub.
function InvoicePoTab() {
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
    <div>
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

// MASTER TASK v4, Phase 3 — Challan Vision OCR extends this same
// Document Intake Agent page with a second tab. The page-level role
// gate widens from RAG_SEARCH_ROLES to DATA_ENTRY_ROLES (adds desk4,
// Stock & Inventory's own role) so desk4 can reach the new Challan tab
// — the pre-existing Invoice/PO tab's own role gate is untouched
// (still RAG_SEARCH_ROLES only, enforced server-side regardless of
// which tabs render here).
function DocReaderContent() {
  usePageHeader("Document Reader", "Extract structured data from invoices, POs, and delivery challans");
  const role = useAuthStore((s) => s.user?.role);
  const canUseInvoicePo = role ? (RAG_SEARCH_ROLES as string[]).includes(role) : false;
  const [tab, setTab] = React.useState(canUseInvoicePo ? "invoice" : "challan");

  return (
    <div className="ai-workspace">
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          {canUseInvoicePo && <TabsTrigger value="invoice">Invoice / PO</TabsTrigger>}
          <TabsTrigger value="challan">Challan (Dispatch)</TabsTrigger>
        </TabsList>
        {canUseInvoicePo && (
          <TabsContent value="invoice">
            <InvoicePoTab />
          </TabsContent>
        )}
        <TabsContent value="challan">
          <ChallanOcrTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function DocReaderPage() {
  return (
    <RequireRole allow={DATA_ENTRY_ROLES}>
      <DocReaderContent />
    </RequireRole>
  );
}
