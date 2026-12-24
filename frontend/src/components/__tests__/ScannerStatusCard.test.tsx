// Issue #81 review (F5): after Resume is accepted, the scanner card must stay
// a disabled "Starting…" while the status still reports the paused scan (the
// cached / not-yet-updated response), and switch to Pause only once the
// backend confirms the scan is running.

import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactElement } from 'react'
import { ScannerStatusCard } from '../ScannerStatusCard'
import { START_HOLD_SAFETY_MS } from '../../utils/scannerControl'

const pausedStatus = {
  enabled: true,
  is_scanning: false,
  state: 'paused' as const,
  progress: null,
  last_scan: {
    id: 'scan-paused', status: 'paused', started_at: '2026-09-26T08:00:00Z',
    completed_at: '2026-09-26T08:05:00Z', jobs_found: 0, jobs_new: 0,
  },
}

function card(status: typeof pausedStatus | Record<string, unknown>, resumeFn: () => Promise<unknown>): ReactElement {
  return (
    <ScannerStatusCard
      name="HelloWork scan"
      queryKey="hellowork-status"
      triggerFn={vi.fn()}
      pauseFn={vi.fn()}
      resumeFn={resumeFn}
      status={status as never}
      avgDurationSeconds={null}
    />
  )
}

describe('ScannerStatusCard — Resume', () => {
  it('holds a disabled Starting… until the backend reports the scan running', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const resumeFn = vi.fn().mockResolvedValue({ scan_id: null, exec_id: 'exec-1' })
    const wrap = (el: ReactElement) => <QueryClientProvider client={client}>{el}</QueryClientProvider>

    const { rerender } = render(wrap(card(pausedStatus, resumeFn)))
    await userEvent.click(screen.getByRole('button', { name: 'Reprendre' }))
    expect(resumeFn).toHaveBeenCalledTimes(1)

    await waitFor(() => expect(screen.getByRole('button', { name: 'Démarrage…' })).toBeDisabled())

    // A refetch still returning the paused scan must not end the hold.
    rerender(wrap(card({ ...pausedStatus }, resumeFn)))
    expect(screen.getByRole('button', { name: 'Démarrage…' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Reprendre' })).toBeNull()

    // Backend confirmation: the scan is running → Pause.
    rerender(wrap(card({
      ...pausedStatus, is_scanning: true, state: 'running',
      last_scan: { ...pausedStatus.last_scan, id: 'scan-resumed', status: 'running', completed_at: null },
    }, resumeFn)))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled())
  })
})

describe('ScannerStatusCard — failed scan', () => {
  const show = (error: string) => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(<QueryClientProvider client={client}>{card({
      enabled: true, is_scanning: false, state: 'idle', progress: null,
      last_scan: { ...pausedStatus.last_scan, status: 'failed', error },
    }, vi.fn())}</QueryClientProvider>)
  }

  it('says that the site refused access', () => {
    show('HelloWork refused access (HTTP 403): this scan could not read any offer.')
    expect(screen.getByText(/HelloWork a refusé l’accès : aucune offre lue/)).toBeInTheDocument()
  })

  it('keeps the plain last attempt for any other failure', () => {
    show('database is locked')
    expect(screen.getByText(/Dernière tentative le/)).toBeInTheDocument()
    expect(screen.queryByText(/refusé/)).toBeNull()
  })
})

// Fake only the card's 1 s tick (setInterval) and its clock (Date); React
// Query and waitFor keep their real setTimeout, so nothing waits for real.
describe('ScannerStatusCard — Starting… hold timing', () => {
  const T0 = new Date('2026-09-26T09:00:00Z').getTime()
  const ETA_TEXT = /restantes \(estimation\)|Plus long que d’habitude|Finalisation/

  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval', 'Date'] })
    vi.setSystemTime(T0)
  })
  afterEach(() => vi.useRealTimers())

  async function clickResume(status: typeof pausedStatus, avgDurationSeconds: number | null = null) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const resumeFn = vi.fn().mockResolvedValue({ scan_id: null, exec_id: 'exec-1' })
    const wrap = (s: Record<string, unknown>) => (
      <QueryClientProvider client={client}>
        <ScannerStatusCard
          name="HelloWork scan" queryKey="hellowork-status" triggerFn={vi.fn()} pauseFn={vi.fn()}
          resumeFn={resumeFn} status={s as never} avgDurationSeconds={avgDurationSeconds}
        />
      </QueryClientProvider>
    )
    const { rerender } = render(wrap(status))
    fireEvent.click(screen.getByRole('button', { name: 'Reprendre' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Démarrage…' })).toBeDisabled())
    return (s: Record<string, unknown>) => rerender(wrap(s))
  }

  it('holds Starting… while unconfirmed, then releases it after the 60 s safety bound', async () => {
    const rerender = await clickResume(pausedStatus)

    act(() => { vi.advanceTimersByTime(START_HOLD_SAFETY_MS - 5_000) })
    rerender({ ...pausedStatus })  // a poll still reporting the paused scan
    expect(screen.getByRole('button', { name: 'Démarrage…' })).toBeDisabled()

    act(() => { vi.advanceTimersByTime(10_000) })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Reprendre' })).toBeEnabled())
  })

  it("shows no ETA from the previous scan during Starting…, and the normal one once running", async () => {
    // The paused scan started 10 min ago; past runs took 5 min on average.
    const oldScan = { ...pausedStatus.last_scan, started_at: new Date(T0 - 600_000).toISOString() }
    const rerender = await clickResume({ ...pausedStatus, last_scan: oldScan }, 300)

    act(() => { vi.advanceTimersByTime(2_000) })
    expect(screen.getByRole('button', { name: 'Démarrage…' })).toBeDisabled()
    expect(screen.queryByText(ETA_TEXT)).toBeNull()
    expect(screen.queryByText(/^~\d+%$/)).toBeNull()

    // The backend confirms the new scan, started 1 min ago → normal estimate.
    rerender({
      ...pausedStatus, is_scanning: true, state: 'running',
      last_scan: {
        ...oldScan, id: 'scan-resumed', status: 'running', completed_at: null,
        started_at: new Date(Date.now() - 60_000).toISOString(),
      },
    })
    await waitFor(() => expect(screen.getByRole('button', { name: 'Pause' })).toBeEnabled())
    expect(screen.getByText(/restantes \(estimation\)/)).toBeInTheDocument()
    expect(screen.getByText('~20%')).toBeInTheDocument()  // 60 s of a 300 s average
  })
})

// HelloWork's bar and ETA are a time-based estimate from its past scans.
describe('ScannerStatusCard — time-based progress', () => {
  const resumedJustNow = {
    ...pausedStatus,
    is_scanning: true,
    state: 'running' as const,
    last_scan: {
      ...pausedStatus.last_scan, status: 'running', completed_at: null,
      started_at: new Date(Date.now() - 10_000).toISOString(),
    },
  }
  function renderCard(status: Record<string, unknown>, avgDurationSeconds: number | null = 9_000) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ScannerStatusCard
          name="HelloWork scan" queryKey="hellowork-status" triggerFn={vi.fn()} pauseFn={vi.fn()}
          resumeFn={vi.fn()} status={status as never} avgDurationSeconds={avgDurationSeconds}
        />
      </QueryClientProvider>,
    )
  }

  it('estimates from the average duration of past scans', () => {
    renderCard({
      ...resumedJustNow,
      last_scan: { ...resumedJustNow.last_scan, started_at: new Date(Date.now() - 60_000).toISOString() },
      progress: { slugs_completed: 3, updated_at: null },
    }, 300)
    expect(screen.getByText('~20%')).toBeInTheDocument()  // 60 s of a 300 s average
  })
})

describe('ScannerStatusCard — before any scan', () => {
  it('does not claim a completed scan when there has been none', () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const neverScanned = { enabled: true, is_scanning: false, state: 'idle', progress: null, last_scan: null }
    render(<QueryClientProvider client={client}>{card(neverScanned, vi.fn())}</QueryClientProvider>)
    expect(screen.getByText('Aucune collecte pour l’instant.')).toBeTruthy()
    expect(screen.queryByText('Terminé')).toBeNull()
    expect(screen.getByText('Inactif')).toBeTruthy()
  })
})

// One line while nothing runs (owner 2026-12-24); a scan under way or left unfinished keeps the card.
describe('ScannerStatusCard — one line at rest', () => {
  const completed = { ...pausedStatus.last_scan, status: 'completed', jobs_found: 30, jobs_new: 5 }
  const idle = { ...pausedStatus, state: 'idle', last_scan: completed }
  function show(status: Record<string, unknown>, triggerFn = vi.fn().mockResolvedValue({ scan_id: 'scan-new' })) {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ScannerStatusCard
          name="HelloWork scan" queryKey="hellowork-status" triggerFn={triggerFn} pauseFn={vi.fn()}
          resumeFn={vi.fn()} status={status as never} avgDurationSeconds={null}
        />
      </QueryClientProvider>,
    )
    return triggerFn
  }

  it.each([
    ['a completed scan', completed, '30 trouvées · 5 nouvelles'],
    ['a refused scan', { ...completed, status: 'failed', error: 'HelloWork refused access (HTTP 403)' }, 'HelloWork a refusé l’accès'],
    ['no scan yet', null, 'Aucune collecte pour l’instant.'],
  ])('sums up %s, with the way to start one', (_, last_scan, text) => {
    show({ ...idle, last_scan })
    expect(screen.getByTestId('scanner-line')).toHaveTextContent(text)
    expect(screen.getByRole('button', { name: 'Lancer la collecte' })).toBeEnabled()
  })

  it('gives way to the card as soon as a scan is asked for', async () => {
    const triggerFn = show(idle)
    await userEvent.click(screen.getByRole('button', { name: 'Lancer la collecte' }))
    expect(triggerFn).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Démarrage…' })).toBeDisabled())
    expect(screen.queryByTestId('scanner-line')).toBeNull()
    expect(screen.getByText('Recherche en cours…')).toBeInTheDocument()
  })

  it.each(['running', 'pausing', 'paused', 'interrupted', 'rate_limited'])('keeps the card for a %s scan', state => {
    show({ ...pausedStatus, state, is_scanning: state === 'running' || state === 'pausing' })
    expect(screen.queryByTestId('scanner-line')).toBeNull()
    expect(screen.getByText('HelloWork scan')).toBeInTheDocument()
  })
})
