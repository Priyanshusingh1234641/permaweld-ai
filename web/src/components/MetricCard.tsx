import type { LucideIcon } from 'lucide-react'
import { cn } from '../lib/utils'

const variantGradients: Record<string, string> = {
  green: 'from-[#78350f] to-[#b45309]',
  blue: 'from-[#0c1445] to-[#1e3a8a]',
  orange: 'from-[#431407] to-[#9a3412]',
  red: 'from-[#2d0a0a] to-[#7f1d1d]',
}

const variantGlow: Record<string, string> = {
  green: 'group-hover:shadow-[0_8px_28px_-6px_rgba(251,191,36,0.35)]',
  blue: 'group-hover:shadow-[0_8px_28px_-6px_rgba(59,130,246,0.35)]',
  orange: 'group-hover:shadow-[0_8px_28px_-6px_rgba(251,146,60,0.35)]',
  red: 'group-hover:shadow-[0_8px_28px_-6px_rgba(248,113,113,0.35)]',
}

interface MetricCardProps {
  label: string
  value: string
  variant?: keyof typeof variantGradients
  delta?: string
  deltaDirection?: 'up' | 'down'
  icon?: LucideIcon
}

export function MetricCard({ label, value, variant = 'green', delta, deltaDirection, icon: Icon }: MetricCardProps) {
  return (
    <div
      className={cn(
        'group relative overflow-hidden rounded-2xl border border-white/10 bg-gradient-to-br p-5',
        'shadow-lg shadow-black/20 transition-all duration-300 hover:-translate-y-0.5',
        variantGradients[variant],
        variantGlow[variant]
      )}
    >
      <div className="pointer-events-none absolute -right-6 -top-10 h-28 w-28 rounded-full bg-white/[0.06] blur-2xl transition-opacity duration-300 group-hover:opacity-80" />
      <div className="relative flex items-start justify-between gap-3">
        <div className="text-[0.68rem] font-medium uppercase tracking-wider text-white/50">{label}</div>
        {Icon && (
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white/10">
            <Icon size={14} className="text-white/70" />
          </div>
        )}
      </div>
      <div className="font-display tabular-nums relative mt-1.5 text-2xl font-semibold text-white">{value}</div>
      {delta && (
        <div className={cn('relative mt-1.5 text-xs', deltaDirection === 'down' ? 'text-red-400' : 'text-green-400')}>
          {delta}
        </div>
      )}
    </div>
  )
}
