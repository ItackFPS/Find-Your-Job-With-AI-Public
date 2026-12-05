import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import type { CalibrationItem, CalibrationOverview, PersonalSummary } from '../../api/client'
import CalibrationCard, { PersonalResult } from '../Calibration'

type Handler = (url: string, body?: unknown) => Promise<{ data: unknown }>
const net: { get: Handler; post: Handler } = { get: async () => ({ data: null }), post: async () => ({ data: {} }) }

vi.mock('axios', () => {
  const client = {
    get: (url: string) => net.get(url),
    post: (url: string, body?: unknown) => net.post(url, body),
    put: () => Promise.resolve({ data: {} }),
    patch: () => Promise.resolve({ data: {} }),
  }
  return { default: { create: () => client } }
})

const dataset = { dataset_id: 'real-v2', version: '1', total: 310, labelled: 0, pending: 0, target: 100,
  by_answer: { relevant: 0, not_relevant: 0, not_sure: 0 }, provenance: {} }
const overview: CalibrationOverview = { datasets: [dataset], exports_found: [], reasons: ['location', 'other'], max_session: 30 }
const item = (id: string): CalibrationItem => ({ job_id: id, title: `Data analyst ${id}`, company: 'Acme', location: 'Lyon',
  remote: false, source: 'france_travail', description: 'Analyse de données', description_truncated: false })

function renderCard() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={queryClient}><ToastProvider><CalibrationCard /></ToastProvider></QueryClientProvider>)
}

describe('CalibrationCard', () => {
  let posts: { url: string; body: unknown }[]
  beforeEach(() => {
    posts = []
    net.get = async url => (url.includes('/next') ? { data: { items: [item('a1'), item('b2')] } } : { data: overview })
    net.post = async (url, body) => {
      posts.push({ url, body })
      return { data: url.endsWith('/save') ? { ...dataset, labelled: 2, version: '2', changed: 2 } : { ...dataset, pending: posts.length } }
    }
  })

  it('shows progress towards the first 100 labels', async () => {
    renderCard()
    expect(await screen.findByText('0 offres sur 100 étiquetées (real-v2)')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Étiqueter 10 offres' })).toBeInTheDocument()
  })

  it('labels offers blind, one by one, then saves the session', async () => {
    const user = userEvent.setup()
    renderCard()
    await user.click(await screen.findByRole('button', { name: 'Étiqueter 10 offres' }))
    expect(await screen.findByText('Data analyst a1')).toBeInTheDocument()
    expect(screen.getByText('Offre 1 sur 2')).toBeInTheDocument()
    expect(screen.queryByText(/score|tier|strong/i)).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Lieu' }))
    await user.click(screen.getByRole('button', { name: 'Non pertinente' }))
    expect(await screen.findByText('Data analyst b2')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Pertinente' }))
    await waitFor(() => expect(posts.map(p => p.url)).toEqual([
      '/quality/calibration/real-v2/answers', '/quality/calibration/real-v2/answers', '/quality/calibration/real-v2/save']))
    expect(posts[0].body).toEqual({ job_id: 'a1', answer: 'not_relevant', reason: 'location' })
    expect(posts[1].body).toEqual({ job_id: 'b2', answer: 'relevant', reason: null })
    expect(await screen.findByText('2 réponses enregistrées (version 2)')).toBeInTheDocument()
  })

  it('labels from the keyboard: a letter picks the reason, a digit answers', async () => {
    const user = userEvent.setup()
    renderCard()
    await user.click(await screen.findByRole('button', { name: 'Étiqueter 10 offres' }))
    await screen.findByText('Data analyst a1')
    await user.keyboard('a')
    expect(screen.getByRole('button', { name: 'Lieu' })).toHaveAttribute('aria-pressed', 'true')
    await user.keyboard('2')
    expect(await screen.findByText('Data analyst b2')).toBeInTheDocument()
    expect(posts[0].body).toEqual({ job_id: 'a1', answer: 'not_relevant', reason: 'location' })
  })

  it('skips with S without recording an answer', async () => {
    const user = userEvent.setup()
    renderCard()
    await user.click(await screen.findByRole('button', { name: 'Étiqueter 10 offres' }))
    await screen.findByText('Data analyst a1')
    await user.keyboard('s')
    expect(await screen.findByText('Data analyst b2')).toBeInTheDocument()
    expect(posts).toEqual([])
  })

  it('ignores a held-down key, so one press labels one offer', async () => {
    const user = userEvent.setup()
    renderCard()
    await user.click(await screen.findByRole('button', { name: 'Étiqueter 10 offres' }))
    await screen.findByText('Data analyst a1')
    await user.keyboard('{1>3/}')
    expect(await screen.findByText('Data analyst b2')).toBeInTheDocument()
    expect(posts).toHaveLength(1)
  })

  it('takes back the last answer and shows that offer again', async () => {
    const user = userEvent.setup()
    renderCard()
    await user.click(await screen.findByRole('button', { name: 'Étiqueter 10 offres' }))
    await screen.findByText('Data analyst a1')
    expect(screen.queryByRole('button', { name: 'Annuler la dernière réponse' })).toBeNull()
    await user.keyboard('1')
    await screen.findByText('Data analyst b2')
    await user.click(screen.getByRole('button', { name: 'Annuler la dernière réponse' }))
    expect(await screen.findByText('Data analyst a1')).toBeInTheDocument()
    expect(posts[1]).toEqual({ url: '/quality/calibration/real-v2/answers/undo', body: { job_id: 'a1' } })
    expect(screen.queryByRole('button', { name: 'Annuler la dernière réponse' })).toBeNull()
  })

  it('offers exports found in the data folder', async () => {
    net.get = async () => ({ data: { ...overview, datasets: [], exports_found: [{ source: 'D:/x/real-v2', dataset_id: 'real-v2', total: 310 }] } })
    const user = userEvent.setup()
    renderCard()
    expect(await screen.findByText('Ensemble « real-v2 » trouvé (310 offres)')).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Importer' })[0])
    await waitFor(() => expect(posts).toEqual([{ url: '/quality/calibration/import', body: { source: 'D:/x/real-v2' } }]))
  })
})

const summary: PersonalSummary = {
  kind: 'personal', created_at: null, report_file: null, warnings: 0, flags: ['few_suitable_labels'],
  dataset: { id: 'real-v2@heldout', version: '4', split: 'heldout', labels: 31, accept_labels: 6 },
  ranking: { auc: 0.71, auc_ci95: [0.52, 0.86], n_accept: 5, n_reject: 20,
    precision_at_strong: { value: 0.5, ci95: [0.19, 0.81], n: 8 }, recall_at_20: { value: 0.5, ci95: [0.19, 0.81], in_top: 3, n_accept: 6 } },
  representative_auc: null,
  missed: { labelled: 9, accept: 1, rate_ci95: [0.02, 0.43], estimate: [400, 2232, 8636], pool: 20085 },
  unsafe_rejections: 2, unsafe_freshness_only: 1,
  false_positives: { total: 4, by_category: { location: 3, domain: 1 }, by_source: { 'france-travail-web': 4 } },
}

describe('PersonalResult', () => {
  it('states ranking, misses and false positives with their intervals and the evidence caveat', () => {
    render(<PersonalResult s={summary} />)
    expect(screen.getByText(/31 étiquettes réservées de « real-v2@heldout » \(version 4\), dont 6 pertinentes/)).toBeInTheDocument()
    expect(screen.getByText(/classée devant une offre non pertinente dans 71\s% des cas \(probablement entre 52\s% et 86\s%\)/)).toBeInTheDocument()
    expect(screen.getByText(/Sur les 8 offres notées Forte ou mieux, 50\s%/)).toBeInTheDocument()
    expect(screen.getByText(/environ 2232 offres adaptées manquées sur 20085/)).toBeInTheDocument()
    expect(screen.getByText(/2 offres pertinentes ont été écartées, dont 1 seulement parce qu'elle était ancienne/)).toBeInTheDocument()
    expect(screen.getByText(/Selon votre raison : \S+ 3, \S+ 1\./)).toBeInTheDocument()
    expect(screen.getByText(/preuves insuffisantes/)).toBeInTheDocument()
  })
})

describe('measuring a set', () => {
  it('starts a personal measure on the held-out labels', async () => {
    const posts: { url: string; body: unknown }[] = []
    net.get = async () => ({ data: { ...overview, datasets: [{ ...dataset, labelled: 40 }] } })
    net.post = async (url, body) => { posts.push({ url, body }); return { data: { id: 'qj', kind: 'personal', status: 'running' } } }
    const user = userEvent.setup()
    renderCard()
    await user.click(await screen.findByRole('button', { name: 'Mesurer sur les étiquettes réservées' }))
    await waitFor(() => expect(posts).toEqual([{ url: '/quality/jobs', body: { kind: 'personal', options: { dataset_id: 'real-v2', split: 'tuning' } } }]))
  })
})
