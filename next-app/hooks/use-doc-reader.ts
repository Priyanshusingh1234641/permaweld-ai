"use client";
import { useMutation } from "@tanstack/react-query";
import { extractDocument, saveExtractedTo } from "@/lib/api/doc-reader";
import type { ExtractedDocument } from "@/types/doc-reader";

export function useExtractDocumentMutation() {
  return useMutation({ mutationFn: extractDocument });
}

export function useSaveExtractedMutation() {
  return useMutation({ mutationFn: ({ target, data }: { target: "billing" | "tender"; data: ExtractedDocument }) => saveExtractedTo(target, data) });
}
