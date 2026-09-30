import { Card, CardContent } from "@/components/ui/card";
import { HealthBadge } from "@/components/ui/badge";
import type { ComponentHealth } from "@/types/health";

const LABELS: Record<string, string> = {
  agent_registry: "Agent Registry",
  event_router: "Event Router",
  multi_agent_orchestrator: "Multi-Agent Orchestrator",
  approval_engine: "Approval Engine",
  safe_action_framework: "Safe Action Framework",
  activity_logging: "Activity Logging",
};

export function ComponentHealthGrid({ components }: { components: Record<string, ComponentHealth> }) {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {Object.entries(components).map(([key, health]) => (
        <Card key={key}>
          <CardContent className="flex items-center justify-between p-4">
            <div>
              <p className="text-sm font-medium text-foreground">{LABELS[key] ?? key}</p>
              {health.errors.length > 0 && (
                <p className="mt-0.5 text-xs text-danger">{health.errors[0]}</p>
              )}
            </div>
            <HealthBadge status={health.status} />
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
