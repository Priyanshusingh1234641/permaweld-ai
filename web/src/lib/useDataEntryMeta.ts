import { useEffect, useState } from 'react'
import { apiGet } from './apiClient'

export interface DataEntryMeta {
  clients: string[]
  salesperson_options: string[]
  employee_options: string[]
  category_options: string[]
  states: string[]
  payment_status_options: string[]
  po_status_options: string[]
  submission_status_options: string[]
  submission_mode_options: string[]
  payment_mode_options: string[]
}

const EMPTY_META: DataEntryMeta = {
  clients: [],
  salesperson_options: [],
  employee_options: [],
  category_options: [],
  states: [],
  payment_status_options: [],
  po_status_options: [],
  submission_status_options: [],
  submission_mode_options: [],
  payment_mode_options: [],
}

// Fetched once per Data Entry page mount and shared by every tab's form —
// backs every dropdown (client, salesperson, employee, category, state,
// status/mode) so they match login_dashboard.py's hard-coded option lists.
export function useDataEntryMeta() {
  const [meta, setMeta] = useState<DataEntryMeta>(EMPTY_META)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    apiGet<DataEntryMeta>('/api/data-entry/meta')
      .then(setMeta)
      .finally(() => setLoading(false))
  }, [])

  return { meta, loading }
}
