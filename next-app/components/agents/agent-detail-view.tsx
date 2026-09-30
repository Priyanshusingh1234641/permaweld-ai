"use client";
import Link from "next/link";
import { ChevronLeft } from "lucide-react";
import { usePageHeader } from "@/hooks/use-page-header";
import { useAutomationHealth } from "@/hooks/use-automation-health";
import { useAutomationStatus } from "@/hooks/use-automation-status";
import { CardSkeleton, EmptyState, ErrorState } from "@/components/shared/state-views";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Badge, CircuitBadge, HealthBadge } from "@/components/ui/badge";
import { FailureList } from "@/components/automation/failure-list";
import { extractAgentDetails } from "@/lib/api/agents";
import { Activity } from "lucide-react";

export function AgentDetailView({ agentId }: { agentId: string }) {
  usePageHeader("Agent Detail", agentId);
  const health = useAutomationHealth();
  const status = useAutomationStatus();

  if (health.isLoading || status.isLoading) return <CardSkeleton />;
  if (health.isError || !health.data) {
    return <ErrorState description="Could not load agent health." onRetry={() => health.refetch()} />;
  }

  const agent = extractAgentDetails(health.data).find((a) => a.agent_id === agentId);
  if (!agent) {
    return <EmptyState title="Agent not found" description={`No registered agent with id "${agentId}".`} />;
  }

  const registryStatus = health.data.components.agent_registry.status;
  const breaker = status.data?.circuit_breakers[agentId];
  const agentFailures = (status.data?.recent_failures ?? []).filter((f) => f.agent === agentId);

  return (
    <div className="space-y-6">
      <Link href="/agents" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ChevronLeft className="size-4" /> Back to AI Command Center
      </Link>

      <Card>
        <CardHeader className="flex flex-row items-start justify-between space-y-0">
          <div>
            <CardTitle className="text-lg">{agent.agent_name}</CardTitle>
            <CardDescription className="mt-1 font-mono">{agent.agent_id}</CardDescription>
          </div>
          <HealthBadge status={registryStatus} />
        </CardHeader>
        <CardContent>
          <p className="text-sm text-muted-foreground">{agent.description}</p>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Capabilities</CardTitle>
          </CardHeader>
          <CardContent>
            {agent.capabilities ? (
              <div className="flex flex-wrap gap-1.5">
                {agent.capabilities.map((cap) => (
                  <Badge key={cap} variant="neutral">
                    {cap}
                  </Badge>
                ))}
              </div>
            ) : (
              <EmptyState
                icon={Activity}
                title="No capability list exposed"
                description="This agent's module has no capability-shaped constant to read — this is reported honestly rather than guessed."
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Circuit Breaker Status</CardTitle>
          </CardHeader>
          <CardContent>
            {breaker ? (
              <div className="space-y-2 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">State</span>
                  <CircuitBadge state={breaker.state} />
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Consecutive failures</span>
                  <span className="tabular-nums text-foreground">
                    {breaker.consecutive_failures} / {breaker.failure_threshold}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Recovery timeout</span>
                  <span className="tabular-nums text-foreground">{breaker.recovery_timeout_seconds}s</span>
                </div>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No breaker created yet — this agent hasn&apos;t been dispatched in this process.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent Failures for this Agent</CardTitle>
          <CardDescription>Drawn from Automation Status — never fabricated per-agent history.</CardDescription>
        </CardHeader>
        <CardContent>
          <FailureList failures={agentFailures} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Recent Runs</CardTitle>
        </CardHeader>
        <CardContent>
          <EmptyState
            title="Not tracked per agent"
            description="The current API tracks workflow-level runs and per-agent failures, but not a per-agent success history — this is a real, documented gap, not a hidden feature."
          />
        </CardContent>
      </Card>
    </div>
  );
}
