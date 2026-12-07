// Issue #345 F1b: the Dashboard is the Today card and the search button. The run's details (tiles,
// stages, sources, countries, activity, errors, model name) live on Recherches; while a search
// runs, the Dashboard shows one line that links there.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { PipelineEvent, RunStats } from '../../api/client'
import { jobs, pipelineRun, runStats } from '../../test/apiFixtures'
import Dashboard from '../Dashboard'

let routes: Record<string, unknown> = {}

vi.mock('axios', () => {
  const answer = async (url: string) => {
    const p = url.replace(/^\/api/, '').split('?')[0]
    if (p in routes) return { data: routes[p] }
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

const stats: RunStats = { ...runStats, errors: ['HTTP 429 on page 3'] }
const latest = { ...pipelineRun, stats }
const event = (over: Partial<PipelineEvent>): PipelineEvent => ({
  type: 'pipeline.progress', run_id: 'run-2', status: 'running', stage: 'collect',
  stats: runStats, timestamp: '2026-10-20T09:30:00Z', error: null, ...over,
})

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><MemoryRouter><Dashboard /></MemoryRouter></QueryClientProvider>)
}

describe('Dashboard — one screen (#345 F1b)', () => {
  beforeEach(() => {
    liveEvent = null
    routes = {
      '/dashboard': { latest_run: latest, total_jobs_in_db: 5321, is_running: false, current_run_id: null },
      '/jobs': jobs,
      '/jobs/count': { count: 2 },
    }
  })

  it('shows only the Today card and the button', async () => {
    liveEvent = event({ type: 'pipeline.snapshot', run_id: latest.id, status: 'completed', stage: '', stats })
    show()
    expect(await screen.findByText('Aujourd’hui')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Lancer la recherche' })).toBeEnabled()
    await screen.findByText('Développeur Python')
    const text = document.body.textContent ?? ''
    expect(screen.queryByText('ÉTAPES DE LA RECHERCHE')).toBeNull()
    expect(screen.queryAllByRole('table')).toHaveLength(0)
    expect(text).not.toContain('paraphrase-multilingual-MiniLM-L12-v2')
    expect(text).not.toContain('HTTP 429 on page 3')
    expect(text).not.toContain('PAR PAYS')
    expect(text).not.toContain('● En direct')
  })

  it('a running search is one line linking to Recherches', async () => {
    routes['/dashboard'] = { latest_run: latest, total_jobs_in_db: 5321, is_running: true, current_run_id: 'run-2' }
    liveEvent = event({ stage: 'requirements_gate' })
    show()
    const line = await screen.findByRole('link', { name: '⟳ Recherche en cours — Vérification des exigences' })
    expect(line).toHaveAttribute('href', '/pipeline')
    expect(screen.queryByText('ÉTAPES DE LA RECHERCHE')).toBeNull()
  })

  it('without a live event the line has no stage', async () => {
    routes['/dashboard'] = { latest_run: latest, total_jobs_in_db: 5321, is_running: true, current_run_id: 'run-2' }
    show()
    const line = await screen.findByRole('link', { name: '⟳ Recherche en cours…' })
    expect(line).toHaveAttribute('href', '/pipeline')
  })

  it('a hidden AI stage is not named on the Dashboard', async () => {
    routes['/dashboard'] = { latest_run: latest, total_jobs_in_db: 5321, is_running: true, current_run_id: 'run-2' }
    // The fixture run has AI off.
    liveEvent = event({ stage: 'llm_eligibility' })
    show()
    expect(await screen.findByRole('link', { name: '⟳ Recherche en cours…' })).toHaveAttribute('href', '/pipeline')
    expect(document.body.textContent).not.toContain('Vérification de l’éligibilité (IA)')
  })
})
