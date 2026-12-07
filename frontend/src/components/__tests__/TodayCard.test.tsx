import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { TodayCard } from '../TodayCard'
import { dashboard, job } from '../../test/apiFixtures'
import type { Dashboard, Job } from '../../api/client'

const listJobs = vi.fn()
const countJobs = vi.fn()
// The scheduler status an older card read its "next search" from (issue #344 removed both).
const getSchedulerStatus = vi.fn()
vi.mock('../../api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../../api/client')>(),
  listJobs: (params: unknown) => listJobs(params),
  countJobs: (params: unknown) => countJobs(params),
  getSchedulerStatus: () => getSchedulerStatus(),
}))

const show = (d: Dashboard) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><TodayCard dashboard={d} /></MemoryRouter>
  </QueryClientProvider>,
)

beforeEach(() => {
  listJobs.mockReset().mockResolvedValue([])
  countJobs.mockReset().mockResolvedValue(7)
  getSchedulerStatus.mockReset().mockResolvedValue({
    paused: false, background: null,
    schedules: [{ id: 'pipeline_daily', next_run_at: '2026-11-09T08:00:00+00:00' }],
  })
})

describe('TodayCard', () => {
  it('asks only for strong matches, five at most', async () => {
    show(dashboard)
    await screen.findByText(/7 offres sont pertinentes ou mieux/)
    expect(listJobs).toHaveBeenCalledWith({ min_tier: 'strong', limit: 5 })
  })

  it('links each top match to its explanation', async () => {
    const top: Job = { ...job, id: 'abc', title: 'Infirmier' }
    listJobs.mockResolvedValue([top])
    show(dashboard)
    expect(await screen.findByRole('link', { name: 'Infirmier' })).toHaveAttribute('href', '/jobs/abc')
  })

  it('points at a failed source, on the Recherches page', async () => {
    const stats = { ...dashboard.latest_run!.stats, by_source: { bundesagentur: { collected: 0, accepted: 0, errors: 1, status: 'failed' } } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByRole('link', { name: /1 source/ })).toHaveAttribute('href', '/pipeline')
  })

  it('names a lost connection instead of counting failed sources', async () => {
    const down = { collected: 0, accepted: 0, errors: 1, status: 'failed', network_outage: true }
    const stats = { ...dashboard.latest_run!.stats, by_source: { bundesagentur: down, indeed: down } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByText(/connexion internet/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /2 sources/ })).not.toBeInTheDocument()
  })

  it('names the sources that failed (OQ-3)', async () => {
    const stats = { ...dashboard.latest_run!.stats, outcome: 'partial' as const, by_source: {
      bundesagentur: { collected: 0, accepted: 0, errors: 1, status: 'failed' },
      hellowork: { collected: 3, accepted: 1, errors: 1, status: 'partial' },
      indeed: { collected: 4, accepted: 2, errors: 0, status: 'completed' } } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByTestId('failed-sources')).toHaveTextContent('Bundesagentur für Arbeit, HelloWork')
    // the count matches the names shown (it said "1 source" here: only `failed` was counted)
    expect(screen.getByRole('link', { name: /2 sources ont eu un problème/ })).toBeInTheDocument()
  })

  it('counts every source it names, failed or partial (issue #345 F1a)', async () => {
    // It said "1 source had a problem" next to two names.
    const stats = { ...dashboard.latest_run!.stats, outcome: 'partial' as const, by_source: {
      'france-travail-web': { collected: 0, accepted: 0, errors: 1, status: 'failed' },
      hellowork: { collected: 3, accepted: 1, errors: 1, status: 'partial' },
      indeed: { collected: 4, accepted: 2, errors: 0, status: 'completed' },
      remotive: { collected: 2, accepted: 1, errors: 1, status: 'partial' } } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByRole('link', { name: /3 sources ont eu un problème/ })).toHaveAttribute('href', '/pipeline')
    // friendly names, the id when there is none
    expect(screen.getByTestId('failed-sources')).toHaveTextContent('(France Travail (site web), HelloWork, remotive)')
  })

  it.each([
    ['no_successful_source', /recherche précédente/],
    ['no_new_offers', /Rien de nouveau/],
    ['first_run_empty', /première recherche n’a trouvé aucune offre/],
  ] as const)('says what a %s run means for the list', async (outcome, text) => {
    const stats = { ...dashboard.latest_run!.stats, outcome }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByTestId('run-outcome')).toHaveTextContent(text)
  })

  it('adds nothing for a successful run or one recorded before outcomes', async () => {
    show(dashboard)
    await screen.findByText(/7 offres sont pertinentes ou mieux/)
    expect(screen.queryByTestId('run-outcome')).toBeNull()
  })

  it('announces the number the Jobs list shows by default (P-017)', async () => {
    show(dashboard)
    expect(await screen.findByText(/7 offres sont pertinentes ou mieux/)).toBeInTheDocument()
    expect(countJobs).toHaveBeenCalledWith({ min_tier: 'relevant' })
  })

  it('names a source that came back empty after returning offers (issue #253)', async () => {
    const stats = { ...dashboard.latest_run!.stats, outcome: 'partial' as const, carried: 42,
      incomplete_sources: { indeed: 'suspect_empty' as const, bundesagentur: 'suspect_empty' as const } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByTestId('suspect-sources')).toHaveTextContent('2 sources n’ont renvoyé aucune offre alors qu’elles en trouvaient avant (Bundesagentur für Arbeit, Indeed)')
    // what entered the run is not what the list holds: the Jobs notice counts carried offers
    expect(screen.queryByTestId('carried')).not.toBeInTheDocument()
  })

  it('words a single suspect source in the singular', async () => {
    const stats = { ...dashboard.latest_run!.stats, outcome: 'partial' as const, incomplete_sources: { bundesagentur: 'suspect_empty' as const } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByTestId('suspect-sources')).toHaveTextContent('Une source n’a renvoyé aucune offre alors qu’elle en trouvait avant (Bundesagentur für Arbeit) : ses offres restent dans la liste.')
  })

  it('names a source skipped after a failed login, with its failure class (#321)', async () => {
    const stats = { ...dashboard.latest_run!.stats, outcome: 'partial' as const,
      incomplete_sources: { 'france-travail': 'ft_auth_invalid_client' as const } }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    const row = await screen.findByTestId('login-failed-source')
    expect(row).toHaveTextContent('France Travail (API officielle) a été ignoré : sa connexion a échoué.')
    expect(row).toHaveTextContent(/a refusé les identifiants de l’API \(invalid_client\)/)
    expect(screen.getByRole('link', { name: /a été ignoré : sa connexion a échoué\./ })).toHaveAttribute('href', '/settings')
  })

  it('shows no next-search line, even when the API would offer one (issue #344)', async () => {
    show(dashboard)
    await screen.findByText(/7 offres sont pertinentes ou mieux/)
    await new Promise(resolve => setTimeout(resolve, 50))
    expect(screen.queryByText(/Prochaine recherche/)).toBeNull()
    expect(getSchedulerStatus).not.toHaveBeenCalled()
  })

  it('says so before any search', async () => {
    show({ ...dashboard, latest_run: null })
    expect(await screen.findByText(/Aucune recherche pour le moment\./)).toBeInTheDocument()
  })
})
