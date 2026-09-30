"use client";
import { useMutation } from "@tanstack/react-query";
import { buildPresentation, generatePresentationContent } from "@/lib/api/presentation";
import type { PresentationContent } from "@/types/presentation";

export function useGenerateContentMutation() {
  return useMutation({ mutationFn: ({ topic, numSlides }: { topic: string; numSlides: number }) => generatePresentationContent(topic, numSlides) });
}

export function useBuildPresentationMutation() {
  return useMutation({ mutationFn: (content: PresentationContent) => buildPresentation(content) });
}
