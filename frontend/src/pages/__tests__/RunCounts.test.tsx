// Issue #345 F1a: carried offers (issue #253, reported apart from `collected`) are part of what a
// run validated and accepted, so per-source and funnel counts include them: no "-810 rejected",
// no validation bar above 100 %. The live view moved from the Dashboard to Recherches (#345 F1b).
import { beforeAll, beforeEach, describe, it, expect, vi } from 'vitest'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import { pipelineRun, runStats } from '../../test/apiFixtures'
import type { PipelineEvent, PipelineRun } from '../../api/client'
import Pipeline from '../Pipeline'
import Dashboard from '../Dashboard'
import { ToastProvider } from '../../components'

const run: PipelineRun = {
  ...pipelineRun,
  stats: {
    ...runStats, collected: 11561, carried: 4370, validated: 15931, deduplicated: 15000,
    carried_by_source: { 'france-travail-web': 810, indeed: 3560 },
    by_source: {
      // nothing collected this time, its 810 stored offers carried and all accepted
      'france-travail-web': { collected: 0, accepted: 810, errors: 1, status: 'failed', reason: null },
      indeed: { collected: 11561, accepted: 9000, errors: 0, status: 'completed', reason: null },
    },
  },
}

vi.mock('axios', () => {
  const answer = async (url: string) => {
    const p = url.replace(/^\/api/, '').split('?')[0]
    if (p === '/dashboard') return { data: { latest_run: run, total_jobs_in_db: 16000, is_running: false, current_run_id: null } }
    if (p === '/pipeline/runs') return { data: [run] }
    return Promise.reject(Object.assign(new Error('not found'), { response: { status: 404 } }))
  }
  const client = { get: answer, post: answer, put: answer, patch: answer, delete: answer }
  return { default: { create: () => client } }
})

let liveEvent: PipelineEvent | null = null
vi.mock('../../hooks/usePipelineEvents', async importOriginal => ({
  ...await importOriginal<typeof import('../../hooks/usePipelineEvents')>(),
  usePipelineEvents: () => ({ connection: 'live', liveEvent, activity: [] }),
}))

// The run seen live at its last stage: every earlier stage row is done and shows its counts.
const watching: PipelineEvent = {
  type: 'pipeline.progress', run_id: run.id, status: 'running', stage: 'semantic',
  stats: run.stats, timestamp: '2026-10-20T09:30:00Z', error: null,
}

beforeAll(() => {
  vi.stubGlobal('EventSource', class { close() {} addEventListener() {} removeEventListener() {} })
})

function show(page: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><ToastProvider><MemoryRouter>{page}</MemoryRouter></ToastProvider></QueryClientProvider>)
}

const rowOf = (name: string) => screen.getAllByRole('row').find(r => within(r).queryByText(name) !== null)!
const cells = (row: HTMLElement) => within(row).getAllByRole('cell').map(c => c.textContent)

describe('run counts with carried offers', () => {
  beforeEach(() => { liveEvent = null })

  it('Dashboard live view: a source never shows a negative rejected count', async () => {
    liveEvent = watching
    show(<Dashboard />)
    await screen.findAllByText('france-travail-web')
    // Source, Collectées, Acceptées, Rejetées, Erreurs, ...
    expect(cells(rowOf('france-travail-web')).slice(1, 4)).toEqual(['0', '810', '0'])
    // 11,561 collected + 3,560 carried - 9,000 accepted
    expect(cells(rowOf('indeed')).slice(1, 4)).toEqual(['11561', '9000', '6121'])
    expect(document.body.textContent).not.toContain('-810')
  })

  it('Dashboard live view: validation reads 15,931 / 15,931, not 15,931 / 11,561', async () => {
    liveEvent = watching
    show(<Dashboard />)
    await screen.findAllByText('france-travail-web')
    expect(document.body.textContent).toContain(`${(15931).toLocaleString()} / ${(15931).toLocaleString()}`)
    expect(document.body.textContent).not.toContain(`${(15931).toLocaleString()} / ${(11561).toLocaleString()}`)
  })

  it('Recherches: the funnel stays within 100 % and the sources table shows what was carried', async () => {
    show(<Pipeline />)
    const toggle = await screen.findByText('▼')
    fireEvent.click(toggle)
    await waitFor(() => expect(screen.getAllByRole('progressbar').length).toBeGreaterThan(0))
    const over = screen.getAllByRole('progressbar').filter(b => Number(b.getAttribute('aria-valuenow')) > 100)
    expect(over.map(b => b.getAttribute('aria-label'))).toEqual([])
    expect(screen.getByRole('columnheader', { name: 'Reprises' })).toBeInTheDocument()
    expect(cells(rowOf('france-travail-web')).slice(1, 4)).toEqual(['0', '810', '810'])
    expect(cells(rowOf('indeed')).slice(1, 4)).toEqual(['11561', '3560', '9000'])
  })
})
