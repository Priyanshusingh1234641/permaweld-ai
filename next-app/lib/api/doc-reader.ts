import { apiPost, apiPostForm } from "./client";
import type { ExtractedDocument } from "@/types/doc-reader";

// Reuses the identical Express routes web/src/pages/DocReader.tsx calls
// (server/src/routes/docReader.routes.ts) — md/desk1/desk2/desk3.
// Live-verified this session with a real PDF (permaweld_quatation_format.pdf):
// genuine structured extraction (doc_type, client, GSTIN, line items),
// not a stub.
export function extractDocument(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiPostForm<ExtractedDocument>("/api/doc-reader/extract", form);
}

// save-to-billing/save-to-tender are real writes into billing_data.xlsx/
// tender_data.xlsx — never called during this migration's own testing,
// since that would insert fabricated data into real business registers.
export function saveExtractedTo(target: "billing" | "tender", data: ExtractedDocument) {
  return apiPost<{ status: string }>(`/api/doc-reader/save-to-${target}`, { data });
}
