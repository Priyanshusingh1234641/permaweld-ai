"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getPendingIdentityReviews, resolveIdentityReview } from "@/lib/api/customer-identity-review";
import type { ResolveIdentityReviewRequest } from "@/types/customer-identity-review";

export function usePendingIdentityReviews() {
  return useQuery({
    queryKey: ["customer-identity-pending-reviews"],
    queryFn: getPendingIdentityReviews,
    refetchInterval: 30_000,
  });
}

// Never optimistic — a human identity decision is refetched from the real
// backend state on success, same principle as useApprovalActions.
export function useResolveIdentityReview() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ reviewId, body }: { reviewId: string; body: ResolveIdentityReviewRequest }) =>
      resolveIdentityReview(reviewId, body),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["customer-identity-pending-reviews"] }),
  });
}
