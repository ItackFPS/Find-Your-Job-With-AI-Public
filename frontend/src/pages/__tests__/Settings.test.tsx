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
  }
})

describe('Settings', () => {
  it('Paramètres shows only Données', async () => {
    const { container } = renderPage()
    expect(await screen.findByText('Données')).toBeInTheDocument()
    // exactly one card after the page's own heading block: Données
    const cards = Array.from(container.querySelector('h1')!.parentElement!.parentElement!.children).slice(1)
    expect(cards.map(c => c.textContent?.startsWith('Données'))).toEqual([true])
    expect(screen.queryByRole('button', { name: 'Effacer mon activité' })).not.toBeInTheDocument()
    expect(screen.queryByText('Supprimer toutes les données de l’application')).not.toBeInTheDocument()   // owner Q7
    expect(screen.getByText('Vos données sur cet ordinateur.')).toBeInTheDocument()
    expect(screen.queryByText('Collecte en arrière-plan')).not.toBeInTheDocument()
    expect(screen.queryByText('Apprentissage')).not.toBeInTheDocument()   // removed (issue #344, owner Q4)
    expect(screen.queryByText('Exécutions quotidiennes')).not.toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: /Démarrer avec Windows|Collecter en arrière-plan/i })).not.toBeInTheDocument()
    expect(calls.some(c => ['/settings/background', '/settings/autostart', '/scheduler/status'].includes(c.url))).toBe(false)
    expect(calls.some(c => c.url.startsWith('/privacy/learning') || c.url === '/privacy/recorded')).toBe(false)
    expect(calls.some(c => c.url.startsWith('/privacy/'))).toBe(false)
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

  it('offers to compact alone when nothing is to be removed but the file holds free space', async () => {
    routes['GET /settings/data'] = {
      database_bytes: 4.5 * 2 ** 30, offers: { active: 900, expired: 0 },
      removable_expired: { '30': 0, '90': 0, '180': 0 }, reclaimable_bytes: 4 * 2 ** 30, backups: [], cleanup: { state: 'idle' },
    }
    renderPage()
    const compact = await screen.findByRole('button', { name: 'Compacter la base (libère environ 4 Go)' })
    await userEvent.click(compact)
    expect(calls.some(c => c.url === '/settings/data/cleanup')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: /Confirmer le compactage/i })
    expect(dialog).toHaveTextContent(/Aucune offre n'est supprimée/i)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Compacter' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/settings/data/cleanup', body: { older_than_days: 90 } })
  })

  it('offers nothing when there is nothing to remove or compact', async () => {
    routes['GET /settings/data'] = {
      database_bytes: 2 ** 20, offers: { active: 9, expired: 0 },
      removable_expired: { '30': 0, '90': 0, '180': 0 }, reclaimable_bytes: 4096, backups: [], cleanup: { state: 'idle' },
    }
    renderPage()
    expect(await screen.findByRole('button', { name: 'Rien à supprimer' })).toBeDisabled()
  })

  it('reports a section that cannot load', async () => {
    delete routes['GET /settings/data']
    renderPage()
    expect(await screen.findByText(/Impossible de charger cette section\. L'application est-elle toujours lancée \?/i)).toBeInTheDocument()
  })
})
