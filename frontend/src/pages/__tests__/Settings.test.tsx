import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import type { SchedulerStatus } from '../../api/client'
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

const cleared = vi.fn()
vi.mock('../../api/feedbackOutbox', async importOriginal => ({
  ...await importOriginal<typeof import('../../api/feedbackOutbox')>(),
  clearLocalData: () => { cleared(); return Promise.resolve() },
}))

vi.mock('axios', () => {
  const client = {
    get: (url: string) => respond('GET')(url),
    post: (url: string, body?: unknown) => respond('POST')(url, body),
    put: (url: string, body?: unknown) => respond('PUT')(url, body),
    patch: (url: string, body?: unknown) => respond('PATCH')(url, body),
  }
  return { default: { create: () => client } }
})

const scheduler: SchedulerStatus = {
  paused: false,
  background: { enabled: true, daily_time: '08:00' },
  schedules: [
    {
      id: 'pipeline_daily', source_id: 'pipeline', label: 'Daily search', enabled: true,
      startup_policy: 'when_profile_saved', daily: true, due: false, next_run_at: '2026-10-31T07:00:00+00:00',
      is_running: false,
      last_execution: { id: 'e1', trigger: 'startup', status: 'completed', started_at: '2026-10-30T07:00:00+00:00', finished_at: '2026-10-30T07:04:00+00:00', error: null },
    },
    {
      id: 'hellowork_daily', source_id: 'hellowork', label: 'HelloWork daily scan', enabled: true,
      startup_policy: 'when_opted_in', daily: false, due: false, next_run_at: null, is_running: false,
      last_execution: { id: 'e2', trigger: 'manual', status: 'failed', started_at: '2026-10-29T10:00:00+00:00', finished_at: '2026-10-29T10:01:00+00:00', error: 'hellowork did not complete (run_ref=x)' },
    },
  ],
}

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
    'GET /settings/background': { enabled: true, daily_time: '08:00' },
    'GET /scheduler/status': scheduler,
    'PUT /settings/background': { enabled: false, daily_time: '08:00' },
    'POST /scheduler/run/pipeline_daily': { exec_id: 'e3', status: 'started' },
    'GET /settings/data': {
      database_bytes: 3.5 * 2 ** 30, offers: { active: 1200, expired: 340 },
      removable_expired: { '30': 300, '90': 120, '180': 40 }, backups: [], cleanup: { state: 'idle' },
    },
    'POST /settings/data/cleanup': { state: 'running' },
    'GET /privacy/learning': { paused: false, reset_at: null },
    'PUT /privacy/learning/pause': { paused: true, reset_at: null },
    'POST /privacy/learning/reset': { paused: false, reset_at: '2026-11-05T10:00:00+00:00', cleared: {} },
    'GET /privacy/erase': { state: null, pending: false, running: false },
    'POST /privacy/erase': { state: 'COMPLETE', pending: false, running: false, completed_at: '2026-11-05T11:00:00+00:00' },
    'POST /privacy/erase/retry': { state: 'COMPLETE', pending: false, running: false, completed_at: '2026-11-05T11:00:00+00:00' },
    'GET /privacy/delete-all': { state: null, pending: false, running: false, restart_required: false },
    'POST /privacy/delete-all': { state: 'COMPLETE', pending: false, running: false, restart_required: true },
  }
})

describe('Settings › Sources and background', () => {
  it('turns background collection off', async () => {
    renderPage()
    const toggle = await screen.findByRole('switch', { name: /Collecter en arrière-plan/i })
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(toggle)
    expect(calls).toContainEqual({ method: 'PUT', url: '/settings/background', body: { enabled: false } })
  })

  it('saves the daily time', async () => {
    renderPage()
    const input = await screen.findByLabelText(/Heure quotidienne \(heure locale\)/i)
    await userEvent.clear(input)
    await userEvent.type(input, '07:30')
    await userEvent.click(screen.getByRole('button', { name: /Enregistrer l'heure/i }))
    expect(calls).toContainEqual({ method: 'PUT', url: '/settings/background', body: { daily_time: '07:30' } })
  })

  it('shows each daily run in plain words and starts one now', async () => {
    renderPage()
    const search = await screen.findByRole('listitem', { name: 'Recherche quotidienne' })
    expect(within(search).getByText(/Prochaine exécution :/i)).toBeInTheDocument()
    const scan = screen.getByRole('listitem', { name: 'Collecte HelloWork' })
    expect(within(scan).getByText(/Seulement quand vous la lancez : activez la source ci-dessous pour une exécution quotidienne\./i)).toBeInTheDocument()
    expect(within(scan).getByText(/Elle n'a pas abouti\. Elle sera relancée automatiquement, ou relancez-la maintenant\./i)).toBeInTheDocument()
    expect(within(scan).queryByText(/run_ref/)).not.toBeInTheDocument()

    await userEvent.click(within(search).getByRole('button', { name: /Lancer maintenant/i }))
    expect(calls).toContainEqual({ method: 'POST', url: '/scheduler/run/pipeline_daily', body: undefined })
  })

  it('says nothing runs daily while background collection is off', async () => {
    routes['GET /scheduler/status'] = {
      ...scheduler, background: { enabled: false, daily_time: '08:00' },
      schedules: scheduler.schedules.map(s => ({ ...s, daily: false, next_run_at: null })),
    }
    renderPage()
    const search = await screen.findByRole('listitem', { name: 'Recherche quotidienne' })
    expect(within(search).getByText(/La collecte en arrière-plan est désactivée : seulement quand vous la lancez\./i)).toBeInTheDocument()
    expect(within(search).queryByText(/saved your profile/i)).not.toBeInTheDocument()
    const scan = screen.getByRole('listitem', { name: 'Collecte HelloWork' })
    expect(within(scan).queryByText(/Seulement quand vous la lancez : activez la source ci-dessous pour une exécution quotidienne\./i)).not.toBeInTheDocument()
  })

  it('shows no Sources section and no collection-paused notice', async () => {
    // Issue #344 (owner 2026-12-05/06): every source is on; the freeze is gone.
    renderPage()
    expect(await screen.findByRole('switch', { name: /Collecter en arrière-plan/i })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Sources' })).not.toBeInTheDocument()
    expect(screen.queryByText('Collecte en pause')).not.toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: /Collecter depuis/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Réactiver|Réessayer maintenant/i })).not.toBeInTheDocument()
    expect(calls.some(c => c.url === '/sources/overview' || c.url === '/collection/status')).toBe(false)
  })

  it('shows no model card: the model downloads by itself', async () => {
    // Issue #344 (owner Q10, 2026-12-05): "Auto-download at start", no UI.
    renderPage()
    expect(await screen.findByRole('switch', { name: /Collecter en arrière-plan/i })).toBeInTheDocument()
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

  it('pauses learning', async () => {
    renderPage()
    const toggle = await screen.findByRole('switch', { name: /Mettre l’apprentissage en pause/i })
    await userEvent.click(toggle)
    expect(calls).toContainEqual({ method: 'PUT', url: '/privacy/learning/pause', body: { paused: true } })
  })

  it('resets learning only after a confirmation', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Réinitialiser l’apprentissage' }))
    expect(calls.some(c => c.url === '/privacy/learning/reset')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Réinitialiser l’apprentissage' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Réinitialiser' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/learning/reset', body: { confirm: true } })
  })

  it('keeps the tracker and the calibration answers by default (owner decision D6)', async () => {
    renderPage()
    expect(await screen.findByRole('checkbox', { name: 'Conserver mon suivi de candidatures' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Effacer aussi mes réponses de calibration' })).not.toBeChecked()
    await userEvent.click(screen.getByRole('button', { name: 'Effacer mon activité' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Effacer mon activité' })
    routes['GET /privacy/erase'] = routes['POST /privacy/erase']
    await userEvent.click(within(dialog).getByRole('button', { name: 'Effacer' }))
    expect(calls).toContainEqual({
      method: 'POST', url: '/privacy/erase', body: { confirm: true, keep_tracker: true, erase_calibration: false },
    })
  })

  it('erases activity only after a confirmation, with the chosen options', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Conserver mon suivi de candidatures' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Effacer aussi mes réponses de calibration' }))
    await userEvent.click(screen.getByRole('button', { name: 'Effacer mon activité' }))
    expect(calls.some(c => c.method === 'POST' && c.url === '/privacy/erase')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Effacer mon activité' })
    routes['GET /privacy/erase'] = routes['POST /privacy/erase']
    await userEvent.click(within(dialog).getByRole('button', { name: 'Effacer' }))
    expect(calls).toContainEqual({
      method: 'POST', url: '/privacy/erase', body: { confirm: true, keep_tracker: false, erase_calibration: true },
    })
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

  it('offers the lab purge only when a lab exists, with its own confirmation', async () => {
    routes['GET /privacy/erase'] = { state: null, pending: false, running: false, lab_present: true }
    renderPage()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Effacer aussi les données du laboratoire' }))
    await userEvent.click(screen.getByRole('button', { name: 'Effacer mon activité' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Effacer mon activité' })
    expect(within(dialog).getByText(/Les bases du laboratoire, ses expériences et ses rapports sont aussi supprimés\. La production doit utiliser la stratégie par défaut\./)).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Effacer' }))
    expect(calls).toContainEqual({
      method: 'POST', url: '/privacy/erase',
      body: { confirm: true, keep_tracker: true, erase_calibration: false, purge_lab: true, confirm_lab: true },
    })
  })

  it('deletes all data only after a confirmation and asks for a restart', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer toutes les données de l’application' }))
    expect(calls.some(c => c.method === 'POST' && c.url === '/privacy/delete-all')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Supprimer toutes les données de l’application' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Tout supprimer' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/delete-all', body: { confirm: true } })
    expect(await screen.findByText(/Toutes les données de l’application ont été supprimées/)).toBeInTheDocument()
  })

  it('explains a blocked deletion resumes at the next start', async () => {
    routes['GET /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, last_error: 'file_locked: jobs.db',
    }
    renderPage()
    expect(await screen.findByText(/file_locked: jobs.db/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Réessayer la suppression' })).toBeInTheDocument()
  })

  it('follows a deletion across the backend restart and clears local data only once confirmed', async () => {
    cleared.mockClear()
    routes['POST /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, restarting: true,
      auto_restarts: 1, last_error: 'file_locked: jobs.db',
    }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer toutes les données de l’application' }))
    delete routes['GET /privacy/delete-all']                       // the backend is restarting
    const dialog = screen.getByRole('alertdialog', { name: 'Supprimer toutes les données de l’application' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Tout supprimer' }))
    expect(await screen.findByText(/Fin de la suppression : l’application redémarre pour libérer ses fichiers\. Cela prend quelques secondes\./i)).toBeInTheDocument()
    expect(screen.queryByText(/file_locked/)).not.toBeInTheDocument()   // no raw error on the normal path
    await new Promise(r => setTimeout(r, 2500))                    // a poll fails meanwhile
    expect(screen.getByText(/Fin de la suppression : l’application redémarre pour libérer ses fichiers\. Cela prend quelques secondes\./i)).toBeInTheDocument()
    expect(screen.queryByText(/Impossible de charger cette section\. L'application est-elle toujours lancée \?/i)).not.toBeInTheDocument()
    expect(cleared).not.toHaveBeenCalled()
    routes['GET /privacy/delete-all'] = {
      state: 'COMPLETE', pending: false, running: false, restart_required: false, restarting: false,
      completed_at: '2026-11-06T12:00:00+00:00',
    }
    expect(await screen.findByText(/Toutes les données de l’application ont été supprimées\. L’application a redémarré et démarre comme au premier lancement\./, {}, { timeout: 5000 })).toBeInTheDocument()
    expect(cleared).toHaveBeenCalled()
  }, 15000)

  it('clears local data once per completed deletion, not on every visit', async () => {
    cleared.mockClear()
    localStorage.clear()
    routes['GET /privacy/delete-all'] = {
      state: 'COMPLETE', pending: false, running: false, restart_required: false, restarting: false,
      completed_at: '2026-11-06T12:00:00+00:00',
    }
    const first = renderPage()
    expect(await screen.findByText(/Toutes les données de l’application ont été supprimées\. L’application a redémarré et démarre comme au premier lancement\./)).toBeInTheDocument()
    await vi.waitFor(() => expect(localStorage.getItem('fyj-delete-all-cleared')).toBe('2026-11-06T12:00:00+00:00'))
    expect(cleared).toHaveBeenCalledTimes(1)
    first.unmount()
    renderPage()
    expect(await screen.findByText(/Toutes les données de l’application ont été supprimées\. L’application a redémarré et démarre comme au premier lancement\./)).toBeInTheDocument()
    expect(cleared).toHaveBeenCalledTimes(1)
  })

  it('reads an unreachable backend as the restart even when no poll saw "restarting"', async () => {
    routes['POST /privacy/delete-all'] = {
      state: 'REQUESTED', pending: true, running: true, restart_required: false, restarting: false,
    }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer toutes les données de l’application' }))
    delete routes['GET /privacy/delete-all']                       // gone before any poll
    const dialog = screen.getByRole('alertdialog', { name: 'Supprimer toutes les données de l’application' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Tout supprimer' }))
    await new Promise(r => setTimeout(r, 2500))
    expect(screen.getByText(/Fin de la suppression : l’application redémarre pour libérer ses fichiers\. Cela prend quelques secondes\./i)).toBeInTheDocument()
    expect(screen.queryByText(/Impossible de charger cette section\. L'application est-elle toujours lancée \?/i)).not.toBeInTheDocument()
  }, 10000)

  it('follows a retry until the server reports its result', async () => {
    routes['GET /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, auto_restarts: 1,
      last_error: 'file_locked: jobs.db',
    }
    routes['POST /privacy/delete-all/retry'] = {
      state: 'BLOCKED', pending: true, running: true, restart_required: false, auto_restarts: 1,
      last_error: 'file_locked: jobs.db',
    }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Réessayer la suppression' }))
    expect(await screen.findByText(/Suppression en cours… L’application est indisponible jusqu’à la fin\./)).toBeInTheDocument()
    routes['GET /privacy/delete-all'] = {
      state: 'COMPLETE', pending: false, running: false, restart_required: true, completed_at: '2026-11-06T13:19:43+00:00',
    }
    expect(await screen.findByText(/Fermez l’application puis relancez-la/, {}, { timeout: 5000 })).toBeInTheDocument()
  }, 10000)

  it('explains what to do when the deletion is still blocked after a restart', async () => {
    routes['GET /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, restarting: false,
      auto_restarts: 1, last_error: 'file_locked: jobs.db',
    }
    renderPage()
    expect(await screen.findByText(/\. Fermez tout autre programme qui utilise le dossier de l’application, puis réessayez\. Ou fermez l’application et relancez-la : elle reprend au démarrage\./)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Réessayer la suppression' })).toBeInTheDocument()
  })

  it('reports a section that cannot load', async () => {
    delete routes['GET /settings/data']
    renderPage()
    expect(await screen.findByText(/Impossible de charger cette section\. L'application est-elle toujours lancée \?/i)).toBeInTheDocument()
  })
})
