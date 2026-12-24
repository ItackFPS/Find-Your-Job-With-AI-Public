import { useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { getDashboard, startRun } from '../api/client'
import { Trans, useTranslation } from 'react-i18next'
import { Button, EraseActivityButton, LiveRunCard, LoadingState, GettingStarted, ScannerStatusRow, TriageCard } from '../components'
import { usePipelineEvents } from '../hooks/usePipelineEvents'
import { useTriageCounts } from '../hooks/useTriageCounts'
import { formatDateTime } from '../utils'

export default function Dashboard() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  // Live events: the stage of a running search, and the end of a run (#283).
  const { liveEvent, activity, connection } = usePipelineEvents()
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

  // Starts a search from the Dashboard and shows it live here (owner 2026-12-08).
  const { mutate: triggerRun, isPending: runPending, error: runError } = useMutation({
    mutationFn: () => startRun(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
  })

  // Searching is the main action only when no offer is left to review.
  const toReview = useTriageCounts(data?.latest_run?.id ?? null).data?.total ?? 0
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

  const liveRunning = liveEvent?.status === 'running'
  // The latest run in the payload is always a completed one, so only the live event or the server's
  // run slot says a search is running.
  const isAlreadyRunning = liveRunning || d.is_running
  // The backend refuses a run while another run holds the slot (issue #279).
  const runBlocked = runPending || isAlreadyRunning

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-6)', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
        <h1 style={{ margin: 0, fontSize: 'var(--font-size-xl)', fontWeight: 'var(--font-weight-bold)' }}>{t('dashboard.title')}</h1>
        <div style={{ display: 'flex', gap: 'var(--space-3)', alignItems: 'center' }}>
          {d.latest_run?.completed_at && (
            <span style={{ color: 'var(--color-muted)', fontSize: 'var(--font-size-sm)' }}>
              {t('dashboard.lastRun', { date: formatDateTime(d.latest_run.completed_at) })}
            </span>
          )}
          {runError && (
            <span style={{ color: 'var(--color-error)', fontSize: 'var(--font-size-sm)' }}>
              {t((runError as { response?: { status?: number } }).response?.status === 409
                ? 'dashboard.run.alreadyRunning' : 'dashboard.run.failed')}
            </span>
          )}
          <Button variant={toReview > 0 ? 'secondary' : 'primary'} onClick={() => triggerRun()} disabled={runBlocked}>
            {runPending ? t('dashboard.run.starting') : isAlreadyRunning ? t('dashboard.run.running') : t('dashboard.run.start')}
          </Button>
        </div>
      </div>

      {!liveEvent && !d.latest_run && d.total_jobs_in_db === 0 ? <GettingStarted /> : <TriageCard dashboard={d} />}

      <div style={{ marginTop: 'var(--space-4)' }}>
        <ScannerStatusRow />
      </div>

      <LiveRunCard liveEvent={liveEvent} activity={activity} connection={connection} />

      <div style={{ marginTop: 'var(--space-6)', display: 'flex', justifyContent: 'flex-end' }}>
        <EraseActivityButton />
      </div>
    </div>
  )
}
