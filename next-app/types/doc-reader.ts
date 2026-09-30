// document_reader.py's extraction result is free-form JSON (doc_type
// varies: quotation, invoice, PO, etc.) — kept as a generic record rather
// than a rigid interface, matching the legacy page's own
// JSON.stringify(extracted, null, 2) review-before-save treatment.
export type ExtractedDocument = Record<string, unknown>;
