import { useEffect, useState } from 'react'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '../components/Tabs'
import { TopBar } from '../components/TopBar'
import { apiGet, apiPost } from '../lib/apiClient'
import { cn } from '../lib/utils'
import { useAuthStore } from '../store/authStore'

interface Alert {
  priority: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW'
  message: string
  client?: string
  amount?: number
}

interface AlertsData {
  groups: { outstanding: Alert[]; billing: Alert[]; stock: Alert[]; tender: Alert[] }
  critical_count: number
  high_count: number
  total_count: number
}

const PRIORITY_STYLE: Record<string, string> = {
  CRITICAL: 'border-red-300 bg-red-50 text-red-800',
  HIGH: 'border-orange-300 bg-orange-50 text-orange-800',
  MEDIUM: 'border-amber-200 bg-amber-50 text-amber-800',
  LOW: 'border-neutral-200 bg-neutral-50 text-neutral-700',
}

function AlertGroup({ title, alerts }: { title: string; alerts: Alert[] }) {
  if (alerts.length === 0) return null
  return (
    <div className="mb-6">
      <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">{title}</h3>
      <div className="space-y-2">
        {alerts.map((a, i) => (
          <div key={i} className={cn('rounded-lg border px-4 py-2.5 text-sm', PRIORITY_STYLE[a.priority])}>
            <span className="mr-2 rounded-full bg-white/60 px-2 py-0.5 text-xs font-semibold">{a.priority}</span>
            {a.message}
          </div>
        ))}
      </div>
    </div>
  )
}

interface CrossNotif {
  id: string
  from_desk: string
  to_desks: string[]
  type: string
  title: string
  message: string
  created_at: string
  read_by: string[]
}

const DESK_LABELS: Record<string, string> = {
  desk1: 'Desk 1 — Sales',
  desk2: 'Desk 2 — Tender',
  desk3: 'Desk 3 — Accounts',
  desk4: 'Desk 4 — Stock',
  md: 'MD',
}

const NOTIF_TYPE_STYLE: Record<string, string> = {
  tender_won: 'border-green-300 bg-green-50 text-green-800',
  tender_won_accounts: 'border-green-300 bg-green-50 text-green-800',
  tender_lost: 'border-red-300 bg-red-50 text-red-800',
  sale_dispatch: 'border-amber-200 bg-amber-50 text-amber-800',
  outstanding_followup: 'border-red-300 bg-red-50 text-red-800',
  low_stock: 'border-amber-200 bg-amber-50 text-amber-800',
}

function NotifCard({ notif, unread, onMarkRead }: { notif: CrossNotif; unread: boolean; onMarkRead: (id: string) => void }) {
  return (
    <div className={cn('rounded-lg border px-4 py-3 text-sm', NOTIF_TYPE_STYLE[notif.type] ?? 'border-neutral-200 bg-neutral-50 text-neutral-700')}>
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="font-semibold">
            {unread && <span className="mr-1.5 inline-block h-2 w-2 rounded-full bg-red-500 align-middle" />}
            {notif.title}
          </p>
          <p className="mt-1 text-neutral-700">{notif.message}</p>
          <p className="mt-1.5 text-xs text-neutral-500">
            From: {DESK_LABELS[notif.from_desk] ?? notif.from_desk} | {notif.created_at}
          </p>
        </div>
        {unread && (
          <button
            onClick={() => onMarkRead(notif.id)}
            className="shrink-0 rounded-lg border border-neutral-300 bg-white px-3 py-1 text-xs font-medium text-neutral-600 hover:bg-neutral-100"
          >
            Mark as Read
          </button>
        )}
      </div>
    </div>
  )
}

function CrossDeskNotifications() {
  const role = useAuthStore((s) => s.user?.role)
  const [data, setData] = useState<{ unread: CrossNotif[]; all: CrossNotif[] } | null>(null)

  function refresh() {
    apiGet<{ unread: CrossNotif[]; all: CrossNotif[] }>('/api/alerts/notifications').then(setData)
  }
  useEffect(refresh, [])

  async function handleMarkRead(id: string) {
    await apiPost(`/api/alerts/notifications/${id}/read`)
    refresh()
  }

  if (!data) return null

  return (
    <div className="mb-8">
      <h3 className="font-display mb-2 text-sm font-semibold text-neutral-700">Cross-Desk Notifications</h3>
      {data.all.length === 0 ? (
        <p className="text-sm text-neutral-500">No cross-desk notifications yet.</p>
      ) : (
        <Tabs defaultValue="unread">
          <TabsList>
            <TabsTrigger value="unread">Unread ({data.unread.length})</TabsTrigger>
            <TabsTrigger value="all">All ({data.all.length})</TabsTrigger>
          </TabsList>
          <TabsContent value="unread">
            {data.unread.length === 0 ? (
              <p className="text-sm text-green-700">All notifications have been read!</p>
            ) : (
              <div className="space-y-2">
                {data.unread.map((n) => (
                  <NotifCard key={n.id} notif={n} unread onMarkRead={handleMarkRead} />
                ))}
              </div>
            )}
          </TabsContent>
          <TabsContent value="all">
            <div className="space-y-2">
              {data.all.map((n) => (
                <NotifCard key={n.id} notif={n} unread={!n.read_by?.includes(role ?? '')} onMarkRead={handleMarkRead} />
              ))}
            </div>
          </TabsContent>
        </Tabs>
      )}
    </div>
  )
}

export function Alerts() {
  const [data, setData] = useState<AlertsData | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiGet<AlertsData>('/api/alerts')
      .then(setData)
      .finally(() => setLoading(false))
  }, [])

  if (loading || !data) return <p className="text-sm text-neutral-500">Loading…</p>

  return (
    <div>
      <TopBar title="Alerts" subtitle={`${data.critical_count} critical, ${data.high_count} high priority`} />
      <CrossDeskNotifications />
      {data.total_count === 0 ? (
        <p className="text-sm text-neutral-500">No active alerts — everything looks good.</p>
      ) : (
        <>
          <AlertGroup title="Outstanding" alerts={data.groups.outstanding} />
          <AlertGroup title="Billing" alerts={data.groups.billing} />
          <AlertGroup title="Stock" alerts={data.groups.stock} />
          <AlertGroup title="Tender" alerts={data.groups.tender} />
        </>
      )}
    </div>
  )
}
