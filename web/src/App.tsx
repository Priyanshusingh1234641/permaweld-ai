import { useEffect, useState } from 'react'
import { Navigate, Route, BrowserRouter as Router, Routes } from 'react-router-dom'
import { AppLayout } from './components/AppLayout'
import { ProtectedRoute } from './components/ProtectedRoute'
import { RoleRoute } from './components/RoleRoute'
import { Accounts } from './pages/Accounts'
import { Admin } from './pages/Admin'
import { Alerts } from './pages/Alerts'
import { Analytics } from './pages/Analytics'
import { ClientProfile } from './pages/ClientProfile'
import { CommandCenter } from './pages/CommandCenter'
import { DataEntry } from './pages/DataEntry'
import { DocReader } from './pages/DocReader'
import { Forecasting } from './pages/Forecasting'
import { Gmail } from './pages/Gmail'
import { GlobalSearch } from './pages/GlobalSearch'
import { ImportPlanning } from './pages/ImportPlanning'
import { Invoices } from './pages/Invoices'
import { LiveSync } from './pages/LiveSync'
import { Login } from './pages/Login'
import { Overview } from './pages/Overview'
import { PresentationMaker } from './pages/PresentationMaker'
import { Predictions } from './pages/Predictions'
import { QuarterValidation } from './pages/QuarterValidation'
import { Quotation } from './pages/Quotation'
import { Reports } from './pages/Reports'
import { Sales } from './pages/Sales'
import { Settings } from './pages/Settings'
import { StockIntelligence } from './pages/StockIntelligence'
import { Tally } from './pages/Tally'
import { TallyConnect } from './pages/TallyConnect'
import { Tender } from './pages/Tender'
import { VisitTracker } from './pages/VisitTracker'
import { useAuthStore } from './store/authStore'

function App() {
  const setSession = useAuthStore((s) => s.setSession)
  const [bootstrapped, setBootstrapped] = useState(false)

  useEffect(() => {
    // Restore the session from the httpOnly refresh cookie on a hard page load
    // (the access token itself only ever lives in memory).
    fetch('/api/auth/refresh', { method: 'POST', credentials: 'include' })
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setSession(data.accessToken, data.user)
      })
      .finally(() => setBootstrapped(true))
  }, [setSession])

  if (!bootstrapped) return null

  return (
    <Router>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route
          element={
            <ProtectedRoute>
              <AppLayout />
            </ProtectedRoute>
          }
        >
          <Route path="/overview" element={<RoleRoute allow={['md']}><Overview /></RoleRoute>} />
          <Route path="/command-center" element={<RoleRoute allow={['md']}><CommandCenter /></RoleRoute>} />
          <Route path="/sales" element={<RoleRoute allow={['md', 'desk1']}><Sales /></RoleRoute>} />
          <Route path="/tender" element={<RoleRoute allow={['md', 'desk2']}><Tender /></RoleRoute>} />
          <Route path="/accounts" element={<RoleRoute allow={['md', 'desk3']}><Accounts /></RoleRoute>} />
          <Route path="/stock" element={<RoleRoute allow={['md', 'desk4']}><StockIntelligence /></RoleRoute>} />
          <Route path="/tally" element={<RoleRoute allow={['md']}><Tally /></RoleRoute>} />
          <Route path="/tally-connect" element={<RoleRoute allow={['md']}><TallyConnect /></RoleRoute>} />
          <Route path="/live-sync" element={<RoleRoute allow={['md']}><LiveSync /></RoleRoute>} />
          <Route path="/alerts" element={<Alerts />} />
          <Route path="/predictions" element={<RoleRoute allow={['md']}><Predictions /></RoleRoute>} />
          <Route path="/analytics" element={<RoleRoute allow={['md']}><Analytics /></RoleRoute>} />
          <Route path="/forecasting" element={<RoleRoute allow={['md']}><Forecasting /></RoleRoute>} />
          <Route path="/import-planning" element={<RoleRoute allow={['md']}><ImportPlanning /></RoleRoute>} />
          <Route path="/quarter-validation" element={<RoleRoute allow={['md']}><QuarterValidation /></RoleRoute>} />
          <Route path="/quotation" element={<RoleRoute allow={['md', 'desk1', 'desk2']}><Quotation /></RoleRoute>} />
          <Route path="/invoices" element={<RoleRoute allow={['md', 'desk1']}><Invoices /></RoleRoute>} />
          <Route path="/client-profile" element={<RoleRoute allow={['md']}><ClientProfile /></RoleRoute>} />
          <Route path="/visit-tracker" element={<RoleRoute allow={['md', 'desk1']}><VisitTracker /></RoleRoute>} />
          <Route path="/data-entry" element={<DataEntry />} />
          <Route path="/reports" element={<RoleRoute allow={['md']}><Reports /></RoleRoute>} />
          <Route path="/presentation" element={<RoleRoute allow={['md']}><PresentationMaker /></RoleRoute>} />
          <Route path="/doc-reader" element={<RoleRoute allow={['md', 'desk1', 'desk2', 'desk3']}><DocReader /></RoleRoute>} />
          <Route path="/gmail" element={<RoleRoute allow={['md', 'desk1', 'desk2', 'desk3']}><Gmail /></RoleRoute>} />
          <Route path="/admin" element={<RoleRoute allow={['md']}><Admin /></RoleRoute>} />
          <Route path="/settings" element={<RoleRoute allow={['md']}><Settings /></RoleRoute>} />
          <Route path="/search" element={<RoleRoute allow={['md', 'desk1', 'desk2', 'desk3']}><GlobalSearch /></RoleRoute>} />
        </Route>
        <Route path="*" element={<Navigate to="/overview" replace />} />
      </Routes>
    </Router>
  )
}

export default App
