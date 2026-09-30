export function TopBar({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div className="mb-6 border-b border-neutral-200/80 pb-5">
      <h2 className="font-display text-2xl font-semibold tracking-tight text-neutral-900">{title}</h2>
      {subtitle && <p className="mt-1.5 text-sm text-neutral-500">{subtitle}</p>}
    </div>
  )
}
