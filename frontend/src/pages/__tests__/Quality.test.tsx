import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import * as fixtures from '../../test/apiFixtures'
import { resolveFixture } from '../../test/apiFixtures'
import { ToastProvider } from '../../components'
import type { LabExperiment, QualityJob } from '../../api/client'
import { promotionCommand } from '../../utils'
import Quality, { SummaryView } from '../Quality'

type Handler = (url: string, body?: unknown) => Promise<{ data: unknown }>
const net: { get: Handler; post: Handler } = { get: async () => ({ data: null }), post: async () => ({ data: {} }) }
const fail = (status: number, detail?: unknown) =>
  Promise.reject(Object.assign(new Error('fail'), { response: { status, data: { detail } } }))

vi.mock('axios', () => {
  const client = {
    get: (url: string) => net.get(url),
    post: (url: string, body?: unknown) => net.post(url, body),
    put: () => Promise.resolve({ data: {} }),
    patch: () => Promise.resolve({ data: {} }),
  }
  return { default: { create: () => client } }
})

const path = (url: string) => url.replace(/^\/api/, '').split('?')[0]
function fixturesWith(overrides: Record<string, unknown> = {}): Handler {
  return async url => {
    const p = path(url)
    if (p in overrides) {
      const v = overrides[p]
      return typeof v === 'function' ? (v as () => Promise<{ data: unknown }>)() : { data: v }
    }
    const data = resolveFixture(p)
    return data === undefined ? fail(404) : { data }
  }
}

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><ToastProvider><Quality /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

const running: QualityJob = { id: 'qj-9', kind: 'self_check', status: 'running', phase: 'running', options: {},
  created_at: '2026-10-24T10:00:00+00:00', finished_at: null, summary: null, error_code: null }

beforeEach(() => {
  net.get = fixturesWith()
  net.post = async () => ({ data: {} })
})

describe('Quality page', () => {
  it('shows the health summary as plain sentences, the history and the recent runs', async () => {
    renderPage()
    expect(await screen.findAllByText('Le tri est sûr : 0 offre adaptée rejetée sur le jeu de test.')).toHaveLength(2)
    expect(screen.getAllByText(/Parmi les offres retenues, 88\s% étaient vraiment adaptées \(3 offres inadaptées retenues\)\./)[0]).toBeInTheDocument()
    expect(screen.getAllByText(/La qualité du classement n’est pas encore mesurée : le jeu de test dit seulement si une offre est adaptée, pas à quel point\./)[0]).toBeInTheDocument()
    expect(screen.getAllByText(/Seulement 22 offres adaptées dans ce jeu de test/)[0]).toBeInTheDocument()
    expect(screen.getByText(/Vous avez donné votre avis sur 5 des 50 offres décidées \(10\s%\) ; 1 réponse contredit/)).toBeInTheDocument()
    expect(screen.getByText('En bonne santé')).toBeInTheDocument()
    // history: a failed job explains itself from its code; a completed one shows its numbers
    expect(await screen.findByText('La vérification n’a pas pu s’exécuter. Les détails sont dans le journal du serveur.')).toBeInTheDocument()
    expect(screen.getByText(/^0 adaptée rejetée · précision 88\s% · rappel 100\s%$/)).toBeInTheDocument()
    // runs
    expect(await screen.findByText('1240 trouvées, 640 retenues')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Voir l’entonnoir complet' })).toHaveAttribute('href', '/pipeline')
  })

  it('offers to run a first check when there is none, and empty history states', async () => {
    net.get = fixturesWith({ '/quality/health': { self_check: null, evaluation: null },
      '/quality/jobs': { active_id: null, jobs: [] }, '/pipeline/runs': [] })
    renderPage()
    expect(await screen.findByText('Aucune vérification n’a encore été lancée. Elle prend quelques secondes.')).toBeInTheDocument()
    expect(await screen.findByText('Aucune vérification n’a encore été lancée d’ici.')).toBeInTheDocument()
    expect(await screen.findByText('Aucune recherche n’a encore été lancée.')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Lancer la vérification' })).toHaveLength(2)
  })

  it('shows an error with a working retry when the health summary fails', async () => {
    let calls = 0
    net.get = fixturesWith({ '/quality/health': () => (++calls === 1 ? fail(500) : Promise.resolve({ data: fixtures.qualityHealth })) })
    renderPage()
    expect(await screen.findByText('Le résumé de santé n’a pas pu être chargé.')).toBeInTheDocument()
    await userEvent.click(within(screen.getByText('Le résumé de santé n’a pas pu être chargé.').closest('[role="alert"]') as HTMLElement)
      .getByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText('En bonne santé')).toBeInTheDocument()
  })

  it('starts a health check, shows live progress, then says it is done', async () => {
    let current: QualityJob = running
    net.get = fixturesWith({ '/quality/jobs/qj-9': () => Promise.resolve({ data: current }) })
    const posts: [string, unknown][] = []
    net.post = async (url, body) => { posts.push([path(url), body]); return { data: running } }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Lancer l’évaluation' }))
    expect(posts).toEqual([['/quality/jobs', { kind: 'evaluation' }]])
    expect(await screen.findByText('Vérification en cours…')).toBeInTheDocument()
    expect(screen.getByRole('list', { name: 'Progression' })).toBeInTheDocument()
    expect(screen.getByText('Rejeu du jeu de test').closest('li')).toHaveAttribute('aria-current', 'step')
    current = { ...running, status: 'completed', phase: null, summary: fixtures.qualitySummary }
    expect(await screen.findByText('Vérification terminée.', {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Lancer la vérification' })).toBeEnabled()
  })

  it('cancels the running job', async () => {
    let current: QualityJob = running
    net.get = fixturesWith({ '/quality/jobs': { active_id: 'qj-9', jobs: [running] },
      '/quality/jobs/qj-9': () => Promise.resolve({ data: current }) })
    const posts: string[] = []
    net.post = async url => { posts.push(path(url)); current = { ...running, status: 'cancelled', phase: null }; return { data: { cancelling: true } } }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Annuler' }))
    expect(posts).toEqual(['/quality/jobs/qj-9/cancel'])
    expect(await screen.findByRole('button', { name: 'Lancer la vérification' }, { timeout: 3000 })).toBeEnabled()
  })

  it('says so when another check is already running', async () => {
    net.post = () => fail(409, { code: 'busy', active_id: 'qj-9' })
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Lancer la vérification' }))
    expect(await screen.findByText('Une autre vérification est déjà en cours : attendez qu’elle se termine ou annulez-la.')).toBeInTheDocument()
  })

  it('shows the CLI promotion command with a copy button, never a promote action', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    Object.assign(navigator, { clipboard: { writeText } })
    const eligible: LabExperiment = { ...fixtures.labExperiments.experiments[0], experiment_id: 'exp-7', eligible_for_approval: true,
      promotion_evidence: 'exploratory_only', hypothesis: '<b>exclude</b> <a href="x">defense</a>' }
    net.get = fixturesWith({ '/lab/experiments': { experiments: [eligible] } })
    renderPage()
    const cmd = 'python -m src.lab approve exp-7 --dataset data/benchmarks/real-v1 --by "<votre nom>" --reason "<pourquoi>"'
    expect(await screen.findByText(cmd)).toBeInTheDocument()
    // lab text is plain text: the markup shows literally and makes no link
    expect(screen.getByText('<b>exclude</b> <a href="x">defense</a>')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'defense' })).toBeNull()
    expect(screen.getByText(/Cette expérience repose uniquement sur des éléments exploratoires : la commande vous demandera de le reconnaître explicitement\./)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /approve|promote/i })).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'Copier la commande' }))
    expect(writeText).toHaveBeenCalledWith(cmd)
    expect(await screen.findByText('Commande copiée.')).toBeInTheDocument()
  })

  it('shows the full lab only behind the Advanced switch', async () => {
    renderPage()
    expect(screen.queryByRole('heading', { level: 2, name: 'Labo' })).toBeNull()
    await userEvent.click(await screen.findByRole('switch'))
    expect(await screen.findByRole('heading', { level: 2, name: 'Labo' })).toBeInTheDocument()
    await waitFor(() => expect(screen.getByText('exclude defense')).toBeInTheDocument())
  })
})

describe('promotionCommand', () => {
  const ph = { experiment: 'id-experience', dataset: 'dossier-du-jeu', name: 'votre nom', reason: 'pourquoi' }
  it('only puts plain identifiers from the lab into the command', () => {
    expect(promotionCommand({ experiment_id: 'exp-1', dataset_id: 'real-v1' }, ph))
      .toBe('python -m src.lab approve exp-1 --dataset data/benchmarks/real-v1 --by "<votre nom>" --reason "<pourquoi>"')
    for (const bad of ['x; rm -rf ~', 'a && b', '$(evil)', '`x`', '../../etc', '-flag', 'a b', '']) {
      expect(promotionCommand({ experiment_id: bad, dataset_id: 'real-v1' }, ph)).toContain('approve <id-experience> --dataset <dossier-du-jeu>')
      expect(promotionCommand({ experiment_id: 'exp-1', dataset_id: bad }, ph)).toContain('approve <id-experience> --dataset <dossier-du-jeu>')
    }
    expect(promotionCommand(null, ph)).toContain('approve <id-experience>')
  })
})

describe('SummaryView', () => {
  it('words an unsafe result and ignores unknown codes', () => {
    const d = { ...fixtures.qualitySummary.datasets[0], unsafe_rejections: 2, flags: ['synthetic_benchmark', 'made_up'] as never }
    render(<SummaryView s={{ ...fixtures.qualitySummary, status: 'safety_violation', datasets: [d], feedback: { status: 'unavailable' } }} />)
    expect(screen.getByText('2 offres adaptées ont été rejetées sur le jeu de test.')).toBeInTheDocument()
    expect(screen.getByText('Risqué')).toBeInTheDocument()
    expect(screen.getByText('La couverture des avis n’est pas encore disponible : aucune décision n’est enregistrée.')).toBeInTheDocument()
    expect(screen.queryByText(/made_up/)).toBeNull()
  })
})
