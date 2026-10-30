"use client";
import { usePageHeader } from "@/hooks/use-page-header";
import { useAutomationHealth } from "@/hooks/use-automation-health";
import { useAutomationStatus } from "@/hooks/use-automation-status";
import { RequireRole } from "@/components/shared/auth-guard";
import { CardSkeleton, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent } from "@/components/ui/card";
import { HealthBadge } from "@/components/ui/badge";
import { AgentCard } from "@/components/agents/agent-card";
import { extractAgentDetails } from "@/lib/api/agents";

function AiCommandCenterContent() {
  usePageHeader("AI Command Center", "Agent registry, health, and capabilities — sourced directly from the Agent Core");
  const health = useAutomationHealth();
  const status = useAutomationStatus();

  if (health.isLoading) {
    return (
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <CardSkeleton key={i} />
        ))}
      </div>
    );
  }

  if (health.isError || !health.data) {
    return <ErrorState description="Could not load the agent registry." onRetry={() => health.refetch()} />;
  }

  const registry = health.data.components.agent_registry;
  const agents = extractAgentDetails(health.data);
  const breakers = status.data?.circuit_breakers ?? {};

  return (
    // UI-match pass (app-wide rollout, batch 5) — same `.ai-workspace`
    // token scope as the other named pages. Purely a token-cascade
    // change; agent registry/health data below is untouched.
    <div className="ai-workspace space-y-6 rounded-[var(--radius-card)] bg-background p-4 lg:p-6">
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Registry Status</p>
            <div className="mt-2 flex items-center gap-2">
              <HealthBadge status={registry.status} />
              <span className="text-sm text-muted-foreground">{agents.length} agents registered</span>
            </div>
          </div>
          {registry.details.missing_expected_agents && registry.details.missing_expected_agents.length > 0 && (
            <p className="text-xs text-warning">Missing: {registry.details.missing_expected_agents.join(", ")}</p>
          )}
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {agents.map((agent) => (
          <AgentCard key={agent.agent_id} agent={agent} breaker={breakers[agent.agent_id]} />
        ))}
      </div>
    </div>
  );
}

export default function AiCommandCenterPage() {
  return (
    <RequireRole allow={["md"]}>
      <AiCommandCenterContent />
    </RequireRole>
  );
}
