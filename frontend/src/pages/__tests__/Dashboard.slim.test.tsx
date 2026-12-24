// Issue #345 F1b: the Dashboard is the triage card and the search button. The run's details (tiles,
// stages, sources, countries, activity, errors, model name) live on Recherches; while a search
// runs, the Dashboard shows one line that links there.
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { PipelineEvent, RunStats } from '../../api/client'
import { jobs, pipelineRun, runStats } from '../../test/apiFixtures'
import { ToastProvider } from '../../components'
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
  return render(<QueryClientProvider client={client}><ToastProvider><MemoryRouter><Dashboard /></MemoryRouter></ToastProvider></QueryClientProvider>)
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

  it('shows only the triage card and the button', async () => {
    liveEvent = event({ type: 'pipeline.snapshot', run_id: latest.id, status: 'completed', stage: '', stats })
    show()
    expect(await screen.findByRole('heading', { name: '2 offres à trier' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Lancer la recherche' })).toBeEnabled()
    const text = document.body.textContent ?? ''
    // The recap, the best matches and the totals gave way to the count (owner 2026-12-24).
    expect(text).toMatch(/Dernière recherche : \d{2}\/\d{2}\/\d{4}/)
    expect(text).not.toContain('Meilleures correspondances')
    expect(screen.queryByText('Développeur Python')).toBeNull()
    expect(text).not.toContain('offres en base')
    expect(screen.queryByText('ÉTAPES DE LA RECHERCHE')).toBeNull()
    expect(screen.queryAllByRole('table')).toHaveLength(0)
    expect(text).not.toContain('paraphrase-multilingual-MiniLM-L12-v2')
    expect(text).not.toContain('HTTP 429 on page 3')
    expect(text).not.toContain('PAR PAYS')
    expect(text).not.toContain('● En direct')
  })

  it('erases my activity from the bottom right, after a confirmation', async () => {
    routes['/dashboard/erase-activity'] = { application_statuses: 2, reports: 1 }
    show()
    await userEvent.click(await screen.findByRole('button', { name: 'Effacer mon activité' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Confirmer l’effacement' })
    expect(dialog).toHaveTextContent('Les offres collectées et votre profil restent.')
    expect(dialog).toHaveTextContent('toutes les offres redeviennent nouvelles')
    await userEvent.click(screen.getByRole('button', { name: 'Effacer' }))
    expect(await screen.findByText('Activité effacée : 2 statuts de candidature, 1 offre signalée rouverte.')).toBeInTheDocument()
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('a running search shows its live view here, not a link to Historique (owner 2026-12-08)', async () => {
    routes['/dashboard'] = { latest_run: latest, total_jobs_in_db: 5321, is_running: true, current_run_id: 'run-2' }
    routes['/pipeline/runs'] = []
    liveEvent = event({ stage: 'requirements_gate' })
    show()
    expect(await screen.findByText('Exécution en direct')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Recherche en cours/ })).toBeNull()
  })
})
