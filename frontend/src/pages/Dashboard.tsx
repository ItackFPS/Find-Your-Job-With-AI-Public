import { useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { countJobs, getDashboard, startRun } from '../api/client'
import { Link } from 'react-router-dom'
import { Trans, useTranslation } from 'react-i18next'
import { LoadingState, GettingStarted, TodayCard } from '../components'
import { stageShown } from '../config/pipelineStages'
import { usePipelineEvents, stageLabel } from '../hooks/usePipelineEvents'

export default function Dashboard() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  // Live events: the stage of a running search, and the end of a run (#283).
  const { liveEvent } = usePipelineEvents()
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

  // Starts a search from the Dashboard; the live view is on Recherches (/pipeline), linked from the
  // running line (issue #345 F1b).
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

  const matchedCount = listed.data ?? 0
  const liveRunning = liveEvent?.status === 'running'
  // The latest run in the payload is always a completed one, so only the live event or the server's
  // run slot says a search is running.
  const isAlreadyRunning = liveRunning || d.is_running
  // The stage is named only when the run's detailed view would show it (a hidden AI stage is not).
  const runningStage = liveRunning && liveEvent.stage && stageShown(liveEvent.stage, liveEvent.stats)
    ? stageLabel(liveEvent.stage) : null
  // The backend refuses a run while another run holds the slot (issue #279).
  const runBlocked = runPending || isAlreadyRunning

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-6)', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
        <h1 style={{ margin: 0, fontSize: 'var(--font-size-xl)', fontWeight: 'var(--font-weight-bold)' }}>{t('dashboard.title')}</h1>
        <div style={{ display: 'flex', gap: 'var(--space-3)', alignItems: 'center' }}>
          <span style={{ color: 'var(--color-muted)', fontSize: 'var(--font-size-sm)' }}>
            {typeof d.listed_total === 'number' && `${t('dashboard.listedTotal', { count: d.listed_total })} · `}
            {t('dashboard.jobsInDb', { count: d.total_jobs_in_db })}
          </span>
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

      {isAlreadyRunning && (
        <p role="status" style={{ margin: '0 0 var(--space-4)', fontSize: 'var(--font-size-sm)', fontWeight: 'var(--font-weight-semibold)' }}>
          <Link to="/pipeline" style={{ color: 'var(--color-warning)' }}>
            {runningStage ? t('dashboard.runningStage', { stage: runningStage }) : t('dashboard.pipelineRunning')}
          </Link>
        </p>
      )}

      {!liveEvent && !d.latest_run && d.total_jobs_in_db === 0 ? <GettingStarted /> : <TodayCard dashboard={d} />}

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
