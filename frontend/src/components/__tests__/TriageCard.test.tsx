import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { TriageCard } from '../TriageCard'
import { dashboard } from '../../test/apiFixtures'
import type { Dashboard } from '../../api/client'

type Filters = { min_tier: string; new_only?: boolean }
const countJobs = vi.fn<(params: Filters) => Promise<number>>()
// The API counts "this level or better": 6 exceptional, 21 excellent, 44 strong and 63 relevant.
const UNOPENED: Record<string, number> = { exceptional: 6, excellent: 27, strong: 71, relevant: 134 }
const NONE = { exceptional: 0, excellent: 0, strong: 0, relevant: 0 }
const counts = (unopened: Record<string, number>, listed: number) =>
  countJobs.mockImplementation(async ({ min_tier, new_only }) => (new_only ? unopened[min_tier] : listed))
// The scheduler status an older card read its "next search" from (issue #344 removed both).
const getSchedulerStatus = vi.fn()
vi.mock('../../api/client', async importOriginal => ({
  ...await importOriginal<typeof import('../../api/client')>(),
  countJobs: (params: Filters) => countJobs(params),
  getSchedulerStatus: () => getSchedulerStatus(),
}))

const show = (d: Dashboard) => render(
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <MemoryRouter><TriageCard dashboard={d} /></MemoryRouter>
  </QueryClientProvider>,
)

beforeEach(() => {
  countJobs.mockReset()
  counts(UNOPENED, 267)
  getSchedulerStatus.mockReset().mockResolvedValue({
    paused: false, background: null,
    schedules: [{ id: 'pipeline_daily', next_run_at: '2026-11-09T08:00:00+00:00' }],
  })
})

describe('TriageCard: what is left to review', () => {
  it('counts the offers not opened yet and opens them', async () => {
    show(dashboard)
    expect(await screen.findByRole('heading', { name: '134 offres à trier' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Commencer le tri' })).toHaveAttribute('href', '/jobs?view=new')
  })

  it('splits them by level, each offer counted once', async () => {
    show(dashboard)
    const levels = within(await screen.findByRole('list', { name: 'Par niveau' })).getAllByRole('listitem')
    expect(levels.map(li => li.textContent)).toEqual(['6 exceptionnelles', '21 excellentes', '44 solides', '63 pertinentes'])
  })

  it('leaves out a level without offers, and words one offer in the singular', async () => {
    counts({ ...NONE, strong: 1, relevant: 1 }, 267)
    show(dashboard)
    expect(await screen.findByRole('heading', { name: '1 offre à trier' })).toBeInTheDocument()
    expect(screen.getAllByRole('listitem').map(li => li.textContent)).toEqual(['1 solide'])
  })

  it('says so when every offer was opened, with a way back to them', async () => {
    counts(NONE, 267)
    show(dashboard)
    expect(await screen.findByRole('heading', { name: 'Vous avez tout vu' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Revoir les 267 offres' })).toHaveAttribute('href', '/jobs?view=all')
    expect(screen.queryByRole('link', { name: 'Commencer le tri' })).toBeNull()
  })

  it('does not claim everything was seen when no offer matches', async () => {
    counts(NONE, 0)
    show(dashboard)
    expect(await screen.findByRole('heading', { name: 'Aucune offre pertinente pour le moment' })).toBeInTheDocument()
    expect(screen.queryByText('Vous avez tout vu')).toBeNull()
  })

  it('shows no number while counting', () => {
    countJobs.mockReturnValue(new Promise(() => {}))
    show(dashboard)
    expect(screen.getByRole('status')).toHaveTextContent('Chargement…')
    expect(screen.queryByRole('heading')).toBeNull()
  })

  it.each([
    ['the offers to review', async () => { throw new Error('down') }],
    ['the listed offers', async ({ new_only }: Filters) => { if (new_only) return 0; throw new Error('down') }],
  ])('says it could not count %s instead of showing zero', async (_, answer) => {
    countJobs.mockImplementation(answer)
    show(dashboard)
    expect(await screen.findByText(/Le nombre d’offres à trier n’a pas pu être lu/)).toBeInTheDocument()
    expect(screen.queryByText('Vous avez tout vu')).toBeNull()
  })

  it('says so before any search, without counting', async () => {
    show({ ...dashboard, latest_run: null })
    expect(await screen.findByRole('heading', { name: 'Aucune recherche pour le moment' })).toBeInTheDocument()
    expect(countJobs).not.toHaveBeenCalled()
  })
})

describe('TriageCard: what went wrong in the last search', () => {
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
    ['first_run_empty', /première recherche n’a trouvé aucune offre/],
  ] as const)('says what a %s run means for the list', async (outcome, text) => {
    const stats = { ...dashboard.latest_run!.stats, outcome }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    expect(await screen.findByTestId('run-outcome')).toHaveTextContent(text)
  })

  it('adds nothing for a successful run or one recorded before outcomes', async () => {
    show(dashboard)
    await screen.findByRole('heading', { name: '134 offres à trier' })
    expect(screen.queryByTestId('run-outcome')).toBeNull()
  })

  it('does not say "nothing new" next to offers left to review', async () => {
    const stats = { ...dashboard.latest_run!.stats, outcome: 'no_new_offers' as const }
    show({ ...dashboard, latest_run: { ...dashboard.latest_run!, stats } })
    await screen.findByRole('heading', { name: '134 offres à trier' })
    expect(screen.queryByText(/Rien de nouveau/)).toBeNull()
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
    expect(screen.queryByRole('link', { name: /a été ignoré : sa connexion a échoué\./ })).toBeNull()   // no Settings page
  })

  it('shows no next-search line, even when the API would offer one (issue #344)', async () => {
    show(dashboard)
    await screen.findByRole('heading', { name: '134 offres à trier' })
    await new Promise(resolve => setTimeout(resolve, 50))
    expect(screen.queryByText(/Prochaine recherche/)).toBeNull()
    expect(getSchedulerStatus).not.toHaveBeenCalled()
  })
})
