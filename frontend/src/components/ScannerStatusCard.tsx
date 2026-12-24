import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import {
  getHelloWorkStatus, triggerHelloWorkScan, listHelloWorkScans,
  pauseHelloWorkScan, resumeHelloWorkScan,
  type ScanState, type HelloWorkScanProgress,
} from '../api/client'
import { formatDateTime } from '../utils'
import {
  scannerControl, scannerProgressLabel, startHoldEnded, type StartHold,
} from '../utils/scannerControl'
import { Button } from './Button'
import { Card } from './Card'
import { ProgressBar } from './ProgressBar'
import { StatusBadge } from './StatusBadge'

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
  last_scan: { id: string; status: string; started_at: string; completed_at: string | null; jobs_found: number; jobs_new: number; error?: string | null } | null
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

  const lastScanText = !scan ? t('dashboard.scanner.noScans')
    : scan.status === 'completed'
      ? t('dashboard.scanner.foundNew', { found: scan.jobs_found, new: scan.jobs_new })
      : t(scan.status === 'failed' && scan.error?.startsWith('HelloWork refused access')
          ? 'dashboard.scanner.refused' : 'dashboard.scanner.lastAttempt',
        { date: formatDateTime(scan.started_at) })

  // Nothing runs and nothing is left to resume: one line is enough (owner 2026-12-24).
  if (control.state === 'idle' && !isActivelyScanning) {
    return (
      <div data-testid="scanner-line" style={{
        display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 'var(--space-2) var(--space-5)',
        borderTop: '1px solid var(--color-border)', paddingTop: 'var(--space-4)',
      }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 'var(--space-1) var(--space-3)', flex: '1 1 16rem', minWidth: 0 }}>
          <span style={{ fontWeight: 'var(--font-weight-semibold)' }}>{name}</span>
          <StatusBadge status={scan?.status ?? 'idle'} />
          <span style={{ fontSize: 'var(--font-size-sm)', color: scan?.status === 'failed' ? 'var(--color-warning)' : 'var(--color-muted)' }}>{lastScanText}</span>
        </div>
        <Button onClick={onControl} disabled={!controlEnabled}>{control.label}</Button>
      </div>
    )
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
      ) : (
        <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>{lastScanText}</div>
      )}
    </Card>
  )
}

export function ScannerStatusRow() {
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
