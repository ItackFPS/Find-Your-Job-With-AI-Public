import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'
import { listRuns, type PipelineEvent } from '../api/client'
import type { ActivityEntry, ConnectionState } from '../hooks/usePipelineEvents'
import { runErrorText } from '../utils/runErrors'
import { ConnectionBadge, CurrentRunCard, type CurrentRun } from './CurrentRunCard'

/**
 * The live view of a running search, on the Dashboard (owner 2026-12-08, back from Recherches):
 * the live event when a run is running or ended while watched; the snapshot of the latest
 * completed run sent on connect is history, not a live run. Without live events (offline), the
 * polled running row still feeds the card. Nothing is shown when no search is running.
 */
export function LiveRunCard({ liveEvent, activity, connection }: {
  liveEvent: PipelineEvent | null
  activity: ActivityEntry[]
  connection: ConnectionState
}) {
  const { t } = useTranslation()
  const { data: runs } = useQuery({
    queryKey: ['runs'],
    queryFn: () => listRuns(20),
    refetchInterval: q => (q.state.data?.some(r => r.status === 'running') || liveEvent?.status === 'running' ? 2000 : false),
  })
  const runningRow = runs?.find(r => r.status === 'running')
  const watched = liveEvent && (liveEvent.status === 'running' || liveEvent.type !== 'pipeline.snapshot') ? liveEvent : null
  const row = runs?.find(r => r.id === (watched?.run_id ?? runningRow?.id))
  const currentRun: CurrentRun | null = watched
    ? {
        status: watched.status, stage: watched.stage, stats: watched.stats,
        error: runErrorText({ status: watched.status, error: watched.error }, t),
        startedAt: row?.started_at ?? null, completedAt: row?.completed_at,
      }
    : runningRow
      ? {
          status: 'running', stage: runningRow.stats.current_stage || '', stats: runningRow.stats,
          error: null, startedAt: runningRow.started_at, completedAt: null,
        }
      : null
  if (!currentRun) return null
  return (
    <div style={{ marginTop: 'var(--space-4)' }}>
      <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 'var(--space-2)' }}>
        <ConnectionBadge connection={connection} />
      </div>
      <CurrentRunCard run={currentRun} activity={activity} isLive={currentRun.status === 'running'} />
    </div>
  )
}
