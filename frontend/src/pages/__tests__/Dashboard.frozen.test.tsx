// Issue #279: with no run yet, the empty state's "Run the pipeline" link stayed clickable while
// collection was frozen; the backend refused the run (409) and the page reported "already running".
// While a run cannot start, the empty state shows plain text (the freeze notice sits above it).

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Dashboard from '../Dashboard'

const calls: string[] = []
let routes: Record<string, unknown> = {}

const path = (url: string) => url.replace(/^\/api/, '').split('?')[0]
const respond = (method: string) => async (url: string) => {
  calls.push(`${method} ${path(url)}`)
  const key = `${method} ${path(url)}`
  if (key in routes) return { data: routes[key] }
  return Promise.reject(Object.assign(new Error('fail'), { response: { status: 404 } }))
}

vi.mock('axios', () => {
  const client = {
    get: (url: string) => respond('GET')(url),
    post: (url: string) => respond('POST')(url),
    put: (url: string) => respond('PUT')(url),
    patch: (url: string) => respond('PATCH')(url),
  }
  return { default: { create: () => client } }
})

vi.mock('../../hooks/usePipelineEvents', async importOriginal => ({
  ...await importOriginal<typeof import('../../hooks/usePipelineEvents')>(),
  usePipelineEvents: () => ({ connection: 'live', liveEvent: null, activity: [] }),
}))

const noRuns = { latest_run: null, total_jobs_in_db: 0, is_running: false, current_run_id: null }
const collection = (frozen: boolean) => ({
  frozen, since: null, reason: 'frozen',
  collectors: [{ type: 'hellowork', validated: true, reactivated_at: null, allowed: !frozen }],
})

const page = () => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><Dashboard /></MemoryRouter>
  </QueryClientProvider>
)

describe('Dashboard — empty state while collection is frozen (#279)', () => {
  beforeEach(() => { calls.length = 0 })

  it('shows no run link and never starts a run', async () => {
    routes = { 'GET /dashboard': noRuns, 'GET /collection/status': collection(true) }
    render(page())
    expect(await screen.findByText(/Aucune recherche pour l’instant\./)).toBeTruthy()
    await waitFor(() => expect(screen.getByRole('button', { name: 'Collecte en pause' })).toBeDisabled())
    expect(screen.queryByRole('button', { name: 'Lancez la recherche' })).toBeNull()
    await userEvent.click(screen.getByText('Lancez la recherche'))
    expect(calls.filter(c => c.startsWith('POST'))).toEqual([])
  })

  it('keeps the run link when collection is allowed', async () => {
    routes = { 'GET /dashboard': noRuns, 'GET /collection/status': collection(false) }
    render(page())
    await waitFor(() => expect(screen.getByRole('button', { name: 'Lancez la recherche' })).toBeEnabled())
  })

  it('disables the HelloWork Scan now while that collector is frozen', async () => {
    const hellowork = { enabled: true, is_scanning: false, state: 'idle', progress: null, last_scan: null }
    routes = {
      'GET /dashboard': noRuns, 'GET /hellowork/status': hellowork, 'GET /hellowork/scans': [],
      // Only HelloWork is frozen: the per-collector entry decides, not the global flag.
      'GET /collection/status': { ...collection(true), frozen: false },
    }
    render(page())
    await waitFor(() => expect(screen.getByRole('button', { name: 'Lancer la collecte' })).toBeDisabled())
  })
})
