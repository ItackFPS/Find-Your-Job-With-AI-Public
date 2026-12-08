// Issue #345 F4: the Recherches history shows readable durations, no ids, and an interrupted run
// (recovered after its process died) as "Interrompue", in French, without a made-up duration.
import { beforeAll, describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { helloWorkScan, helloWorkStatus, pipelineRun, runStats } from '../../test/apiFixtures'
import Pipeline from '../Pipeline'

const RUN_ID = '3f2a9c1e-7b4d-4e8a-9c61-2d5e8f0a1b23'
const INTERRUPTED_ID = '9d8c7b6a-5f4e-4d3c-8b2a-1f0e9d8c7b6a'
const SCAN_ID = 'a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d'
const RUNNING_ID = '0b1c2d3e-4f5a-4b6c-8d7e-9f0a1b2c3d4e'
const live: { running: boolean } = { running: false }

const runs = [
  { ...pipelineRun, id: RUN_ID, started_at: '2026-11-20T08:00:00Z', completed_at: '2026-11-20T10:19:00Z',
    stats: { ...runStats, duration_seconds: 8000 } },
  { ...pipelineRun, id: INTERRUPTED_ID, status: 'failed', started_at: '2026-11-19T08:00:00Z',
    completed_at: '2026-11-21T09:00:00Z',
    error: 'Run interrupted: owning process is no longer running and no recent heartbeat was recorded.',
    stats: { ...runStats, duration_seconds: 0 } },
]

vi.mock('axios', () => {
  const answer = async (url: string) => {
    const p = url.replace(/^\/api/, '').split('?')[0]
    const running = { ...pipelineRun, id: RUNNING_ID, status: 'running', completed_at: null }
    if (p === '/pipeline/runs') return { data: live.running ? [running, ...runs] : runs }
    if (p === `/pipeline/runs/${RUNNING_ID}`) return { data: running }
    if (p === '/hellowork/status') return { data: helloWorkStatus }
    if (p === '/hellowork/scans') return { data: [{ ...helloWorkScan, id: SCAN_ID }] }
    return { data: [] }
  }
  const client = { get: answer, post: answer, put: answer, patch: answer, delete: answer }
  return { default: { create: () => client } }
})

beforeAll(() => {
  vi.stubGlobal('EventSource', class { close() {} addEventListener() {} removeEventListener() {} })
})

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><Pipeline /></MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('Recherches history', () => {
  it('shows readable durations and no run or scan id', async () => {
    const { container } = renderPage()
    await screen.findByText('2 h 19 min')
    await waitFor(() => expect(container.textContent).toContain('18 min'))
    expect(container.textContent).not.toContain(RUN_ID)
    expect(container.textContent).not.toContain(INTERRUPTED_ID)
    expect(container.textContent).not.toContain(SCAN_ID)
  })

  it('shows an interrupted run as "Interrompue", with no duration and a French reason', async () => {
    const { container } = renderPage()
    await screen.findByText('Interrompue')
    // Its wall clock (started 19 Nov, recovered 21 Nov: 49 h) is not a duration of the search.
    expect(container.textContent).not.toContain('49 h')
    fireEvent.click(screen.getByText('Interrompue'))
    expect(await screen.findByText(/^Recherche interrompue/)).toBeTruthy()
    expect(container.textContent).not.toContain('Run interrupted')
    expect(container.textContent).not.toContain('49 h')
  })

  it('does not show the id of the run in progress either', async () => {
    live.running = true
    try {
      const { container } = renderPage()
      await screen.findByText('2 h 19 min')
      // The run in progress is in the history list; its live view is on the Dashboard (2026-12-08).
      expect(screen.queryByText('Exécution en direct')).toBeNull()
      expect(container.textContent).not.toContain(RUNNING_ID)
    } finally {
      live.running = false
    }
  })
})
