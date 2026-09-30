"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  approveApproval,
  beginReview,
  executeApproval,
  getApproval,
  listApprovals,
  rejectApproval,
} from "@/lib/api/approvals";
import type { ApprovalState } from "@/types/approvals";

export function useApprovals(state?: ApprovalState) {
  return useQuery({
    queryKey: ["approvals", state ?? "all"],
    queryFn: () => listApprovals(state),
    refetchInterval: 20_000,
  });
}

export function useApproval(id: string) {
  return useQuery({
    queryKey: ["approval", id],
    queryFn: () => getApproval(id),
    enabled: Boolean(id),
  });
}

// Part 10 — "refresh actual backend state" after every action, never an
// optimistic update for a critical approval decision.
export function useApprovalActions(id: string) {
  const queryClient = useQueryClient();
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["approval", id] });
    queryClient.invalidateQueries({ queryKey: ["approvals"] });
  };

  const review = useMutation({ mutationFn: (note?: string) => beginReview(id, note), onSuccess: invalidate });
  const approve = useMutation({ mutationFn: (note?: string) => approveApproval(id, note), onSuccess: invalidate });
  const reject = useMutation({ mutationFn: (note?: string) => rejectApproval(id, note), onSuccess: invalidate });
  const execute = useMutation({
    mutationFn: (actionType: string) => executeApproval(id, actionType),
    onSuccess: invalidate,
  });

  return { review, approve, reject, execute };
}
