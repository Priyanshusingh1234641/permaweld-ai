"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getLatestStockManagerReport,
  getStockManagerDispatch,
  uploadStockManagerReport,
} from "@/lib/api/stock-manager-reports";

export function useLatestStockManagerReport() {
  return useQuery({ queryKey: ["stock-manager-report-latest"], queryFn: getLatestStockManagerReport, staleTime: 60_000 });
}

export function useStockManagerDispatch(needsReview?: boolean) {
  return useQuery({
    queryKey: ["stock-manager-dispatch", needsReview ?? "all"],
    queryFn: () => getStockManagerDispatch(needsReview),
    staleTime: 60_000,
  });
}

export function useUploadStockManagerReportMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: uploadStockManagerReport,
    onSuccess: () => {
      // A fresh report changes both the latest-report badge AND every
      // dispatch row — invalidate both, plus the stock summary this
      // report now feeds (utils/stock_loader.py's new priority source).
      queryClient.invalidateQueries({ queryKey: ["stock-manager-report-latest"] });
      queryClient.invalidateQueries({ queryKey: ["stock-manager-dispatch"] });
      queryClient.invalidateQueries({ queryKey: ["stock-summary"] });
    },
  });
}
