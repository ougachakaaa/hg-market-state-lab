import { useCallback, useRef } from 'react'
import type { WorkspaceDestination } from './routeInventory'

const runPath = '/backtesting/futures-roll-long'

type Navigate = (path: WorkspaceDestination, replace?: boolean, runId?: string) => void

// Mount only within ProductionWorkspace: its authentication lifetime owns memory.
export function useRunNavigation(navigate: Navigate) {
  const identity = useRef<string | undefined>(undefined)
  return useCallback((next: WorkspaceDestination, replace = false) => {
    const current = new URL(window.location.href)
    // Features write accepted identities through History API without rerendering
    // Application. Sample the URL at the navigation boundary, never a render snapshot.
    if (current.pathname === runPath) identity.current = current.searchParams.get('run_id') || undefined
    navigate(next, replace, next === runPath ? identity.current : undefined)
  }, [navigate])
}
