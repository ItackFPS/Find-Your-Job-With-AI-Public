// The Dashboard shows the detailed live run view (back from Recherches, owner 2026-12-08) through one
// live-events subscription, hides the AI stages that did not run, and reads run errors in French.
import { beforeAll, beforeEach, describe, it, expect, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { PipelineEvent, RunStats } from '../../api/client'
import { helloWorkStatus, pipelineRun, runStats } from '../../test/apiFixtures'
import { ToastProvider } from '../../components'
import Dashboard from '../Dashboard'

const calls: string[] = []

vi.mock('axios', () => {
  const answer = async (url: string) => {
    const p = url.replace(/^\/api/, '').split('?')[0]
    calls.push(`GET ${p}`)
    if (p === '/pipeline/runs') return { data: [pipelineRun] }
    if (p === '/dashboard') return { data: { latest_run: pipelineRun, total_jobs_in_db: 10, is_running: false, current_run_id: null } }
    if (p === '/jobs/count') return { data: { count: 0 } }
    if (p === '/hellowork/status') return { data: { ...helloWorkStatus, enabled: false } }
    return Promise.reject(Object.assign(new Error('not found'), { response: { status: 404 } }))
  }
  const client = { get: answer, post: answer, put: answer, patch: answer, delete: answer }
  return { default: { create: () => client } }
})

type Listener = (ev: { data: string }) => void

class FakeEventSource {
  static instances: FakeEventSource[] = []
  url: string
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  listeners: Record<string, Listener[]> = {}
  constructor(url: string) {
    this.url = url
    FakeEventSource.instances.push(this)
  }
  addEventListener(type: string, fn: Listener) { (this.listeners[type] ??= []).push(fn) }
  removeEventListener() {}
  close() {}
  emit(ev: PipelineEvent) { this.listeners[ev.type]?.forEach(fn => fn({ data: JSON.stringify(ev) })) }
}

beforeAll(() => { vi.stubGlobal('EventSource', FakeEventSource) })
beforeEach(() => {
  FakeEventSource.instances = []
  calls.length = 0
})

const event = (over: Partial<PipelineEvent>, stats: Partial<RunStats> = {}): PipelineEvent => ({
  type: 'pipeline.progress', run_id: 'run-2', status: 'running', stage: 'collect',
  stats: { ...runStats, current_stage: over.stage ?? 'collect', ...stats },
  timestamp: '2026-10-20T09:30:00Z', error: null, ...over,
})

async function showAndEmit(...events: PipelineEvent[]) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<QueryClientProvider client={client}><ToastProvider><MemoryRouter><Dashboard /></MemoryRouter></ToastProvider></QueryClientProvider>)
  await screen.findByText('Tableau de bord')
  const source = FakeEventSource.instances[0]
  await act(async () => { events.forEach(ev => source.emit(ev)) })
  return source
}

// The right-hand count of a stage row, found by its label.
const rowCount = (label: string) => screen.getByText(label).nextElementSibling?.textContent

describe('Dashboard live run view', () => {
  it('opens exactly one live-events subscription and polls no single run', async () => {
    await showAndEmit(event({ stage: 'score' }))
    expect(await screen.findByText('Exécution en direct')).toBeInTheDocument()
    expect(FakeEventSource.instances).toHaveLength(1)
    expect(FakeEventSource.instances[0].url).toBe('/api/pipeline/events')
    expect(calls.filter(c => c.startsWith('GET /pipeline/runs/'))).toEqual([])
  })

  it('names the sources a search is still waiting for', async () => {
    const at = (processed: number, waiting: string[]) =>
      event({}, { stage_progress: { stage: 'collect', processed, total: 3, waiting } })
    const source = await showAndEmit(at(2, ['indeed']))
    expect(await screen.findByText('Encore en cours : indeed')).toBeInTheDocument()
    await act(async () => { source.emit(at(3, [])) })
    expect(screen.queryByText(/^Encore en cours/)).toBeNull()
  })

  it('shows no AI stage', async () => {
    await showAndEmit(event({ stage: 'score' }))
    expect(await screen.findByText('Notation')).toBeInTheDocument()
    expect(rowCount('Contrôle des exigences')).toBe('640 / 700')
    expect(rowCount('Notation')).toBe('en cours…')
    expect(screen.queryByText('Contrôle d’éligibilité (IA)')).toBeNull()
    expect(screen.queryByText('Compréhension IA')).toBeNull()
  })

  it('a run interrupted while watched reads in French', async () => {
    await showAndEmit(
      event({ stage: 'score' }),
      event({ type: 'pipeline.failed', status: 'failed', stage: '',
        error: 'Run interrupted: owning process is no longer running and no recent heartbeat was recorded.' }),
    )
    const err = await screen.findByText(/^Recherche interrompue/)
    expect(err.textContent).not.toContain('Run interrupted')
  })

  it('shows the activity log and the connection state', async () => {
    const source = await showAndEmit(
      event({ type: 'pipeline.started', stage: '' }),
      event({ stage: 'collect' }),
    )
    await act(async () => { source.onopen?.() })
    expect(await screen.findByText('ACTIVITÉ')).toBeInTheDocument()
    expect(screen.getByText('Recherche démarrée')).toBeInTheDocument()
    expect(screen.getByText('● En direct')).toBeInTheDocument()
  })

  it('shows no live card when the page opens idle', async () => {
    await showAndEmit(event({ type: 'pipeline.snapshot', run_id: pipelineRun.id, status: 'completed', stage: '' }))
    expect(screen.getByText('Tableau de bord')).toBeInTheDocument()
    expect(screen.queryByText('Exécution en direct')).toBeNull()
    expect(screen.queryByText('Dernière exécution')).toBeNull()
  })
})
