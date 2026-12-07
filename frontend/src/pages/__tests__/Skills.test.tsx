import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Skills, { GapCard, RejectionReasons, TopSkills } from '../Skills'
import type { SkillGap, SkillGraph, SkillNode } from '../../api/client'

const graph: SkillGraph = {
  window_days: 90, relevant_definition: 'x', n_jobs: 8, n_relevant: 4, owned: ['python'],
  nodes: [
    { skill: 'python', demand: 4, relevant_demand: 4, relevant_share: 1, owned: true },
    { skill: 'docker', demand: 3, relevant_demand: 3, relevant_share: 0.75, owned: false },
  ],
  edges: [{ source: 'docker', target: 'python', weight: 3 }],
  gaps: [{ skill: 'docker', relevant_demand: 3, demand: 3, relevant_share: 0.75,
    adjacent_owned: [{ skill: 'python', jobs: 3 }], example_titles: ['Dev Python 1'],
    why: 'SERVER SENTENCE' }],
  limitations: [],
}

const node = (skill: string, relevant: number, owned = false): SkillNode =>
  ({ skill, demand: relevant + 1, relevant_demand: relevant, relevant_share: relevant / 20, owned })
const gap = (skill: string, relevant: number): SkillGap =>
  ({ skill, relevant_demand: relevant, demand: relevant, relevant_share: relevant / 20, adjacent_owned: [], example_titles: [], why: '' })

// Page-level answers, swapped per test.
let skillGraph: SkillGraph | null = graph
let jobStats: unknown = null
const calls: { url: string; params?: Record<string, unknown> }[] = []
vi.mock('axios', () => {
  const fail = () => Promise.reject(Object.assign(new Error('boom'), { response: { status: 500 } }))
  const client = {
    get: (url: string, config?: { params?: Record<string, unknown> }) => {
      calls.push({ url, params: config?.params })
      if (url === '/skills/graph') return skillGraph ? Promise.resolve({ data: skillGraph }) : fail()
      if (url === '/jobs/stats') return jobStats ? Promise.resolve({ data: jobStats }) : fail()
      return fail()
    },
  }
  return { default: { create: () => client } }
})

const renderPage = () => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}><Skills /></QueryClientProvider>,
)

beforeEach(() => {
  skillGraph = graph
  jobStats = { total_jobs: 10, skills: [], tools: [], score_tiers: [], title_categories: [],
    rejections: [{ stage: 'filter', detail: 'location', count: 6 }] }
  calls.length = 0
})

describe('Skills', () => {
  it('shows a gap with its evidence', () => {
    render(<GapCard gap={graph.gaps[0]} total={4} />)
    expect(screen.getByText('docker')).toBeInTheDocument()
    expect(screen.getByText(/Demandée par 3 des 4 offres pertinentes \(75 %\)/)).toBeInTheDocument()
    expect(screen.queryByText(/SERVER SENTENCE/)).toBeNull()               // built from the numbers, translated
    expect(screen.getByText('75 % des offres pertinentes')).toBeInTheDocument()
    expect(screen.getByText(/souvent avec votre python/)).toBeInTheDocument()
    expect(screen.getByText(/Dev Python 1/)).toBeInTheDocument()
  })

  it('lists at most 10 asked-for skills, each marked have or to acquire', () => {
    const nodes = [node('owned-unasked', 0, true), ...Array.from({ length: 11 }, (_, i) => node(`s${i}`, 20 - i, i % 3 === 0))]
    render(<TopSkills nodes={nodes} />)
    expect(screen.getAllByRole('listitem')).toHaveLength(10)
    expect(screen.queryByText('owned-unasked')).toBeNull()
    expect(screen.queryByText('s10')).toBeNull()
    expect(screen.getAllByText('vous l’avez')).toHaveLength(4)            // s0, s3, s6, s9
    expect(screen.getAllByText('à acquérir')).toHaveLength(6)
  })

  it('shows an empty state when no relevant offer asks for a skill', () => {
    render(<TopSkills nodes={[node('python', 0, true), node('docker', 0)]} />)
    expect(screen.getByText('Aucune offre pertinente sur les 90 derniers jours pour l’instant.')).toBeInTheDocument()
    expect(screen.queryByRole('listitem')).toBeNull()
  })

  it('groups rejection reasons by French label, unknown codes as "Autre motif"', () => {
    render(<RejectionReasons rejections={[
      { stage: 'filter', detail: 'location', count: 200 },
      { stage: 'requirements_gate', detail: 'unknown', count: 3 },
      { stage: 'filter', detail: 'some_new_reason', count: 2 },
      { stage: 'requirements_gate', detail: 'location', count: 5 },
      { stage: 'llm_eligibility', detail: 'free text from the model', count: 4 },
    ]} />)
    const rows = screen.getAllByRole('listitem').map(li => li.textContent)
    expect(rows).toHaveLength(3)
    expect(rows[0]).toMatch(/^Lieu.*205/)
    expect(rows[1]).toMatch(/^Autre motif.*5/)
    expect(rows[2]).toMatch(/^Jugée non éligible par l’IA locale.*4/)
    expect(screen.queryByText(/Unknown|Some New Reason|free text/)).toBeNull()
  })

  it('shows 90 days, the top 5 skills to acquire and no window buttons', async () => {
    skillGraph = { ...graph, gaps: Array.from({ length: 7 }, (_, i) => gap(`gap${i}`, 10 - i)) }
    renderPage()
    expect(await screen.findByText('gap0')).toBeInTheDocument()
    for (const s of ['gap1', 'gap2', 'gap3', 'gap4']) expect(screen.getByText(s)).toBeInTheDocument()
    expect(screen.queryByText('gap5')).toBeNull()
    expect(screen.queryByText('gap6')).toBeNull()
    expect(screen.queryByRole('button', { name: /jours/ })).toBeNull()
    expect(calls.find(c => c.url === '/skills/graph')?.params).toEqual({ days: 90 })
    expect(await screen.findByText(/^Lieu/)).toBeInTheDocument()
  })

  it('keeps the rejection reasons and limits when the skill graph fails', async () => {
    skillGraph = null
    renderPage()
    expect(await screen.findByText('Le graphe des compétences est indisponible.')).toBeInTheDocument()
    expect(await screen.findByText('Pourquoi des offres ont été écartées')).toBeInTheDocument()
    expect(screen.getByText('Limites de cette vue')).toBeInTheDocument()
  })
})
