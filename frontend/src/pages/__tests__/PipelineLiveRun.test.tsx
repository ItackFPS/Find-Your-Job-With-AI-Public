// Issue #345 F1b: Recherches shows the detailed live run view (moved from the Dashboard) through one
// live-events subscription, hides the AI stages that did not run, and reads run errors in French.
import { beforeAll, beforeEach, describe, it, expect, vi } from 'vitest'
import { act, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { PipelineEvent, RunStats } from '../../api/client'
import { helloWorkStatus, pipelineRun, runStats } from '../../test/apiFixtures'
import Pipeline from '../Pipeline'

const calls: string[] = []

vi.mock('axios', () => {
  const answer = async (url: string) => {
    const p = url.replace(/^\/api/, '').split('?')[0]
    calls.push(`GET ${p}`)
    if (p === '/pipeline/runs') return { data: [pipelineRun] }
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
  render(<QueryClientProvider client={client}><MemoryRouter><Pipeline /></MemoryRouter></QueryClientProvider>)
  await screen.findByText('HISTORIQUE')
  const source = FakeEventSource.instances[0]
  await act(async () => { events.forEach(ev => source.emit(ev)) })
  return source
}

// The right-hand count of a stage row, found by its label.
const rowCount = (label: string) => screen.getByText(label).nextElementSibling?.textContent

describe('Recherches live run view', () => {
  it('opens exactly one live-events subscription and polls no single run', async () => {
    await showAndEmit(event({ stage: 'score' }))
    expect(await screen.findByText('Exécution en direct')).toBeInTheDocument()
    expect(FakeEventSource.instances).toHaveLength(1)
    expect(FakeEventSource.instances[0].url).toBe('/api/pipeline/events')
    expect(calls.filter(c => c.startsWith('GET /pipeline/runs/'))).toEqual([])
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
    expect(screen.getByText('HISTORIQUE')).toBeInTheDocument()
    expect(screen.queryByText('Exécution en direct')).toBeNull()
    expect(screen.queryByText('Dernière exécution')).toBeNull()
  })
})
