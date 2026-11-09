import { apiPostForm } from "./client";
import type { SalesImportPreview, SalesImportCommitResult } from "@/types/sales-import";

// Stock module -> Sales tab -> "Import Sales/Dispatch Excel". Same
// multipart-upload shape lib/api/doc-reader.ts's extractDocument() already
// uses — server/src/routes/dataEntry.routes.ts (md/desk1 only) proxies to
// fastapi_service's real parse/validate/classify (preview) and
// re-validate/write (commit) logic. Preview never writes; commit
// re-validates the SAME file fresh server-side rather than trusting
// whatever the preview step showed.
export function previewSalesImport(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiPostForm<SalesImportPreview>("/api/data-entry/sales-import/preview", form);
}

export function commitSalesImport(file: File) {
  const form = new FormData();
  form.append("file", file);
  return apiPostForm<SalesImportCommitResult>("/api/data-entry/sales-import/commit", form);
}
