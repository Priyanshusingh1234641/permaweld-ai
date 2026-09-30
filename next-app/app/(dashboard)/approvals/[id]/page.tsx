import { RequireRole } from "@/components/shared/auth-guard";
import { ApprovalDetailView } from "@/components/approvals/approval-detail-view";

export default async function ApprovalDetailPage({ params }: PageProps<"/approvals/[id]">) {
  const { id } = await params;
  return (
    <RequireRole allow={["md"]}>
      <ApprovalDetailView id={id} />
    </RequireRole>
  );
}
