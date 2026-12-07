import { useEffect, useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  countJobs, getDashboard, startRun,
  getHelloWorkStatus, triggerHelloWorkScan, listHelloWorkScans,
  pauseHelloWorkScan, resumeHelloWorkScan,
  type ScanState, type HelloWorkScanProgress,
} from '../api/client'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import {
  Card, StatusBadge, ProgressBar, EmptyState, LoadingState, GettingStarted, TodayCard,
  CurrentRunCard, ConnectionBadge, type CurrentRun,
} from '../components'
import { usePipelineEvents } from '../hooks/usePipelineEvents'
import {
  formatDateTime, scannerControl, scannerProgressLabel,
  startHoldEnded, type StartHold,
} from '../utils'

// ---------------------------------------------------------------------------
// HelloWork scanner status card — surfaces the same status already polled on
// the Pipeline page (getHelloWorkStatus), shown here too since it runs
// independently of the main pipeline run.
//
// HelloWork exposes no progress fraction, so its percentage/ETA are an
// ESTIMATE from the average duration of its own past completed scans against
// elapsed time since `started_at`, capped below 100% while running. It exposes
// (issue #81) the persisted scan `state` (Pause/Resume control) and the
// durable checkpoint `progress` (metier pages done).
// ---------------------------------------------------------------------------

interface ScannerStatus {
  enabled: boolean
  is_scanning: boolean
  last_scan: { id: string; status: string; started_at: string; completed_at: string | null; jobs_found: number; jobs_new: number } | null
  state?: ScanState
  progress?: HelloWorkScanProgress | null
  resume_after?: string | null
}

// Based on this scanner's own past completed scans — labeled "(estimated)"
// wherever it's shown since a scanner's runs can vary (e.g. rate-limited
// retries), but any real history is better than no estimate at all.
function averageDurationSeconds(scans: { status: string; started_at: string; completed_at: string | null }[] | undefined): number | null {
  if (!scans) return null
  const durations = scans
    .filter(s => s.status === 'completed' && s.completed_at)
    .map(s => (new Date(s.completed_at!).getTime() - new Date(s.started_at).getTime()) / 1000)
    .filter(d => d > 0)
  if (durations.length === 0) return null
  return durations.reduce((a, b) => a + b, 0) / durations.length
}

// Human-friendly duration for the ETA line (minutes/hours), kept local to this card.
function formatEta(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const totalMinutes = Math.round(seconds / 60)
  if (totalMinutes < 60) return `${totalMinutes}m`
  const hours = Math.floor(totalMinutes / 60)
  const minutes = totalMinutes % 60
  return minutes > 0 ? `${hours}h ${minutes}m` : `${hours}h`
}

export function ScannerStatusCard({ name, queryKey, triggerFn, pauseFn, resumeFn, status, avgDurationSeconds }: {
  name: string
  queryKey: string
  triggerFn: () => Promise<{ scan_id: string }>
  pauseFn: () => Promise<unknown>
  resumeFn: () => Promise<unknown>
  status: ScannerStatus | undefined
  avgDurationSeconds: number | null
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  // Set when Scan now / Resume is accepted; cleared only once the backend
  // confirms the start (see startHoldEnded in utils/scannerControl.ts).
  const [startHold, setStartHold] = useState<StartHold | null>(null)
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (startHold && status && startHoldEnded(startHold, status, now)) setStartHold(null)
  }, [startHold, status, now])

  const holdUntilStarted = () => {
    setStartHold({ fromScanId: status?.last_scan?.id ?? null, since: Date.now() })
    queryClient.invalidateQueries({ queryKey: [queryKey] })
  }

  const { mutate: triggerScan, isPending: scanPending } = useMutation({
    mutationFn: triggerFn,
    onSuccess: holdUntilStarted,
  })

  const { mutate: pauseScan, isPending: pausePending } = useMutation({
    mutationFn: pauseFn,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: [queryKey] }),
  })

  const { mutate: resumeScan, isPending: resumePending } = useMutation({
    mutationFn: resumeFn,
    onSuccess: holdUntilStarted,
  })

  const isActivelyScanning = scanPending || resumePending || (status?.is_scanning ?? false) || startHold !== null

  useEffect(() => {
    if (!isActivelyScanning) return
    const id = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(id)
  }, [isActivelyScanning])

  if (!status || !status.enabled) return null
  const scan = status.last_scan
  // An accepted Scan now/Resume reads as "Starting…" until the backend confirms it.
  const control = scannerControl(
    status,
    scanPending || pausePending || resumePending,
    startHold !== null && !status.is_scanning,
  )
  const progressLabel = scannerProgressLabel(status.progress)
  const onControl = () => {
    if (control.action === 'pause') pauseScan()
    else if (control.action === 'resume') resumeScan()
    else if (control.action === 'scan') triggerScan()
  }
  const controlEnabled = !control.disabled && control.action !== 'none'

  // Only a scan the backend reports running has a meaningful started_at:
  // while "Starting…" is shown, last_scan is still the previous run, so the
  // bar stays indeterminate until the new scan is confirmed.
  let estimate: { pct: number; etaLabel: string } | null = null
  if (status.is_scanning && scan?.started_at && avgDurationSeconds) {
    const elapsed = (now - new Date(scan.started_at).getTime()) / 1000
    const pct = Math.max(1, Math.min(97, Math.round((elapsed / avgDurationSeconds) * 100)))
    const remaining = avgDurationSeconds - elapsed
    const etaLabel = remaining > 5
      ? t('dashboard.scanner.etaRemaining', { eta: formatEta(remaining) })
      : elapsed > avgDurationSeconds * 1.3
        ? t('dashboard.scanner.slow')
        : t('dashboard.scanner.finishing')
    estimate = { pct, etaLabel }
  }

  return (
    <Card>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 'var(--space-3)' }}>
        <div style={{ fontWeight: 'var(--font-weight-semibold)' }}>{name}</div>
        <div style={{ display: 'flex', gap: 'var(--space-2)', alignItems: 'center' }}>
          <StatusBadge status={control.state === 'idle' ? (scan?.status ?? 'idle') : control.state} />
          <button
            onClick={onControl}
            disabled={!controlEnabled}
            style={{
              background: 'transparent',
              border: `1px solid ${controlEnabled ? 'var(--color-accent)' : 'var(--color-border)'}`,
              borderRadius: 'var(--radius-sm)',
              padding: '0.2rem 0.65rem',
              fontSize: 'var(--font-size-xs)',
              cursor: controlEnabled ? 'pointer' : 'not-allowed',
              color: controlEnabled ? 'var(--color-accent)' : 'var(--color-muted)',
            }}
          >
            {control.label}
          </button>
        </div>
      </div>
      {isActivelyScanning ? (
        <div>
          {estimate ? (
            <>
              <ProgressBar value={estimate.pct} tone="accent" label={t('dashboard.scanner.searching')} rightLabel={`~${estimate.pct}%`} />
              <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)', marginTop: '0.3rem' }}>{estimate.etaLabel}</div>
            </>
          ) : (
            <ProgressBar indeterminate tone="accent" label={t('dashboard.scanner.searching')} />
          )}
          {progressLabel && (
            <div style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)', marginTop: '0.3rem' }}>{progressLabel}</div>
          )}
        </div>
      ) : control.state === 'paused' || control.state === 'interrupted' || control.state === 'rate_limited' ? (
        <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
          {control.state === 'paused' ? t('dashboard.scanner.paused')
            : control.state === 'rate_limited'
              ? status.resume_after
                ? t('dashboard.scanner.rateLimitedUntil', { time: formatDateTime(status.resume_after) })
                : t('dashboard.scanner.rateLimited')
              : t('dashboard.scanner.interrupted')}
          {progressLabel ? ` · ${progressLabel}` : ''}
        </div>
      ) : scan ? (
        <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
          {scan.status === 'completed'
            ? t('dashboard.scanner.foundNew', { found: scan.jobs_found, new: scan.jobs_new })
            : t('dashboard.scanner.lastAttempt', { date: formatDateTime(scan.started_at) })}
        </div>
      ) : (
        <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>{t('dashboard.scanner.noScans')}</div>
      )}
    </Card>
  )
}

function ScannerStatusRow() {
  const { t } = useTranslation()
  const { data: hwStatus } = useQuery({ queryKey: ['hellowork-status'], queryFn: getHelloWorkStatus, refetchInterval: 5000 })
  const { data: hwScans } = useQuery({ queryKey: ['hellowork-scans'], queryFn: () => listHelloWorkScans(20), enabled: hwStatus?.enabled === true })

  if (!hwStatus || !hwStatus.enabled) return null

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 'var(--space-4)', marginBottom: 'var(--space-5)' }}>
      <ScannerStatusCard name={t('dashboard.scanner.hellowork')} queryKey="hellowork-status" triggerFn={triggerHelloWorkScan} pauseFn={pauseHelloWorkScan} resumeFn={resumeHelloWorkScan} status={hwStatus} avgDurationSeconds={averageDurationSeconds(hwScans)} />
    </div>
  )
}

export default function Dashboard() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const { connection, liveEvent, activity } = usePipelineEvents()
  // Issue #283: the end event arrives before the runner frees its slot, so the server may still
  // report this run as running for a moment. Check every 0.5 s in that window only, else every 5 s.
  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard'],
    queryFn: getDashboard,
    refetchInterval: query => (
      liveEvent && liveEvent.status !== 'running' && query.state.data?.is_running
      && query.state.data?.current_run_id === liveEvent.run_id
    ) ? 500 : 5000,
  })
  const liveRunId = liveEvent?.run_id
  const liveStatus = liveEvent?.status
  useEffect(() => {
    if (liveStatus === 'completed' || liveStatus === 'failed') {
      void queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    }
  }, [liveRunId, liveStatus, queryClient])

  // Runs the pipeline directly from the Dashboard — the SSE connection above
  // (usePipelineEvents) picks up its progress automatically, so there's no
  // need to navigate to the Pipeline page to watch it run.
  const { mutate: triggerRun, isPending: runPending, error: runError } = useMutation({
    mutationFn: () => startRun(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
  })

  // What the Jobs page lists by default (relevant or better): the link announces that number (P-017).
  const listed = useQuery({ queryKey: ['default-list-count', data?.latest_run?.id ?? null], queryFn: () => countJobs({ min_tier: 'relevant' }) })
  if (isLoading) return <LoadingState />
  if (error) {
    return (
      <div style={{ color: 'var(--color-error)', padding: '2rem', lineHeight: 1.6 }}>
        <Trans
          i18nKey="dashboard.backendError"
          components={{ app: <strong />, cmd: <code>FindYourJob.cmd</code>, log: <code>{'logs\\launcher\\launcher.log'}</code> }}
        />
      </div>
    )
  }

  const d = data!

  // Prefer the live SSE event when one is being tracked; otherwise fall back
  // to the last completed run from the polled dashboard payload, so the same
  // rich "current run" view stays on screen at all times (see CurrentRunCard).
  const currentRun: CurrentRun | null = liveEvent
    ? { status: liveEvent.status, stage: liveEvent.stage, stats: liveEvent.stats, error: liveEvent.error, startedAt: null }
    : d.latest_run
      ? { status: d.latest_run.status, stage: d.latest_run.stats.current_stage || '', stats: d.latest_run.stats, error: d.latest_run.error, startedAt: d.latest_run.started_at, completedAt: d.latest_run.completed_at }
      : null
  const matchedCount = listed.data ?? 0
  const isAlreadyRunning = currentRun?.status === 'running' || d.is_running
  // The backend refuses a run while another run holds the slot (issue #279).
  const runBlocked = runPending || isAlreadyRunning

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-6)', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
        <h1 style={{ margin: 0, fontSize: 'var(--font-size-xl)', fontWeight: 'var(--font-weight-bold)' }}>{t('dashboard.title')}</h1>
        <div style={{ display: 'flex', gap: 'var(--space-3)', alignItems: 'center' }}>
          <ConnectionBadge connection={connection} />
          <span style={{ color: 'var(--color-muted)', fontSize: 'var(--font-size-sm)' }}>
            {typeof d.listed_total === 'number' && `${t('dashboard.listedTotal', { count: d.listed_total })} · `}
            {t('dashboard.jobsInDb', { count: d.total_jobs_in_db })}
          </span>
          {!liveEvent && d.is_running && (
            <span style={{ color: 'var(--color-warning)', fontSize: 'var(--font-size-sm)', fontWeight: 'var(--font-weight-semibold)' }}>
              {t('dashboard.pipelineRunning')}
            </span>
          )}
          {runError && (
            <span style={{ color: 'var(--color-error)', fontSize: 'var(--font-size-sm)' }}>
              {t((runError as { response?: { status?: number } }).response?.status === 409
                ? 'dashboard.run.alreadyRunning' : 'dashboard.run.failed')}
            </span>
          )}
          <button
            onClick={() => triggerRun()}
            disabled={runBlocked}
            style={{
              background: runBlocked ? 'var(--color-border)' : 'var(--color-accent)',
              color: 'var(--color-on-accent)',
              border: 'none',
              borderRadius: 'var(--radius-md)',
              padding: '0.45rem 1rem',
              fontSize: 'var(--font-size-base)',
              fontWeight: 'var(--font-weight-semibold)',
              cursor: runBlocked ? 'not-allowed' : 'pointer',
            }}
          >
            {runPending ? t('dashboard.run.starting') : isAlreadyRunning ? t('dashboard.run.running') : t('dashboard.run.start')}
          </button>
        </div>
      </div>

      {!currentRun && d.total_jobs_in_db === 0 ? <GettingStarted /> : <TodayCard dashboard={d} />}

      <ScannerStatusRow />

      {currentRun ? (
        <CurrentRunCard run={currentRun} activity={activity} isLive={liveEvent !== null} />
      ) : (
        <Card>
          <EmptyState
            message={<Trans i18nKey="dashboard.noRuns" components={{ run: runBlocked ? <span /> : <button onClick={() => triggerRun()} style={{ background: 'none', border: 'none', padding: 0, color: 'var(--color-accent)', cursor: 'pointer', font: 'inherit', textDecoration: 'underline' }} /> }} />}
          />
        </Card>
      )}

      {matchedCount > 0 && (
        <div style={{ marginTop: 'var(--space-4)', textAlign: 'center' }}>
          <Link to="/jobs" style={{ color: 'var(--color-accent)', fontSize: 'var(--font-size-base)' }}>
            {t('dashboard.browseMatched', { count: matchedCount })}
          </Link>
        </div>
      )}
    </div>
  )
}
