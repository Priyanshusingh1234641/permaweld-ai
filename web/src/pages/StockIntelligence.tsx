import { useEffect, useState } from 'react'
import { MetricCard } from '../components/MetricCard'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'
import { CAT_COLORS, CAT_ICONS, DEFAULT_CAT_COLOR } from '../theme/catColors'

interface SubCategory {
  count: number
  balance: number
}

interface CategorySummary {
  count: number
  total_bal: number
  out_of_stock: number
  sub_categories: Record<string, SubCategory>
}

interface StockSummary {
  total_products: number
  total_value: number
  low_stock: number
  out_of_stock: number
  categories: Record<string, CategorySummary>
}

export function StockIntelligence() {
  const [data, setData] = useState<StockSummary | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiGet<StockSummary>('/api/stock/summary')
      .then(setData)
      .finally(() => setLoading(false))
  }, [])

  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <TopBar title="Stock Intelligence" subtitle="Live product balances across all categories" />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <MetricCard label="Total Products" value={data.total_products.toLocaleString('en-IN')} variant="green" />
        <MetricCard label="Low Stock" value={`${data.low_stock} products`} variant="orange" />
        <MetricCard label="Out of Stock" value={`${data.out_of_stock} products`} variant={data.out_of_stock > 0 ? 'red' : 'green'} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2">
        {Object.entries(data.categories).map(([cat, info]) => {
          const colors = CAT_COLORS[cat] ?? DEFAULT_CAT_COLOR
          const icon = CAT_ICONS[cat] ?? '📦'
          return (
            <div
              key={cat}
              className="rounded-2xl border-2 p-5"
              style={{ backgroundColor: colors.bg, borderColor: colors.border }}
            >
              <div className="flex items-center justify-between">
                <h3 className="font-display text-lg font-semibold" style={{ color: colors.dark }}>
                  {icon} {cat}
                </h3>
                <span className="text-xs" style={{ color: colors.dark }}>
                  {info.count} products
                </span>
              </div>
              <p className="mt-2 text-2xl font-semibold" style={{ color: colors.dark }}>
                {info.total_bal.toLocaleString('en-IN')} units
              </p>
              {info.out_of_stock > 0 && (
                <p className="mt-1 text-xs font-medium text-red-700">{info.out_of_stock} out of stock</p>
              )}
              <div className="mt-3 space-y-1">
                {Object.entries(info.sub_categories).map(([sc, sub]) => (
                  <div key={sc} className="flex justify-between text-xs" style={{ color: colors.dark }}>
                    <span>{sc}</span>
                    <span>
                      {sub.count} items · {sub.balance.toLocaleString('en-IN')} units
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
