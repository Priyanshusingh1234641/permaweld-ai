import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge, CircuitBadge } from "@/components/ui/badge";
import type { AgentDetail } from "@/types/health";
import type { CircuitBreakerState } from "@/types/automation";

export function AgentCard({ agent, breaker }: { agent: AgentDetail; breaker?: CircuitBreakerState }) {
  return (
    <Link href={`/agents/${agent.agent_id}`}>
      {/* Visual acceptance audit — hover:shadow-popover was a pre-existing,
          silent no-op: .shadow-popover is a plain, UNLAYERED CSS class
          (not a Tailwind utility), and unlayered CSS always beats
          Tailwind's @layer utilities regardless of specificity
          (confirmed live via computed style — see metric-card.tsx's full
          diagnosis). Fixed with the arbitrary-value form plus Tailwind's
          trailing `!important` modifier. */}
      <Card className="h-full transition-shadow hover:shadow-[var(--shadow-popover)]!">
        <CardContent className="flex h-full flex-col gap-3 p-5">
          <div className="flex items-start justify-between">
            <div>
              <p className="font-display text-sm font-semibold text-foreground">{agent.agent_name}</p>
              <p className="mt-0.5 font-mono text-xs text-muted-foreground">{agent.agent_id}</p>
            </div>
            <ChevronRight className="size-4 text-muted-foreground" />
          </div>

          <p className="line-clamp-2 flex-1 text-xs text-muted-foreground">{agent.description}</p>

          <div className="flex flex-wrap gap-1.5">
            {breaker ? (
              <CircuitBadge state={breaker.state} />
            ) : (
              <Badge variant="success">CLOSED</Badge>
            )}
            {agent.capabilities ? (
              <Badge variant="neutral">{agent.capabilities.length} capabilities</Badge>
            ) : (
              <Badge variant="neutral">capabilities not exposed</Badge>
            )}
          </div>
        </CardContent>
      </Card>
    </Link>
  );
}
