import { RequireRole } from "@/components/shared/auth-guard";
import { AgentDetailView } from "@/components/agents/agent-detail-view";

export default async function AgentDetailPage({ params }: PageProps<"/agents/[agentId]">) {
  const { agentId } = await params;
  return (
    <RequireRole allow={["md"]}>
      <AgentDetailView agentId={agentId} />
    </RequireRole>
  );
}
