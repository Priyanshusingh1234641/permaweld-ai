"use client";
import { useMutation } from "@tanstack/react-query";
import { previewSalesImport, commitSalesImport } from "@/lib/api/sales-import";

export function useSalesImportPreviewMutation() {
  return useMutation({ mutationFn: previewSalesImport });
}

export function useSalesImportCommitMutation() {
  return useMutation({ mutationFn: commitSalesImport });
}
