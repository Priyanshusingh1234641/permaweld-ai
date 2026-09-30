import { apiPost, apiPostBlob } from "./client";
import type { PresentationContent } from "@/types/presentation";

// Reuses the identical Express routes web/src/pages/PresentationMaker.tsx
// calls (server/src/routes/presentation.routes.ts) — md-only.
//
// KNOWN ENVIRONMENT LIMITATION (confirmed live this session, not a code
// bug): this dev environment's Python venv is missing the `pptx`
// (python-pptx) package — not declared in requirements.txt at all,
// pre-existing and unrelated to this migration. Both endpoints below 500
// with `ModuleNotFoundError: No module named 'pptx'` until that
// dependency is installed. See BATCH6_COMPLETION_REPORT.md.
export function generatePresentationContent(topic: string, numSlides: number) {
  return apiPost<PresentationContent>("/api/presentation/generate-content", { topic, num_slides: numSlides });
}

export function buildPresentation(content: PresentationContent) {
  return apiPostBlob("/api/presentation/build", { content });
}
