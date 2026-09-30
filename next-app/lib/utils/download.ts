// Shared by Quotation and Invoices — a plain client-side blob download,
// identical to the anchor-click pattern web/src/pages/Quotation.tsx and
// Invoices.tsx already use. No new download mechanism invented.
export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
