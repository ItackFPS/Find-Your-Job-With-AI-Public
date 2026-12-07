import { useState, useEffect } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { listRuns, getHelloWorkStatus, listHelloWorkScans, type PipelineRun, type RunStats, type HelloWorkScanRun, type HelloWorkScanStats } from '../api/client'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import i18n from '../i18n'
import {
  Card, StatusBadge, SourceStatus, FunnelChart, DataTable, EmptyState, LoadingState, CurrentRunCard, ConnectionBadge,
  type CurrentRun, type DataTableColumn, type FunnelRow,
} from '../components'
import { usePipelineEvents } from '../hooks/usePipelineEvents'
import { findPipelineStage } from '../config/pipelineStages'
import { formatDuration, formatElapsedBetween, formatDateTime, runWallSeconds } from '../utils'

// Percentage drop from one funnel stage to the next, rendered as a small
// callout under the row it dropped INTO. Display-only — recomputes nothing,
// just formats numbers already present in RunStats.
function dropNote(from: number | undefined, to: number | undefined, label: string): string | undefined {
  if (typeof from !== 'number' || typeof to !== 'number' || from <= 0 || to > from) return undefined
  const dropPct = Math.round((1 - to / from) * 100)
  return dropPct > 0 ? i18n.t('pipeline.drop', { percent: dropPct, label }) : undefined
}

// Sourced from the same canonical stage definitions Dashboard.tsx uses
// (src/config/pipelineStages.ts) rather than reading s.hard_filter_input /
// s.requirements_gate_input / s.llm_eligibility_input directly here — this
// funnel and Dashboard's live funnel must never disagree about which
// RunStats field belongs to which stage.
const HARD_FILTER_STAGE = findPipelineStage('filter')!
const REQUIREMENTS_GATE_STAGE = findPipelineStage('requirements_gate')!
const LLM_ELIGIBILITY_STAGE = findPipelineStage('llm_eligibility')!

// A run left "running" by a process that died is closed as failed by the backend on the next start
// (src/storage/runs.py, recover_stale_runs) with this fixed English reason (issue #345 F4).
const INTERRUPTED_RUN_ERROR = 'Run interrupted:'

function isInterruptedRun(run: Pick<PipelineRun, 'status' | 'error'>): boolean {
  return run.status === 'failed' && (run.error ?? '').startsWith(INTERRUPTED_RUN_ERROR)
}

// A failed run's wall clock means something only when the pipeline itself measured a duration: a
// run recovered after its process died ends when it was found, possibly days later (owner
// 2026-12-07: "'Interrompue' (Recommended)").
function runDurationSeconds(run: PipelineRun): number | null {
  if (run.status === 'failed' && !(run.stats.duration_seconds > 0)) return null
  return runWallSeconds(run)
}

function runErrorText(run: Pick<PipelineRun, 'status' | 'error'>, t: TFunction): string | null {
  return isInterruptedRun(run) ? t('pipeline.interruptedError') : run.error
}

function pipelineFunnelRows(s: RunStats, t: TFunction): FunnelRow[] {
  // What entered validation: the collected offers plus the carried ones (issue #345 F1a).
  const base = s.collected + (s.carried ?? 0) || 1
  // The hard filter (keyword/location/seniority/work-mode/etc., src/pipeline/filter.py),
  // the requirements gate (education/skills, src/requirements/gate.py), and the
  // optional AI eligibility check (implicit education/seniority, src/ai/eligibility.py)
  // are three separate, sequential gates — none re-filters another's output. All are
  // shown explicitly so a run never looks like the same number is "filtered twice".
  const hfInput = HARD_FILTER_STAGE.input(s)
  const hfPassed = HARD_FILTER_STAGE.done(s)
  const rgInput = REQUIREMENTS_GATE_STAGE.input(s)
  const rgPassed = REQUIREMENTS_GATE_STAGE.done(s)
  const elInput = LLM_ELIGIBILITY_STAGE.input(s)
  const elPassed = LLM_ELIGIBILITY_STAGE.done(s)
  return [
    { key: 'collected', label: t('pipeline.funnel.collected'), value: s.collected, max: base },
    { key: 'validated', label: t('pipeline.funnel.validated'), value: s.validated, max: base },
    { key: 'deduplicated', label: t('pipeline.funnel.deduplicated'), value: s.deduplicated, max: base },
    { key: 'hf-input', label: t('pipeline.funnel.input'), value: hfInput, max: base, groupLabel: t('pipeline.funnel.hardFilterGroup') },
    {
      key: 'hf-passed', label: t('pipeline.funnel.passed'), value: hfPassed, max: base,
      note: dropNote(hfInput, hfPassed, t('pipeline.funnel.hardFilterDrop')),
    },
    { key: 'rg-input', label: t('pipeline.funnel.input'), value: rgInput, max: base, groupLabel: t('pipeline.funnel.requirementsGroup') },
    {
      key: 'rg-passed', label: t('pipeline.funnel.passed'), value: rgPassed, max: base,
      note: dropNote(rgInput, rgPassed, t('pipeline.funnel.requirementsDrop')),
    },
    { key: 'el-input', label: t('pipeline.funnel.input'), value: elInput, max: base, groupLabel: t('pipeline.funnel.eligibilityGroup') },
    {
      key: 'el-passed', label: t('pipeline.funnel.passed'), value: elPassed, max: base,
      note: dropNote(elInput, elPassed, t('pipeline.funnel.eligibilityDrop')),
    },
    { key: 'scored', label: t('pipeline.funnel.scored'), value: s.scored, max: base },
    { key: 'semantic', label: t('pipeline.funnel.semantic'), value: s.semantically_matched, max: base },
    { key: 'personalized', label: t('pipeline.funnel.personalized'), value: s.personalized, max: base },
  ]
}

function FunnelRows({ s }: { s: RunStats }) {
  const { t } = useTranslation()
  return <FunnelChart rows={pipelineFunnelRows(s, t)} labelWidth="170px" />
}

interface SourceRow {
  name: string
  collected: number
  carried: number
  accepted: number
  errors: number
  status?: string | null
  reason?: string | null
  reason_key?: string | null
  paused_until?: string | null
  consecutive_failures?: number | null
  last_failure_reason?: string | null
}

const sourceColumns = (t: TFunction): DataTableColumn<SourceRow>[] => [
  { key: 'name', header: t('pipeline.sourceTable.source'), render: r => <span style={{ fontFamily: 'monospace', fontSize: 'var(--font-size-sm)' }}>{r.name}</span> },
  { key: 'collected', header: t('pipeline.sourceTable.collected'), align: 'right', render: r => r.collected },
  { key: 'carried', header: t('pipeline.sourceTable.carried'), align: 'right', render: r => r.carried },
  { key: 'accepted', header: t('pipeline.sourceTable.accepted'), align: 'right', render: r => r.accepted },
  { key: 'errors', header: t('pipeline.sourceTable.errors'), align: 'right', render: r => <span style={{ color: r.errors > 0 ? 'var(--color-error)' : 'inherit' }}>{r.errors}</span> },
  { key: 'status', header: t('pipeline.sourceTable.status'), render: r => <SourceStatus status={r.status} reason={r.reason} reasonKey={r.reason_key} pausedUntil={r.paused_until} consecutiveFailures={r.consecutive_failures} lastError={r.last_failure_reason} /> },
]

function SourcesTable({ bySource, carriedBySource }: { bySource: RunStats['by_source']; carriedBySource?: RunStats['carried_by_source'] }) {
  const { t } = useTranslation()
  const entries = Object.entries(bySource)
  if (entries.length === 0) return null
  const rows: SourceRow[] = entries.map(([name, st]) => ({ name, ...st, carried: carriedBySource?.[name] ?? 0 }))
  return (
    <div style={{ marginTop: 'var(--space-4)' }}>
      <div style={{ fontSize: 'var(--font-size-sm)', fontWeight: 'var(--font-weight-semibold)', color: 'var(--color-muted)', letterSpacing: '0.06em', marginBottom: 'var(--space-2)' }}>
        {t('pipeline.sources')}
      </div>
      <DataTable columns={sourceColumns(t)} rows={rows} rowKey={r => r.name} />
    </div>
  )
}

function RunDetailPanel({ run }: { run: PipelineRun }) {
  const { t } = useTranslation()
  const s = run.stats
  const started = formatDateTime(run.started_at)
  const ended = run.completed_at ? formatDateTime(run.completed_at) : null

  return (
    <Card elevated style={{ padding: '1rem 1.25rem', margin: '0.25rem 0 0.5rem' }}>
      {/* Timing */}
      <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)', marginBottom: 'var(--space-4)', display: 'flex', gap: 'var(--space-4)', flexWrap: 'wrap', alignItems: 'center' }}>
        <span>{t('pipeline.started', { date: started })}</span>
        {ended && <span>{t('pipeline.ended', { date: ended })}</span>}
        {(runDurationSeconds(run) ?? 0) > 0 && <span>{t('pipeline.duration', { duration: formatDuration(runDurationSeconds(run)) })}</span>}
        {s.duration_seconds > 0 && (s.post_seconds ?? 0) > 0 && (
          <span data-testid="duration-detail">{t('pipeline.durationDetail', {
            pipeline: formatDuration(s.duration_seconds), post: formatDuration(s.post_seconds) })}</span>
        )}
        {s.use_ai && <span style={{ color: 'var(--color-accent)' }}>{t('pipeline.aiBadge')}</span>}
      </div>

      {/* Funnel */}
      <FunnelRows s={s} />

      {/* Sources */}
      <SourcesTable bySource={s.by_source} carriedBySource={s.carried_by_source} />

      {/* Errors list */}
      {s.errors.length > 0 && (
        <div style={{ marginTop: 'var(--space-4)' }}>
          <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-error)', fontWeight: 'var(--font-weight-semibold)', marginBottom: '0.3rem' }}>
            {t('pipeline.collectorErrors', { count: s.errors.length })}
          </div>
          {s.errors.map((e, i) => (
            <div key={i} style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)', marginBottom: '0.2rem' }}>• {e}</div>
          ))}
        </div>
      )}

      {/* Run-level error */}
      {run.status === 'failed' && run.error && (
        <div style={{ marginTop: 'var(--space-3)', padding: '0.6rem 0.75rem', background: 'var(--color-surface)', borderRadius: 'var(--radius-sm)', border: '1px solid color-mix(in srgb, var(--color-error) 27%, transparent)', color: 'var(--color-error)', fontSize: '0.8rem', fontFamily: 'monospace' }}>
          {runErrorText(run, t)}
        </div>
      )}

      {run.status === 'completed' && (
        <div style={{ marginTop: 'var(--space-3)', textAlign: 'right' }}>
          <Link to="/jobs" style={{ color: 'var(--color-accent)', fontSize: '0.83rem' }}>
            {t('pipeline.browseResults')}
          </Link>
        </div>
      )}
    </Card>
  )
}

// No run or scan id here (issue #345 F4): an id means nothing to the reader.
function HistoryRow({ started, right, status, selected, onToggle, detail }: {
  started: string
  right: React.ReactNode
  status: string
  selected: boolean
  onToggle: () => void
  detail: React.ReactNode
}) {
  return (
    <div>
      <div
        onClick={onToggle}
        style={{
          display: 'flex', alignItems: 'center', gap: 'var(--space-4)',
          padding: '0.65rem 0', borderTop: '1px solid var(--color-border)',
          flexWrap: 'wrap', cursor: 'pointer',
          background: selected ? 'var(--color-bg)' : 'transparent',
          borderRadius: selected ? 'var(--radius-sm)' : undefined,
          paddingLeft: selected ? '0.5rem' : undefined,
          transition: 'background 0.1s',
        }}
        onMouseEnter={e => { if (!selected) (e.currentTarget as HTMLDivElement).style.background = 'color-mix(in srgb, var(--color-bg) 13%, transparent)' }}
        onMouseLeave={e => { if (!selected) (e.currentTarget as HTMLDivElement).style.background = 'transparent' }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: '0.85rem', fontWeight: 'var(--font-weight-medium)' }}>{started}</div>
        </div>
        {right}
        <StatusBadge status={status} />
        <span style={{ fontSize: 'var(--font-size-xs)', color: 'var(--color-muted)', userSelect: 'none' }}>{selected ? '▲' : '▼'}</span>
      </div>
      {selected && detail}
    </div>
  )
}

function RunHistoryRow({ run, selected, onToggle }: { run: PipelineRun; selected: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  return (
    <HistoryRow
      started={formatDateTime(run.started_at)}
      status={run.status}
      selected={selected}
      onToggle={onToggle}
      right={
        <>
          <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
            {isInterruptedRun(run) ? t('pipeline.interrupted') : formatDuration(runDurationSeconds(run))}
          </span>
          <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>{t('pipeline.ranked', { count: run.stats.personalized })}</span>
        </>
      }
      detail={<RunDetailPanel run={run} />}
    />
  )
}

function HelloWorkScanStatsPanel({ stats }: { stats: HelloWorkScanStats }) {
  const { t } = useTranslation()
  return (
    <div style={{ marginTop: 'var(--space-4)', display: 'flex', gap: '2rem', flexWrap: 'wrap' }}>
      {[
        { label: t('pipeline.scanStats.metierPages'), value: stats.metier_slugs_queried },
        { label: t('pipeline.scanStats.collectorErrors'), value: stats.collector_errors },
        { label: t('pipeline.scanStats.collectionTime'), value: stats.collection_duration_seconds != null ? formatDuration(stats.collection_duration_seconds) : null },
      ].map(({ label, value }) => (
        <div key={label}>
          <div style={{ fontSize: '0.73rem', color: 'var(--color-muted)', marginBottom: '0.1rem' }}>{label}</div>
          <div style={{ fontWeight: 'var(--font-weight-bold)', fontSize: '1rem' }}>{value ?? '–'}</div>
        </div>
      ))}
      {stats.collector_error_samples && stats.collector_error_samples.length > 0 && (
        <ul style={{ flexBasis: '100%', margin: 0, paddingLeft: '1.1rem', fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
          {stats.collector_error_samples.map((msg, i) => <li key={i}>{msg}</li>)}
        </ul>
      )}
    </div>
  )
}

function HelloWorkScanDetailPanel({ scan }: { scan: HelloWorkScanRun }) {
  const { t } = useTranslation()
  const started = formatDateTime(scan.started_at)
  const ended = scan.completed_at ? formatDateTime(scan.completed_at) : null
  const dur = formatElapsedBetween(scan.started_at, scan.completed_at)

  return (
    <Card elevated style={{ padding: '1rem 1.25rem', margin: '0.25rem 0 0.5rem' }}>
      <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)', marginBottom: 'var(--space-3)', display: 'flex', gap: 'var(--space-4)', flexWrap: 'wrap' }}>
        <span>{t('pipeline.started', { date: started })}</span>
        {ended && <span>{t('pipeline.ended', { date: ended })}</span>}
        {scan.completed_at && <span>{t('pipeline.duration', { duration: dur })}</span>}
      </div>
      {scan.status === 'completed' && (
        <div style={{ display: 'flex', gap: '2rem', flexWrap: 'wrap' }}>
          <div>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-muted)', marginBottom: '0.15rem' }}>{t('pipeline.scanStats.jobsFound')}</div>
            <div style={{ fontWeight: 'var(--font-weight-bold)', fontSize: '1.1rem' }}>{scan.jobs_found}</div>
          </div>
          <div>
            <div style={{ fontSize: '0.75rem', color: 'var(--color-muted)', marginBottom: '0.15rem' }}>{t('pipeline.scanStats.newStaged')}</div>
            <div style={{ fontWeight: 'var(--font-weight-bold)', fontSize: '1.1rem', color: scan.jobs_new > 0 ? 'var(--color-success)' : 'inherit' }}>{scan.jobs_new}</div>
          </div>
        </div>
      )}
      {scan.stats && <HelloWorkScanStatsPanel stats={scan.stats} />}
      {scan.status === 'interrupted' && scan.error && (
        <div style={{ marginTop: 'var(--space-3)', fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
          {scan.error}
        </div>
      )}
      {scan.status === 'failed' && scan.error && (
        <div style={{ marginTop: 'var(--space-3)', padding: '0.6rem 0.75rem', background: 'var(--color-surface)', borderRadius: 'var(--radius-sm)', border: '1px solid color-mix(in srgb, var(--color-error) 27%, transparent)', color: 'var(--color-error)', fontSize: '0.8rem', fontFamily: 'monospace' }}>
          {scan.error}
        </div>
      )}
    </Card>
  )
}

function HelloWorkScanHistoryRow({ scan, selected, onToggle }: { scan: HelloWorkScanRun; selected: boolean; onToggle: () => void }) {
  const { t } = useTranslation()
  return (
    <HistoryRow
      started={formatDateTime(scan.started_at)}
      status={scan.status}
      selected={selected}
      onToggle={onToggle}
      right={
        <>
          <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>{formatElapsedBetween(scan.started_at, scan.completed_at)}</span>
          {scan.status === 'completed' && (
            <span style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>{t('pipeline.foundNew', { found: scan.jobs_found, new: scan.jobs_new })}</span>
          )}
        </>
      }
      detail={<HelloWorkScanDetailPanel scan={scan} />}
    />
  )
}

function HelloWorkScanHistory() {
  const { t } = useTranslation()
  const [selectedScanId, setSelectedScanId] = useState<string | null>(null)

  const { data: status } = useQuery({
    queryKey: ['hellowork-status'],
    queryFn: getHelloWorkStatus,
  })

  const { data: scans, isLoading } = useQuery({
    queryKey: ['hellowork-scans'],
    queryFn: () => listHelloWorkScans(20),
    enabled: status?.enabled === true,
    refetchInterval: (q) => {
      const d = q.state.data
      if (d?.some(s => s.status === 'running')) return 5000
      return false
    },
  })

  if (!status?.enabled) return null

  return (
    <>
      <h2 style={{ fontSize: '1rem', fontWeight: 'var(--font-weight-semibold)', margin: '1.5rem 0 0.5rem', color: 'var(--color-muted)' }}>
        {t('pipeline.helloworkHistory')}
      </h2>
      {isLoading ? (
        <LoadingState compact />
      ) : !scans || scans.length === 0 ? (
        <EmptyState message={t('pipeline.noScans')} />
      ) : (
        <Card style={{ padding: '0 1.25rem' }}>
          {scans.map(s => (
            <HelloWorkScanHistoryRow
              key={s.id}
              scan={s}
              selected={selectedScanId === s.id}
              onToggle={() => setSelectedScanId(prev => prev === s.id ? null : s.id)}
            />
          ))}
        </Card>
      )}
    </>
  )
}

export default function Pipeline() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null)
  // Runs are started from the Dashboard; this page watches them live (issue #345 F1b).
  const { connection, liveEvent, activity } = usePipelineEvents()

  const { data: runs, isLoading: runsLoading } = useQuery({
    queryKey: ['runs'],
    queryFn: () => listRuns(20),
    refetchInterval: (q) => {
      const d = q.state.data
      if (d?.some(r => r.status === 'running') || liveEvent?.status === 'running') return 2000
      return false
    },
  })

  // A run that ends while watched joins the history.
  const liveStatus = liveEvent?.status
  const liveRunId = liveEvent?.run_id
  useEffect(() => {
    if (liveStatus === 'completed' || liveStatus === 'failed') {
      void queryClient.invalidateQueries({ queryKey: ['runs'] })
    }
  }, [liveRunId, liveStatus, queryClient])

  // The live event when a run is running or ended while watched; the snapshot of the latest
  // completed run sent on connect is history, not a live run. Without live events (offline),
  // the polled running row still feeds the card.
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

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 'var(--space-6)', flexWrap: 'wrap', gap: 'var(--space-3)' }}>
        <h1 style={{ margin: 0, fontSize: 'var(--font-size-xl)', fontWeight: 'var(--font-weight-bold)' }}>{t('pipeline.title')}</h1>
        <ConnectionBadge connection={connection} />
      </div>

      {currentRun && <CurrentRunCard run={currentRun} activity={activity} isLive={currentRun.status === 'running'} />}

      <h2 style={{ fontSize: '1rem', fontWeight: 'var(--font-weight-semibold)', margin: '1.5rem 0 0.5rem', color: 'var(--color-muted)' }}>
        {t('pipeline.history')}
      </h2>

      {runsLoading ? (
        <LoadingState compact />
      ) : !runs || runs.length === 0 ? (
        <EmptyState message={t('pipeline.noRuns')} />
      ) : (
        <Card style={{ padding: '0 1.25rem' }}>
          {runs.map(r => (
            <RunHistoryRow
              key={r.id}
              run={r}
              selected={selectedRunId === r.id}
              onToggle={() => setSelectedRunId(prev => prev === r.id ? null : r.id)}
            />
          ))}
        </Card>
      )}

      <HelloWorkScanHistory />
    </div>
  )
}
