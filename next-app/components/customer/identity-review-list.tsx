"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { usePendingIdentityReviews } from "@/hooks/use-customer-identity-review";
import { CardSkeleton, ErrorState, EmptyState } from "@/components/shared/state-views";
import { IdentityReviewCard } from "./identity-review-card";
import { ShieldCheck } from "lucide-react";

export function IdentityReviewList() {
  usePageHeader("Customer Identity Review", "Possible-match and conflicting customer identities awaiting MD decision");
  const { data, isLoading, isError, refetch } = usePendingIdentityReviews();

  if (isLoading) return <CardSkeleton />;
  if (isError) return <ErrorState description="Could not load pending identity reviews." onRetry={() => refetch()} />;

  const reviews = data?.reviews ?? [];

  return (
    <div className="space-y-6">
      <p className="text-sm text-muted-foreground">
        {reviews.length} pending review{reviews.length === 1 ? "" : "s"}
      </p>

      {reviews.length === 0 ? (
        <EmptyState icon={ShieldCheck} title="No pending identity reviews" description="Every known customer name is either exact-matched or already resolved." />
      ) : (
        <div className="space-y-4">
          {reviews.map((review) => (
            <IdentityReviewCard key={review.review_id} review={review} />
          ))}
        </div>
      )}
    </div>
  );
}
