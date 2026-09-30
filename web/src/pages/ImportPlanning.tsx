import { useEffect, useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet } from '../lib/apiClient'

function DataTable({ rows }: { rows: Record<string, unknown>[] }) {
  if (rows.length === 0) return <p className="text-sm text-neutral-500">No data available.</p>
  const columns = Object.keys(rows[0])
  return (
    <div className="overflow-x-auto rounded-xl border border-neutral-200">
      <table className="w-full text-left text-xs">
        <thead className="bg-brand-tint">
          <tr>
            {columns.map((c) => (
              <th key={c} className="px-3 py-2 font-medium text-neutral-600">{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, 100).map((row, i) => (
            <tr key={i} className="border-t border-neutral-100">
              {columns.map((c) => (
                <td key={c} className="px-3 py-1.5 text-neutral-700">{String(row[c] ?? '')}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function useRows(path: string) {
  const [rows, setRows] = useState<Record<string, unknown>[]>([])
  useEffect(() => {
    apiGet<{ rows: Record<string, unknown>[] }>(path).then((r) => setRows(r.rows))
  }, [path])
  return rows
}

function PlanTab() {
  const [budget, setBudget] = useState(2000000)
  const rows = useRows(`/api/import-planning/plan?budget_inr=${budget}`)
  return (
    <div>
      <label className="mb-3 block max-w-xs">
        <span className="mb-1 block text-xs font-medium text-neutral-600">Budget (Rs)</span>
        <input
          type="number"
          className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm"
          value={budget}
          onChange={(e) => setBudget(Number(e.target.value))}
        />
      </label>
      <DataTable rows={rows} />
    </div>
  )
}

function CapitalTab() {
  const [capital, setCapital] = useState(1000000)
  const [data, setData] = useState<any>(null)
  useEffect(() => {
    apiGet(`/api/import-planning/capital-allocation?available_capital=${capital}`).then(setData)
  }, [capital])

  return (
    <div>
      <label className="mb-3 block max-w-xs">
        <span className="mb-1 block text-xs font-medium text-neutral-600">Available Capital (Rs)</span>
        <input
          type="number"
          className="w-full rounded-lg border border-neutral-200 px-3 py-2 text-sm"
          value={capital}
          onChange={(e) => setCapital(Number(e.target.value))}
        />
      </label>
      {data && (
        <>
          <p className="mb-3 text-sm text-neutral-600">
            USD Rate: <b>₹{data.usd_rate}</b> — Budget: <b>${data.budget_usd?.toLocaleString('en-IN')}</b>
          </p>
          <DataTable rows={data.product_allocation ?? []} />
        </>
      )}
    </div>
  )
}

export function ImportPlanning() {
  const velocity = useRows('/api/import-planning/velocity')
  const aging = useRows('/api/import-planning/stock-aging')
  const fx = useRows('/api/import-planning/fx-impact')

  return (
    <div>
      <TopBar title="Import Planning" subtitle="Sales velocity, stock aging, import budgeting, and FX impact" />
      <Tabs defaultValue="plan">
        <TabsList>
          <TabsTrigger value="plan">Import Plan</TabsTrigger>
          <TabsTrigger value="capital">Capital Allocation</TabsTrigger>
          <TabsTrigger value="velocity">Sales Velocity</TabsTrigger>
          <TabsTrigger value="aging">Stock Aging</TabsTrigger>
          <TabsTrigger value="fx">FX Impact</TabsTrigger>
        </TabsList>
        <TabsContent value="plan">
          <PlanTab />
        </TabsContent>
        <TabsContent value="capital">
          <CapitalTab />
        </TabsContent>
        <TabsContent value="velocity">
          <DataTable rows={velocity} />
        </TabsContent>
        <TabsContent value="aging">
          <DataTable rows={aging} />
        </TabsContent>
        <TabsContent value="fx">
          <DataTable rows={fx} />
        </TabsContent>
      </Tabs>
    </div>
  )
}
