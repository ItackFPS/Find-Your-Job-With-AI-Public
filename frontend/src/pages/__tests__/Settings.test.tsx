import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ToastProvider } from '../../components'
import type { CollectionCollector, SchedulerStatus, SourceOverview } from '../../api/client'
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

const sources: SourceOverview[] = [
  {
    name: 'france-travail-web', type: 'france_travail_web', access_class: 'public_page', available: true, collected: true, choice: null,
    last_run: { started_at: '2026-10-30T07:00:00+00:00', status: 'completed', reason: null, collected: 40, accepted: 12, errors: 0 },
    breaker: null,
  },
  {
    name: 'bundesagentur', type: 'bundesagentur', access_class: 'official', available: true, collected: true, choice: null,
    last_run: { started_at: '2026-10-30T07:00:00+00:00', status: 'failed', reason: 'The site did not answer', collected: 0, accepted: 0, errors: 1 },
    breaker: { source: 'bundesagentur', consecutive_failures: 3, paused: true, paused_until: '2026-10-30T12:00:00+00:00', last_failure_reason: 'timeout' },
  },
  {
    name: 'indeed', type: 'indeed', access_class: 'unofficial', available: true, collected: false,
    choice: { enabled: false, chosen_at: null }, last_run: null, breaker: null,
  },
]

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
    'GET /embedding-model': { state: 'ready', total_bytes: 1, downloaded_bytes: 1, error: null },
    'GET /settings/background': { enabled: true, daily_time: '08:00' },
    'GET /scheduler/status': scheduler,
    'GET /sources/overview': { sources },
    'PUT /settings/background': { enabled: false, daily_time: '08:00' },
    'POST /scheduler/run/pipeline_daily': { exec_id: 'e3', status: 'started' },
    'PUT /sources/indeed/choice': { enabled: true, chosen_at: '2026-10-30T09:00:00+00:00' },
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
    'POST /sources/bundesagentur/breaker/reset': { source: 'bundesagentur', consecutive_failures: 0, paused: false, paused_until: null, last_failure_reason: null },
  }
})

describe('Settings › Sources and background', () => {
  it('turns background collection off', async () => {
    renderPage()
    const toggle = await screen.findByRole('switch', { name: /collect in the background/i })
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(toggle)
    expect(calls).toContainEqual({ method: 'PUT', url: '/settings/background', body: { enabled: false } })
  })

  it('saves the daily time', async () => {
    renderPage()
    const input = await screen.findByLabelText(/daily time/i)
    await userEvent.clear(input)
    await userEvent.type(input, '07:30')
    await userEvent.click(screen.getByRole('button', { name: /save time/i }))
    expect(calls).toContainEqual({ method: 'PUT', url: '/settings/background', body: { daily_time: '07:30' } })
  })

  it('shows each daily run in plain words and starts one now', async () => {
    renderPage()
    const search = await screen.findByRole('listitem', { name: 'Daily search' })
    expect(within(search).getByText(/next run:/i)).toBeInTheDocument()
    const scan = screen.getByRole('listitem', { name: 'HelloWork scan' })
    expect(within(scan).getByText(/turn the source on below/i)).toBeInTheDocument()
    expect(within(scan).getByText(/it did not finish/i)).toBeInTheDocument()
    expect(within(scan).queryByText(/run_ref/)).not.toBeInTheDocument()

    await userEvent.click(within(search).getByRole('button', { name: /run now/i }))
    expect(calls).toContainEqual({ method: 'POST', url: '/scheduler/run/pipeline_daily', body: undefined })
  })

  it('says nothing runs daily while background collection is off', async () => {
    routes['GET /scheduler/status'] = {
      ...scheduler, background: { enabled: false, daily_time: '08:00' },
      schedules: scheduler.schedules.map(s => ({ ...s, daily: false, next_run_at: null })),
    }
    renderPage()
    const search = await screen.findByRole('listitem', { name: 'Daily search' })
    expect(within(search).getByText(/background collection is off/i)).toBeInTheDocument()
    expect(within(search).queryByText(/saved your profile/i)).not.toBeInTheDocument()
    const scan = screen.getByRole('listitem', { name: 'HelloWork scan' })
    expect(within(scan).queryByText(/turn the source on below/i)).not.toBeInTheDocument()
  })

  it('groups sources by kind with their latest result', async () => {
    renderPage()
    const official = await screen.findByRole('region', { name: /official and public sources/i })
    const ftw = within(official).getByRole('listitem', { name: 'France Travail (website)' })
    expect(within(ftw).getByText('Public pages')).toBeInTheDocument()
    expect(within(ftw).getByText('40 found, 12 kept')).toBeInTheDocument()
    const unofficial = screen.getByRole('region', { name: /unofficial sources/i })
    expect(within(unofficial).getByRole('listitem', { name: 'Indeed' })).toBeInTheDocument()
    expect(within(official).queryByRole('listitem', { name: 'Indeed' })).not.toBeInTheDocument()
  })

  it('records the choice for an unofficial source after showing its risk', async () => {
    renderPage()
    const indeed = await screen.findByRole('listitem', { name: 'Indeed' })
    expect(within(indeed).getByText(/does not allow automated searches/i)).toBeInTheDocument()
    expect(within(indeed).getByText(/never turned on/i)).toBeInTheDocument()
    await userEvent.click(within(indeed).getByRole('switch', { name: /collect from indeed/i }))
    expect(calls).toContainEqual({ method: 'PUT', url: '/sources/indeed/choice', body: { enabled: true } })
  })

  it('lets the user retry a paused source', async () => {
    renderPage()
    const official = await screen.findByRole('listitem', { name: 'Bundesagentur für Arbeit' })
    expect(within(official).getByText(/paused after 3 failures in a row/i)).toBeInTheDocument()
    await userEvent.click(within(official).getByRole('button', { name: /try again now/i }))
    expect(calls).toContainEqual({ method: 'POST', url: '/sources/bundesagentur/breaker/reset', body: undefined })
  })

  it('shows a breaker pause once, with the last error', async () => {
    // #274 (owner): the last-run reason is hidden while the breaker line says the pause.
    renderPage()
    const official = await screen.findByRole('listitem', { name: 'Bundesagentur für Arbeit' })
    expect(within(official).getByText(/paused after 3 failures in a row/i)).toBeInTheDocument()
    expect(within(official).getByText('Last error: timeout')).toBeInTheDocument()
    expect(within(official).queryByText('The site did not answer')).not.toBeInTheDocument()
    expect(within(official).getByRole('button', { name: /try again now/i })).toBeInTheDocument()
  })

  describe('collection freeze (#320)', () => {
    const collection = (indeed: Partial<CollectionCollector>) => ({
      frozen: true, since: '2026-11-14T09:00:00+00:00', reason: 'x',
      collectors: [
        { type: 'france_travail_web', validated: false, reactivated_at: null, allowed: false },
        { type: 'indeed', validated: true, reactivated_at: null, allowed: false, ...indeed },
      ],
    })

    it('offers to turn a validated, paused collector back on and calls the endpoint', async () => {
      routes['GET /collection/status'] = collection({})
      routes['POST /collection/indeed/reactivate'] = { type: 'indeed', reactivated_at: '2026-11-30T09:00:00+00:00' }
      renderPage()
      const indeed = await screen.findByRole('listitem', { name: 'Indeed' })
      expect(await within(indeed).findByText(/passed its checks/i)).toBeInTheDocument()
      routes['GET /collection/status'] = collection({ allowed: true, reactivated_at: '2026-11-30T09:00:00+00:00' })
      await userEvent.click(within(indeed).getByRole('button', { name: /turn back on/i }))
      expect(calls).toContainEqual({ method: 'POST', url: '/collection/indeed/reactivate', body: undefined })
      expect(await within(indeed).findByText(/turned back on on/i)).toBeInTheDocument()
      expect(within(indeed).queryByRole('button', { name: /turn back on/i })).not.toBeInTheDocument()
      // Indeed's own switch is still off, so the toast must not promise collection.
      expect(await screen.findByText(/turn on “collect from indeed” below to collect from it/i)).toBeInTheDocument()
      expect(screen.queryByText(/collected in the next search/i)).not.toBeInTheDocument()
    })

    it('says a reactivated source that is switched on will be collected in the next search', async () => {
      routes['GET /sources/overview'] = {
        sources: sources.map(s => s.name === 'indeed'
          ? { ...s, collected: true, choice: { enabled: true, chosen_at: '2026-10-30T09:00:00+00:00' } }
          : s),
      }
      routes['GET /collection/status'] = collection({})
      routes['POST /collection/indeed/reactivate'] = { type: 'indeed', reactivated_at: '2026-11-30T09:00:00+00:00' }
      renderPage()
      const indeed = await screen.findByRole('listitem', { name: 'Indeed' })
      await userEvent.click(await within(indeed).findByRole('button', { name: /turn back on/i }))
      expect(await screen.findByText(/collected in the next search/i)).toBeInTheDocument()
    })

    it('explains why a collector that is not validated cannot be turned back on', async () => {
      routes['GET /collection/status'] = collection({})
      renderPage()
      const ftw = await screen.findByRole('listitem', { name: 'France Travail (website)' })
      expect(await within(ftw).findByText(/not passed its checks yet/i)).toBeInTheDocument()
      expect(within(ftw).queryByRole('button', { name: /turn back on/i })).not.toBeInTheDocument()
    })

    it('says a frozen source is paused, not collected', async () => {
      routes['GET /collection/status'] = collection({})
      const { unmount } = renderPage()
      const ftw = await screen.findByRole('listitem', { name: 'France Travail (website)' })
      expect(await within(ftw).findByText('Paused')).toBeInTheDocument()
      expect(within(ftw).queryByText('Collected')).not.toBeInTheDocument()
      // A source that is not configured keeps its label; one with no collector entry too.
      expect(within(screen.getByRole('listitem', { name: 'Indeed' })).getByText('Not collected')).toBeInTheDocument()
      expect(within(screen.getByRole('listitem', { name: 'Bundesagentur für Arbeit' })).getByText('Collected')).toBeInTheDocument()
      unmount()

      // An allowed collector is collected as before.
      routes['GET /collection/status'] = {
        frozen: true, since: '2026-11-14T09:00:00+00:00', reason: 'x',
        collectors: [{ type: 'france_travail_web', validated: true, reactivated_at: '2026-11-20T09:00:00+00:00', allowed: true }],
      }
      renderPage()
      const allowed = await screen.findByRole('listitem', { name: 'France Travail (website)' })
      expect(await within(allowed).findByText(/turned back on on/i)).toBeInTheDocument()
      expect(within(allowed).getByText('Collected')).toBeInTheDocument()
      expect(within(allowed).queryByText('Paused')).not.toBeInTheDocument()
    })

    it('shows when an allowed collector was turned back on, with no action', async () => {
      routes['GET /collection/status'] = collection({ allowed: true, reactivated_at: '2026-11-20T09:00:00+00:00' })
      renderPage()
      const indeed = await screen.findByRole('listitem', { name: 'Indeed' })
      expect(await within(indeed).findByText(/turned back on on/i)).toBeInTheDocument()
      expect(within(indeed).queryByRole('button', { name: /turn back on/i })).not.toBeInTheDocument()
    })
  })

  it('removes old expired offers only after a confirmation', async () => {
    renderPage()
    const remove = await screen.findByRole('button', { name: 'Remove 120 offers' })
    expect(screen.getByText(/3\.5 GB/)).toBeInTheDocument()
    await userEvent.click(remove)
    expect(calls.some(c => c.url === '/settings/data/cleanup')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: /confirm removal/i })
    expect(dialog).toHaveTextContent(/cannot be undone/i)
    await userEvent.click(within(dialog).getByRole('button', { name: 'Remove' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/settings/data/cleanup', body: { older_than_days: 90 } })
  })

  it('pauses learning', async () => {
    renderPage()
    const toggle = await screen.findByRole('switch', { name: /pause learning/i })
    await userEvent.click(toggle)
    expect(calls).toContainEqual({ method: 'PUT', url: '/privacy/learning/pause', body: { paused: true } })
  })

  it('resets learning only after a confirmation', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Reset learning' }))
    expect(calls.some(c => c.url === '/privacy/learning/reset')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Reset learning' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Reset' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/learning/reset', body: { confirm: true } })
  })

  it('keeps the tracker and the calibration answers by default (owner decision D6)', async () => {
    renderPage()
    expect(await screen.findByRole('checkbox', { name: 'Keep my application tracker' })).toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Also erase my calibration answers' })).not.toBeChecked()
    await userEvent.click(screen.getByRole('button', { name: 'Erase my activity' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Erase my activity' })
    routes['GET /privacy/erase'] = routes['POST /privacy/erase']
    await userEvent.click(within(dialog).getByRole('button', { name: 'Erase' }))
    expect(calls).toContainEqual({
      method: 'POST', url: '/privacy/erase', body: { confirm: true, keep_tracker: true, erase_calibration: false },
    })
  })

  it('erases activity only after a confirmation, with the chosen options', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Keep my application tracker' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Also erase my calibration answers' }))
    await userEvent.click(screen.getByRole('button', { name: 'Erase my activity' }))
    expect(calls.some(c => c.method === 'POST' && c.url === '/privacy/erase')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Erase my activity' })
    routes['GET /privacy/erase'] = routes['POST /privacy/erase']
    await userEvent.click(within(dialog).getByRole('button', { name: 'Erase' }))
    expect(calls).toContainEqual({
      method: 'POST', url: '/privacy/erase', body: { confirm: true, keep_tracker: false, erase_calibration: true },
    })
    expect(await screen.findByText(/Erasure complete/)).toBeInTheDocument()
  })

  it('shows a blocked erasure and retries it', async () => {
    routes['GET /privacy/erase'] = {
      state: 'BLOCKED', pending: true, running: false, last_state: 'WAL_TRUNCATED', last_error: 'file_locked: jobs-1.db',
    }
    renderPage()
    expect(await screen.findByText(/file_locked: jobs-1.db/)).toBeInTheDocument()
    expect(screen.queryByText(/Erasure complete/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Retry the erasure' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/erase/retry', body: undefined })
  })

  it('offers the lab purge only when a lab exists, with its own confirmation', async () => {
    routes['GET /privacy/erase'] = { state: null, pending: false, running: false, lab_present: true }
    renderPage()
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Also erase the laboratory data' }))
    await userEvent.click(screen.getByRole('button', { name: 'Erase my activity' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Erase my activity' })
    expect(within(dialog).getByText(/laboratory databases/)).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Erase' }))
    expect(calls).toContainEqual({
      method: 'POST', url: '/privacy/erase',
      body: { confirm: true, keep_tracker: true, erase_calibration: false, purge_lab: true, confirm_lab: true },
    })
  })

  it('deletes all data only after a confirmation and asks for a restart', async () => {
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Delete all application data' }))
    expect(calls.some(c => c.method === 'POST' && c.url === '/privacy/delete-all')).toBe(false)
    const dialog = screen.getByRole('alertdialog', { name: 'Delete all application data' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete everything' }))
    expect(calls).toContainEqual({ method: 'POST', url: '/privacy/delete-all', body: { confirm: true } })
    expect(await screen.findByText(/All application data was deleted/)).toBeInTheDocument()
  })

  it('explains a blocked deletion resumes at the next start', async () => {
    routes['GET /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, last_error: 'file_locked: jobs.db',
    }
    renderPage()
    expect(await screen.findByText(/file_locked: jobs.db/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry the deletion' })).toBeInTheDocument()
  })

  it('follows a deletion across the backend restart and clears local data only once confirmed', async () => {
    cleared.mockClear()
    routes['POST /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, restarting: true,
      auto_restarts: 1, last_error: 'file_locked: jobs.db',
    }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Delete all application data' }))
    delete routes['GET /privacy/delete-all']                       // the backend is restarting
    const dialog = screen.getByRole('alertdialog', { name: 'Delete all application data' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete everything' }))
    expect(await screen.findByText(/the app restarts to release its files/i)).toBeInTheDocument()
    expect(screen.queryByText(/file_locked/)).not.toBeInTheDocument()   // no raw error on the normal path
    await new Promise(r => setTimeout(r, 2500))                    // a poll fails meanwhile
    expect(screen.getByText(/the app restarts to release its files/i)).toBeInTheDocument()
    expect(screen.queryByText(/could not load this section/i)).not.toBeInTheDocument()
    expect(cleared).not.toHaveBeenCalled()
    routes['GET /privacy/delete-all'] = {
      state: 'COMPLETE', pending: false, running: false, restart_required: false, restarting: false,
      completed_at: '2026-11-06T12:00:00+00:00',
    }
    expect(await screen.findByText(/The app restarted/, {}, { timeout: 5000 })).toBeInTheDocument()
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
    expect(await screen.findByText(/The app restarted/)).toBeInTheDocument()
    await vi.waitFor(() => expect(localStorage.getItem('fyj-delete-all-cleared')).toBe('2026-11-06T12:00:00+00:00'))
    expect(cleared).toHaveBeenCalledTimes(1)
    first.unmount()
    renderPage()
    expect(await screen.findByText(/The app restarted/)).toBeInTheDocument()
    expect(cleared).toHaveBeenCalledTimes(1)
  })

  it('reads an unreachable backend as the restart even when no poll saw "restarting"', async () => {
    routes['POST /privacy/delete-all'] = {
      state: 'REQUESTED', pending: true, running: true, restart_required: false, restarting: false,
    }
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Delete all application data' }))
    delete routes['GET /privacy/delete-all']                       // gone before any poll
    const dialog = screen.getByRole('alertdialog', { name: 'Delete all application data' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete everything' }))
    await new Promise(r => setTimeout(r, 2500))
    expect(screen.getByText(/the app restarts to release its files/i)).toBeInTheDocument()
    expect(screen.queryByText(/could not load this section/i)).not.toBeInTheDocument()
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
    await userEvent.click(await screen.findByRole('button', { name: 'Retry the deletion' }))
    expect(await screen.findByText(/Deleting/)).toBeInTheDocument()
    routes['GET /privacy/delete-all'] = {
      state: 'COMPLETE', pending: false, running: false, restart_required: true, completed_at: '2026-11-06T13:19:43+00:00',
    }
    expect(await screen.findByText(/Close the application and start it again/, {}, { timeout: 5000 })).toBeInTheDocument()
  }, 10000)

  it('explains what to do when the deletion is still blocked after a restart', async () => {
    routes['GET /privacy/delete-all'] = {
      state: 'BLOCKED', pending: true, running: false, restart_required: false, restarting: false,
      auto_restarts: 1, last_error: 'file_locked: jobs.db',
    }
    renderPage()
    expect(await screen.findByText(/still not finished after a restart/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry the deletion' })).toBeInTheDocument()
  })

  it('reports a section that cannot load', async () => {
    delete routes['GET /sources/overview']
    renderPage()
    expect(await screen.findByText(/could not load this section/i)).toBeInTheDocument()
  })
})
