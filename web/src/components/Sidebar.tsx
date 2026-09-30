import {
  AlertTriangle,
  BarChart3,
  ClipboardList,
  FileBarChart,
  FileScan,
  FileSpreadsheet,
  FileText,
  Landmark,
  LayoutDashboard,
  LineChart,
  LogOut,
  BrainCircuit,
  Mail,
  MapPin,
  MessageCircleQuestion,
  Package,
  PackageSearch,
  Presentation,
  Receipt,
  RefreshCw,
  CalendarCheck,
  Settings as SettingsIcon,
  Shield,
  Sparkles,
  TrendingUp,
  Users,
  Wallet,
  Wifi,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { apiGet, apiPost } from '../lib/apiClient'
import { useAuthStore } from '../store/authStore'

// `roles` mirrors the old Streamlit app's per-desk sidebar (login_dashboard.py
// pages_map) — omitting `roles` means every desk can see the item.
const navItems = [
  { to: '/overview', label: 'Overview', icon: LayoutDashboard, roles: ['md'] },
  { to: '/command-center', label: 'AI Command Center', icon: BrainCircuit, roles: ['md'] },
  { to: '/sales', label: 'Sales', icon: TrendingUp, roles: ['md', 'desk1'] },
  { to: '/tender', label: 'Tender', icon: ClipboardList, roles: ['md', 'desk2'] },
  { to: '/accounts', label: 'Accounts', icon: Wallet, roles: ['md', 'desk3'] },
  { to: '/stock', label: 'Stock Intelligence', icon: Package, roles: ['md', 'desk4'] },
  { to: '/tally', label: 'Tally Intelligence', icon: Landmark, roles: ['md'] },
  { to: '/tally-connect', label: 'Tally Connect', icon: Wifi, roles: ['md'] },
  { to: '/live-sync', label: 'Live Sync', icon: RefreshCw, roles: ['md'] },
  { to: '/alerts', label: 'Alerts', icon: AlertTriangle },
  { to: '/predictions', label: 'Predictions', icon: Sparkles, roles: ['md'] },
  { to: '/analytics', label: 'Analytics', icon: BarChart3, roles: ['md'] },
  { to: '/forecasting', label: 'Forecasting', icon: LineChart, roles: ['md'] },
  { to: '/import-planning', label: 'Import Planning', icon: PackageSearch, roles: ['md'] },
  { to: '/quarter-validation', label: 'Quarter Validation', icon: CalendarCheck, roles: ['md'] },
  { to: '/quotation', label: 'Quotation', icon: FileText, roles: ['md', 'desk1', 'desk2'] },
  { to: '/invoices', label: 'Invoices', icon: Receipt, roles: ['md', 'desk1'] },
  { to: '/client-profile', label: 'Client Profile', icon: Users, roles: ['md'] },
  { to: '/visit-tracker', label: 'Visit Tracker', icon: MapPin, roles: ['md', 'desk1'] },
  { to: '/data-entry', label: 'Data Entry', icon: FileSpreadsheet },
  { to: '/reports', label: 'Reports', icon: FileBarChart, roles: ['md'] },
  { to: '/presentation', label: 'Presentation Maker', icon: Presentation, roles: ['md'] },
  { to: '/doc-reader', label: 'Doc Reader', icon: FileScan, roles: ['md', 'desk1', 'desk2', 'desk3'] },
  { to: '/gmail', label: 'Gmail', icon: Mail, roles: ['md', 'desk1', 'desk2', 'desk3'] },
  { to: '/search', label: 'AI Assistant', icon: MessageCircleQuestion, roles: ['md', 'desk1', 'desk2', 'desk3'] },
]

const mdOnlyItems = [
  { to: '/admin', label: 'Admin', icon: Shield },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
]

function navLinkClass({ isActive }: { isActive: boolean }) {
  return `group relative flex items-center gap-3 rounded-lg py-2.5 pl-4 pr-3 text-sm transition-all duration-200 ${
    isActive
      ? 'bg-white/10 text-brand-mint shadow-sm'
      : 'text-white/60 hover:translate-x-0.5 hover:bg-white/5 hover:text-white/90'
  }`
}

function initials(name?: string) {
  if (!name) return '?'
  return name
    .split(' ')
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('')
}

export function Sidebar() {
  const user = useAuthStore((s) => s.user)
  const clearSession = useAuthStore((s) => s.clearSession)
  const navigate = useNavigate()
  const [unreadNotifs, setUnreadNotifs] = useState(0)

  async function handleLogout() {
    await apiPost('/api/auth/logout')
    clearSession()
    navigate('/login')
  }

  useEffect(() => {
    if (!user) return
    function poll() {
      apiGet<{ count: number }>('/api/alerts/notifications/unread-count')
        .then((r) => setUnreadNotifs(r.count))
        .catch(() => {})
    }
    poll()
    const id = setInterval(poll, 60_000)
    return () => clearInterval(id)
  }, [user])

  return (
    <aside className="brand-sidebar-gradient relative flex h-screen w-64 flex-col text-white shadow-2xl">
      <div className="flex items-center gap-3 px-6 py-6">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-white/95 p-1 shadow-[0_0_16px_rgba(251,191,36,0.3)]">
          <img src="/permaweld_logo.png" alt="Permaweld" className="h-full w-full object-contain" />
        </div>
        <div className="min-w-0">
          <h1 className="font-display truncate text-lg font-semibold tracking-tight text-white">Permaweld AI</h1>
          <p className="text-[0.65rem] uppercase tracking-wider text-brand-mint/70">Intelligence Dashboard</p>
        </div>
      </div>

      <div className="mx-3 mb-3 flex items-center gap-3 rounded-xl border border-white/10 bg-white/5 px-3 py-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-brand-mint/15 text-xs font-semibold text-brand-mint">
          {initials(user?.name)}
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-white/90">{user?.name}</p>
          <p className="truncate text-xs text-white/45">{user?.role === 'md' ? 'All Desks' : user?.role}</p>
        </div>
      </div>

      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3">
        {navItems
          .filter((item) => !item.roles || item.roles.includes(user?.role ?? ''))
          .map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={navLinkClass}>
            {({ isActive }) => (
              <>
                <span
                  className={`absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-full bg-brand-mint transition-all duration-200 ${
                    isActive ? 'opacity-100' : 'opacity-0'
                  }`}
                />
                <Icon size={17} strokeWidth={isActive ? 2.25 : 1.75} />
                <span className="truncate">{label}</span>
                {to === '/alerts' && unreadNotifs > 0 && (
                  <span className="ml-auto flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 text-[0.65rem] font-semibold text-white">
                    {unreadNotifs}
                  </span>
                )}
              </>
            )}
          </NavLink>
        ))}
        {user?.role === 'md' && (
          <>
            <div className="mx-1 my-3 h-px bg-gradient-to-r from-white/15 via-white/5 to-transparent" />
            {mdOnlyItems.map(({ to, label, icon: Icon }) => (
              <NavLink key={to} to={to} className={navLinkClass}>
                {({ isActive }) => (
                  <>
                    <span
                      className={`absolute left-0 top-1/2 h-4 w-[3px] -translate-y-1/2 rounded-full bg-brand-mint transition-all duration-200 ${
                        isActive ? 'opacity-100' : 'opacity-0'
                      }`}
                    />
                    <Icon size={17} strokeWidth={isActive ? 2.25 : 1.75} />
                    <span className="truncate">{label}</span>
                  </>
                )}
              </NavLink>
            ))}
          </>
        )}
      </nav>
      <div className="px-3 pb-6 pt-2">
        <div className="mb-2 h-px bg-gradient-to-r from-white/10 via-white/5 to-transparent" />
        <button
          onClick={handleLogout}
          className="flex w-full items-center gap-3 rounded-lg px-4 py-2.5 text-sm text-white/60 transition-all duration-200 hover:bg-red-500/10 hover:text-red-300"
        >
          <LogOut size={17} strokeWidth={1.75} />
          Logout
        </button>
      </div>
    </aside>
  )
}
