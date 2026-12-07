import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import Settings from '../Settings'

type Call = { method: string; url: string; body?: unknown }
const calls: Call[] = []
let routes: Record<string, unknown> = {}

const path = (url: string) => url.replace(/^\/api/, '').split('?')[0]
const respond = (method: string) => async (url: string, body?: unknown) => {
  calls.push({ method, url: path(url), body })
  const key = `${method} ${path(url)}`
  if (key in routes) return { data: routes[key] }
  return Promise.reject(Object.assign(new Error('fail'), { response: { status: 404 } }))
}

vi.mock('axios', () => {
  const client = {
    get: (url: string) => respond('GET')(url),
    post: (url: string, body?: unknown) => respond('POST')(url, body),
    put: (url: string, body?: unknown) => respond('PUT')(url, body),
    patch: (url: string, body?: unknown) => respond('PATCH')(url, body),
  }
  return { default: { create: () => client } }
})

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><ToastProvider><Settings /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  calls.length = 0
  routes = {
    'GET /settings/data': {
      database_bytes: 3.5 * 2 ** 30, offers: { active: 1200, expired: 340 },
      removable_expired: { '30': 300, '90': 120, '180': 40 }, backups: [], cleanup: { state: 'idle' },
    },
    'POST /settings/data/cleanup': { state: 'running' },
    'GET /privacy/erase': { state: null, pending: false, running: false },
    'POST /privacy/erase': { state: 'COMPLETE', pending: false, running: false, completed_at: '2026-11-05T11:00:00+00:00' },
    'POST /privacy/erase/retry': { state: 'COMPLETE', pending: false, running: false, completed_at: '2026-11-05T11:00:00+00:00' },
  }
})

describe('Settings', () => {
  it('Paramètres shows only Données and Effacer mon activité (issue #344, owner Q9)', async () => {
    const { container } = renderPage()
    expect(await screen.findByText('Données')).toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Effacer mon activité' })).toBeInTheDocument()
    // exactly two cards: the page's own heading block, then Données and Effacer mon activité
    const cards = Array.from(container.querySelector('h1')!.parentElement!.parentElement!.children).slice(1)
    expect(cards.map(c => c.textContent?.startsWith('Données') || c.textContent?.startsWith('Effacer mon activité'))).toEqual([true, true])
    expect(screen.queryByText('Supprimer toutes les données de l’application')).not.toBeInTheDocument()   // owner Q7
    expect(screen.getByText('Vos données sur cet ordinateur.')).toBeInTheDocument()
    expect(screen.queryByText('Collecte en arrière-plan')).not.toBeInTheDocument()
    expect(screen.queryByText('Apprentissage')).not.toBeInTheDocument()   // removed (issue #344, owner Q4)
    expect(screen.queryByText('Exécutions quotidiennes')).not.toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: /Démarrer avec Windows|Collecter en arrière-plan/i })).not.toBeInTheDocument()
    expect(calls.some(c => ['/settings/background', '/settings/autostart', '/scheduler/status'].includes(c.url))).toBe(false)
    expect(calls.some(c => c.url.startsWith('/privacy/learning') || c.url === '/privacy/recorded')).toBe(false)
    expect(calls.some(c => c.url.startsWith('/privacy/delete-all'))).toBe(false)
  })

  it('shows no Sources section and no collection-paused notice', async () => {
    // Issue #344 (owner 2026-12-05/06): every source is on; the freeze is gone.
    renderPage()
    expect(await screen.findByText('Données')).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Sources' })).not.toBeInTheDocument()
    expect(screen.queryByText('Collecte en pause')).not.toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: /Collecter depuis/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Réactiver|Réessayer maintenant/i })).not.toBeInTheDocument()
    expect(calls.some(c => c.url === '/sources/overview' || c.url === '/collection/status')).toBe(false)
  })

  it('shows no model card: the model downloads by itself', async () => {
    // Issue #344 (owner Q10, 2026-12-05): "Auto-download at start", no UI.
    renderPage()
    expect(await screen.findByText('Données')).toBeInTheDocument()
    expect(screen.queryByText('Modèle local de rapprochement')).not.toBeInTheDocument()
    expect(calls.some(c => c.url.startsWith('/embedding-model'))).toBe(false)
  })

  it('removes old expired offers only after a confirmation', async () => {
    renderPage()
    const remove = await screen.findByRole('button', { name: 'Supprimer 120 offres' })
    expect(screen.getByText(/3,5 Go/)).toBeInTheDocument()
    await userEvent.click(remove)
    expect(calls.some(c => c.url === '/settings/data/cleanup')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: /Confirmer la suppression/i })
    expect(dialog).toHaveTextContent(/irréversible/i)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Supprimer' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/settings/data/cleanup', body: { older_than_days: 90 } })
  })

  it('lists what is erased and kept, naming the database backups', async () => {
    // Issue #344, owner Q6 ("Delete, but say it"): the backups made before the erasure are deleted, and said so.
    renderPage()
    const erased = await screen.findByRole('list', { name: 'Ce qui est effacé' })
    expect(within(erased).getAllByRole('listitem').map(li => li.textContent)).toEqual([
      'vos offres enregistrées, masquées et consultées',
      'vos réponses sur les offres',
      'ce que l’application en a déduit',
      'les sauvegardes de la base de données faites avant l’effacement (dossier data/backups)',
    ])
    const kept = screen.getByRole('list', { name: 'Ce qui est conservé' })
    expect(within(kept).getAllByRole('listitem').map(li => li.textContent)).toEqual([
      'les offres collectées',
      'votre profil et vos réglages',
      'votre suivi de candidatures, si la case est cochée',
    ])
  })

  it('has only the tracker option, on by default, and no calibration or lab option', async () => {
    // Issue #344, owner Q5: "Tracker checkbox only"; the lab purge is never offered, even with a lab.
    routes['GET /privacy/erase'] = { state: null, pending: false, running: false, lab_present: true }
    renderPage()
    expect(await screen.findByRole('checkbox', { name: 'Conserver mon suivi de candidatures' })).toBeChecked()
    expect(screen.getAllByRole('checkbox')).toHaveLength(1)
    expect(screen.queryByRole('checkbox', { name: /calibration|laboratoire/i })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Effacer mon activité' }))
    expect(screen.getByRole('alertdialog', { name: 'Effacer mon activité' })).not.toHaveTextContent(/laboratoire/i)
  })

  it('erases after one confirmation that names the backups and sends keep_tracker only', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Conserver mon suivi de candidatures' }))
    await userEvent.click(screen.getByRole('button', { name: 'Effacer mon activité' }))
    expect(calls.some(c => c.method === 'POST' && c.url === '/privacy/erase')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Effacer mon activité' })
    expect(dialog).toHaveTextContent('Effacer votre activité et les sauvegardes de la base faites avant ? C’est irréversible.')
    routes['GET /privacy/erase'] = routes['POST /privacy/erase']
    await userEvent.click(within(dialog).getByRole('button', { name: 'Effacer' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/erase', body: { confirm: true, keep_tracker: false } })
    expect(await screen.findByText(/\) : toutes les vérifications sont passées\./)).toBeInTheDocument()
  })

  it('shows a blocked erasure and retries it', async () => {
    routes['GET /privacy/erase'] = {
      state: 'BLOCKED', pending: true, running: false, last_state: 'WAL_TRUNCATED', last_error: 'file_locked: jobs-1.db',
    }
    renderPage()
    expect(await screen.findByText(/file_locked: jobs-1.db/)).toBeInTheDocument()
    expect(screen.queryByText(/\) : toutes les vérifications sont passées\./)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Reprendre l’effacement' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/erase/retry', body: undefined })
  })

  it('shows a running erasure without its step code', async () => {
    routes['GET /privacy/erase'] = { state: 'DB_ERASED', pending: true, running: true }
    renderPage()
    expect(await screen.findByText('Effacement en cours…')).toBeInTheDocument()
    expect(screen.queryByText(/DB_ERASED/)).not.toBeInTheDocument()
  })

  it('reports a section that cannot load', async () => {
    delete routes['GET /settings/data']
    renderPage()
    expect(await screen.findByText(/Impossible de charger cette section\. L'application est-elle toujours lancée \?/i)).toBeInTheDocument()
  })
})
