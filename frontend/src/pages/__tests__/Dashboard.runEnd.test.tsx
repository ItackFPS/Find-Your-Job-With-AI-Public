// Issue #283: after a run ends, the Run button kept saying "Running…" until the next 5 s poll.
// The runner publishes the end event *before* it frees its slot (post-run work), so the server
// still answers `is_running: true` for a moment: one refetch on the event is not enough. The
// dashboard is checked every 0.5 s in that window only, then the 5 s poll resumes.

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { act, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import type { PipelineEvent, RunStats } from '../../api/client'
import { ToastProvider } from '../../components'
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

let liveEvent: PipelineEvent | null = null
vi.mock('../../hooks/usePipelineEvents', async importOriginal => ({
  ...await importOriginal<typeof import('../../hooks/usePipelineEvents')>(),
  usePipelineEvents: () => ({ connection: 'live', liveEvent, activity: [] }),
}))

const running = { latest_run: null, total_jobs_in_db: 0, is_running: true, current_run_id: 'r1' }
const released = { latest_run: null, total_jobs_in_db: 0, is_running: false, current_run_id: null }
const stats: RunStats = {
  collected: 3, validated: 3, deduplicated: 3, filtered: 2, scored: 2, semantically_matched: 2,
  personalized: 2, duration_seconds: 4, by_source: {}, by_country: {}, by_work_mode: {}, errors: [],
  profile_hash: '', model_name: '', scoring_config_hash: '', current_stage: 'personalize',
}
const ended: PipelineEvent = {
  type: 'pipeline.completed', run_id: 'r1', status: 'completed', stage: 'personalize',
  stats, timestamp: '2026-12-02T10:00:00Z', error: null,
}

const dashboardCalls = () => calls.filter(c => c === 'GET /dashboard').length

describe('Dashboard — end of a run (#283)', () => {
  let client: QueryClient
  const page = (): ReactElement => (
    <QueryClientProvider client={client}>
      <ToastProvider><MemoryRouter><Dashboard /></MemoryRouter></ToastProvider>
    </QueryClientProvider>
  )

  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    calls.length = 0
    liveEvent = null
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  })
  afterEach(() => vi.useRealTimers())

  it('keeps checking quickly until the server says the run is over', async () => {
    routes = { 'GET /dashboard': running }
    const { rerender } = render(page())
    expect(await screen.findByRole('button', { name: 'En cours…' })).toBeDisabled()
    expect(dashboardCalls()).toBe(1)

    // The end event arrives first; the runner is still doing its post-run work.
    const eventAt = Date.now()
    liveEvent = ended
    rerender(page())
    await waitFor(() => expect(dashboardCalls()).toBe(2))  // the immediate check: still running
    await act(async () => { await Promise.resolve() })
    expect(screen.getByRole('button', { name: 'En cours…' })).toBeDisabled()

    // The runner frees its slot: the next quick check sees it.
    routes = { 'GET /dashboard': released }
    await act(async () => { await vi.advanceTimersByTimeAsync(600) })
    await waitFor(() => expect(dashboardCalls()).toBeGreaterThanOrEqual(3))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'En cours…' })).toBeNull())
    expect(Date.now() - eventAt).toBeLessThan(2000)
  })

  it('keeps the 5 s poll when no run just ended', async () => {
    routes = { 'GET /dashboard': released }
    render(page())
    expect(await screen.findByRole('button', { name: 'Lancer la recherche' })).toBeEnabled()
    expect(calls).not.toContain('GET /collection/status')     // #344: no freeze to ask about
    expect(dashboardCalls()).toBe(1)

    await act(async () => { await vi.advanceTimersByTimeAsync(600) })
    expect(dashboardCalls()).toBe(1)
    await act(async () => { await vi.advanceTimersByTimeAsync(5000) })
    expect(dashboardCalls()).toBe(2)
    expect(calls).toContain('GET /hellowork/status')         // the HelloWork card is back (2026-12-08)
  })

  it('keeps the 5 s poll while another run holds the slot', async () => {
    routes = { 'GET /dashboard': { ...running, current_run_id: 'r2' } }
    const { rerender } = render(page())
    expect(await screen.findByRole('button', { name: 'En cours…' })).toBeDisabled()
    expect(dashboardCalls()).toBe(1)

    // r1's end event arrives while r2 is the run in progress: no quick checks for r1.
    liveEvent = ended
    rerender(page())
    await waitFor(() => expect(dashboardCalls()).toBe(2))  // the immediate check on the event
    await act(async () => { await vi.advanceTimersByTimeAsync(600) })
    expect(dashboardCalls()).toBe(2)
  })
})
