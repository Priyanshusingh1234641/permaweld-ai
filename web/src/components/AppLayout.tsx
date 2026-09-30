import { Outlet, useLocation } from 'react-router-dom'
import { Sidebar } from './Sidebar'

export function AppLayout() {
  const location = useLocation()
  return (
    <div className="flex h-screen bg-neutral-50">
      <Sidebar />
      <main className="flex-1 overflow-y-auto p-8">
        <div key={location.pathname} className="animate-page-in mx-auto max-w-[1600px]">
          <Outlet />
        </div>
      </main>
    </div>
  )
}
