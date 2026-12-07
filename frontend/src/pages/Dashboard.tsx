import { useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { countJobs, getDashboard, startRun } from '../api/client'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import {
  Card, EmptyState, LoadingState, GettingStarted, TodayCard,
  CurrentRunCard, ConnectionBadge, type CurrentRun,
} from '../components'
import { usePipelineEvents } from '../hooks/usePipelineEvents'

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
