import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import type { RunStats, SourceStats } from '../api/client'
import { PIPELINE_STAGES, stageShown, type PipelineStageDef } from '../config/pipelineStages'
import { stageLabel, type ConnectionState, type ActivityEntry } from '../hooks/usePipelineEvents'
import { formatDuration, formatDateTime, runWallSeconds } from '../utils'
import { Card } from './Card'
import { StatTile } from './StatTile'
import { StatusBadge } from './StatusBadge'
import { SourceStatus } from './SourceStatus'
import { Chip } from './Chip'
import { ProgressBar } from './ProgressBar'
import { DataTable, type DataTableColumn } from './DataTable'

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
  { key: 'name', header: t('dashboard.sourceTable.source'), render: r => <span style={{ fontWeight: 'var(--font-weight-medium)' }}>{r.name}</span> },
  { key: 'collected', header: t('dashboard.sourceTable.collected'), align: 'right', render: r => <span style={{ color: 'var(--color-muted)' }}>{r.collected}</span> },
  { key: 'accepted', header: t('dashboard.sourceTable.accepted'), align: 'right', render: r => <span style={{ color: 'var(--color-success)' }}>{r.accepted}</span> },
  { key: 'rejected', header: t('dashboard.sourceTable.rejected'), align: 'right', render: r => <span style={{ color: 'var(--color-muted)' }}>{sourceRejected(r)}</span> },
  { key: 'errors', header: t('dashboard.sourceTable.errors'), align: 'right', render: r => <span style={{ color: r.errors > 0 ? 'var(--color-error)' : 'var(--color-muted)' }}>{r.errors}</span> },
  { key: 'status', header: t('dashboard.sourceTable.status'), render: r => <SourceStatus status={r.status} reason={r.reason} reasonKey={r.reason_key} pausedUntil={r.paused_until} consecutiveFailures={r.consecutive_failures} lastError={r.last_failure_reason} /> },
]

// A source's accepted offers include its carried ones (issue #253), which `collected` leaves out:
// rejected counts against both, never below zero (issue #345 F1a: a source showed "-810").
function sourceRejected(r: SourceRow): number {
  return Math.max(r.collected + r.carried - r.accepted, 0)
}

function BySourceTable({ bySource, carriedBySource }: { bySource: Record<string, SourceStats>; carriedBySource?: Record<string, number> }) {
  const { t } = useTranslation()
  const rows: SourceRow[] = Object.entries(bySource)
    .map(([name, s]) => ({ name, ...s, carried: carriedBySource?.[name] ?? 0 }))
    .sort((a, b) => b.collected - a.collected)
  if (rows.length === 0) return null
  return <DataTable columns={sourceColumns(t)} rows={rows} rowKey={r => r.name} />
}

function CountryList({ byCountry }: { byCountry: Record<string, number> }) {
  const { t } = useTranslation()
  const sorted = Object.entries(byCountry).sort((a, b) => b[1] - a[1]).slice(0, 10)
  if (sorted.length === 0) return <span style={{ color: 'var(--color-muted)', fontSize: 'var(--font-size-sm)' }}>{t('common.noData')}</span>
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2)' }}>
      {sorted.map(([c, n]) => (
        <Chip key={c}>{c} <strong>{n}</strong></Chip>
      ))}
    </div>
  )
}

function SectionLabel({ children, color }: { children: React.ReactNode; color?: string }) {
  return (
    <h3 style={{ marginBottom: 'var(--space-3)', fontSize: 'var(--font-size-base)', fontWeight: 'var(--font-weight-semibold)', color: color ?? 'var(--color-muted)' }}>
      {children}
    </h3>
  )
}

// ---------------------------------------------------------------------------
// CurrentRunCard — the single, permanent "what's the pipeline doing" card.
//
// Sourced from whichever data is freshest: the live SSE event while one is
// being tracked, falling back to the last completed run from GET /dashboard
// so the same rich view (stage funnel, by-source/by-country breakdown) stays
// on screen at all times instead of collapsing to a plainer summary between
// runs or before the SSE connection delivers its first event.
// ---------------------------------------------------------------------------

export interface CurrentRun {
  status: string
  stage: string
  stats: RunStats
  error: string | null
  startedAt: string | null
  completedAt?: string | null
}

export function CurrentRunCard({ run, activity, isLive }: { run: CurrentRun; activity: ActivityEntry[]; isLive: boolean }) {
  const { t } = useTranslation()
  const s = run.stats

  return (
    <Card
      style={{ marginBottom: 'var(--space-5)', borderColor: run.status === 'running' ? 'var(--color-accent)' : 'var(--color-border)' }}
      title={isLive ? t('dashboard.liveRun') : t('dashboard.latestRun')}
      subtitle={!isLive && run.startedAt ? `${formatDateTime(run.startedAt)} · ${formatDuration(runWallSeconds({ started_at: run.startedAt, completed_at: run.completedAt, stats: s }))}` : undefined}
      actions={
        <>
          {s.model_name && <Chip>{s.model_name}</Chip>}
          <StatusBadge status={run.status} />
        </>
      }
    >
      {run.status === 'running' && (
        <div style={{ marginBottom: 'var(--space-4)' }}>
          <div style={{ fontSize: 'var(--font-size-base)', fontWeight: 'var(--font-weight-semibold)', marginBottom: '0.4rem' }}>
            {stageLabel(run.stage)}
          </div>
          <StageProgress stage={run.stage} stats={s} />
        </div>
      )}

      {run.status === 'failed' && run.error && (
        <div style={{ marginBottom: 'var(--space-4)', fontSize: 'var(--font-size-sm)', color: 'var(--color-error)' }}>
          {run.error}
        </div>
      )}

      <div style={{ display: 'flex', gap: 'var(--space-3)', flexWrap: 'wrap', marginBottom: 'var(--space-5)' }}>
        <StatTile label={t('dashboard.tiles.collected')} value={s.collected} />
        <StatTile label={t('dashboard.tiles.validated')} value={s.validated} />
        <StatTile label={t('dashboard.tiles.deduplicated')} value={s.deduplicated} />
        <StatTile label={t('dashboard.tiles.filtered')} value={s.filtered} />
        <StatTile label={t('dashboard.tiles.scored')} value={s.scored} />
        <StatTile label={t('dashboard.tiles.matched')} value={s.personalized} tone="success" />
        {s.errors.length > 0 && <StatTile label={t('dashboard.tiles.errors')} value={s.errors.length} tone="error" />}
      </div>

      <SectionLabel>{t('dashboard.sections.stages')}</SectionLabel>
      <StageFunnelLive stats={s} currentStage={run.stage} runStatus={run.status} />

      {Object.keys(s.by_source).length > 0 && (
        <div style={{ marginTop: 'var(--space-5)' }}>
          <SectionLabel>{run.stage === 'collect' ? t('dashboard.sections.bySourceLive') : t('dashboard.sections.bySource')}</SectionLabel>
          <BySourceTable bySource={s.by_source} carriedBySource={s.carried_by_source} />
        </div>
      )}

      {Object.keys(s.by_country).length > 0 && (
        <div style={{ marginTop: 'var(--space-5)' }}>
          <SectionLabel>{t('dashboard.sections.byCountry')}</SectionLabel>
          <CountryList byCountry={s.by_country} />
        </div>
      )}

      {activity.length > 0 && (
        <div style={{ marginTop: 'var(--space-5)' }}>
          <SectionLabel>{t('dashboard.sections.activity')}</SectionLabel>
          <ActivityLog entries={activity} />
        </div>
      )}

      {s.errors.length > 0 && (
        <div style={{ marginTop: 'var(--space-5)' }}>
          <SectionLabel color="var(--color-error)">{t('dashboard.sections.errors')}</SectionLabel>
          <div style={{ fontSize: 'var(--font-size-sm)', color: 'var(--color-muted)' }}>
            {s.errors.slice(0, 5).map((e, i) => <div key={i} style={{ marginBottom: '0.25rem' }}>• {e}</div>)}
            {s.errors.length > 5 && <div>{t('dashboard.moreErrors', { count: s.errors.length - 5 })}</div>}
          </div>
        </div>
      )}
    </Card>
  )
}

export function ConnectionBadge({ connection }: { connection: ConnectionState }) {
  const { t } = useTranslation()
  const meta: Record<ConnectionState, { label: string; color: string }> = {
    connecting: { label: t('dashboard.connection.connecting'), color: 'var(--color-muted)' },
    live: { label: t('dashboard.connection.live'), color: 'var(--color-success)' },
    reconnecting: { label: t('dashboard.connection.reconnecting'), color: 'var(--color-warning)' },
    offline: { label: t('dashboard.connection.offline'), color: 'var(--color-error)' },
  }
  const m = meta[connection]
  return <span style={{ fontSize: 'var(--font-size-xs)', fontWeight: 'var(--font-weight-semibold)', color: m.color }}>{m.label}</span>
}

// Phase 2 keeps its own richer bar (percent + elapsed_seconds already
// computed server-side in stats.phase2) — this is the "currently running"
// header bar shown above the funnel; the funnel below additionally shows
// Phase 2 as one row among all stages via the generic stage_progress path.
function StageProgress({ stage, stats }: { stage: string; stats: RunStats }) {
  const p2 = stats.phase2
  if (stage === 'phase2' && p2 && typeof p2.total === 'number' && p2.total > 0) {
    const completed = p2.completed ?? 0
    const pct = Math.min(100, Math.round((completed / p2.total) * 100))
    return <ProgressBar value={pct} label={`${completed.toLocaleString()} / ${p2.total.toLocaleString()}`} rightLabel={`${pct}%`} />
  }
  const live = stats.stage_progress
  if (live && live.stage === stage && typeof live.total === 'number' && live.total > 0) {
    const processed = live.processed ?? 0
    const pct = Math.min(100, Math.round((processed / live.total) * 100))
    return <ProgressBar value={pct} label={`${processed.toLocaleString()} / ${live.total.toLocaleString()}`} rightLabel={`${pct}%`} />
  }
  // No reliable denominator yet for this stage — show an indeterminate
  // state rather than inventing a percentage.
  return <ProgressBar indeterminate />
}

// ---------------------------------------------------------------------------
// Full-pipeline stage funnel — one row per stage, in actual execution order.
// Distinguishes Hard Filter from Requirements Gate (separate stages, separate
// input/output counts) rather than collapsing them into one "filtering" row.
// ---------------------------------------------------------------------------

function StageFunnelRow({ def, status, stats }: { def: PipelineStageDef; status: 'done' | 'running' | 'pending'; stats: RunStats }) {
  const { t } = useTranslation()
  const input = def.input(stats)
  const done = def.done(stats)
  const live = stats.stage_progress
  const liveMatch = status === 'running' && live && live.stage === def.key && typeof live.total === 'number' && live.total > 0

  let rightLabel: string
  if (liveMatch) {
    rightLabel = t('dashboard.funnel.liveCount', { processed: live!.processed ?? 0, total: live!.total!, unit: def.unit })
  } else if (status === 'done') {
    rightLabel = typeof done === 'number'
      ? (typeof input === 'number' ? `${done.toLocaleString()} / ${input.toLocaleString()}` : done.toLocaleString())
      : '–'
  } else if (status === 'running') {
    rightLabel = t('dashboard.funnel.working')
  } else {
    rightLabel = '–'
  }

  return (
    <div style={{ marginBottom: '0.6rem', opacity: status === 'pending' ? 0.45 : 1 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 'var(--font-size-sm)', marginBottom: '0.25rem' }}>
        <span style={{ fontWeight: status === 'running' ? 'var(--font-weight-bold)' : 'var(--font-weight-medium)' }}>{def.label}</span>
        <span style={{ color: 'var(--color-muted)' }}>{rightLabel}</span>
      </div>
      {liveMatch ? (
        <ProgressBar height="6px" value={Math.min(100, Math.round((100 * (live!.processed ?? 0)) / live!.total!))} />
      ) : status === 'done' ? (
        <div style={{ background: 'var(--color-success)', borderRadius: 'var(--radius-sm)', height: '6px', opacity: 0.6 }} />
      ) : status === 'running' ? (
        <ProgressBar height="6px" indeterminate />
      ) : (
        <div style={{ background: 'var(--color-bg)', borderRadius: 'var(--radius-sm)', height: '6px' }} />
      )}
    </div>
  )
}

function StageFunnelLive({ stats, currentStage, runStatus }: { stats: RunStats; currentStage: string; runStatus: string }) {
  // A terminal event (completed/failed) carries stage="" (the run is no
  // longer "at" any stage) — fall back to the last stage_progress update so
  // a failure still highlights where it happened, and treat "completed" as
  // every stage done rather than leaving the funnel looking unfinished.
  const effectiveStage = currentStage || stats.stage_progress?.stage || ''
  const currentIndex = PIPELINE_STAGES.findIndex(d => d.key === effectiveStage)
  const allDone = runStatus === 'completed'
  // The index is taken on the full list and rows are hidden only here: a hidden current stage
  // (the AI eligibility check is always reported, even with AI off) keeps the rows before it done.
  return (
    <div>
      {PIPELINE_STAGES.map((def, i) => {
        if (!stageShown(def.key, stats)) return null
        const status: 'done' | 'running' | 'pending' = allDone
          ? 'done'
          : currentIndex < 0 ? 'pending' : i < currentIndex ? 'done' : i === currentIndex ? 'running' : 'pending'
        return <StageFunnelRow key={def.key} def={def} status={status} stats={stats} />
      })}
    </div>
  )
}

function ActivityLog({ entries }: { entries: ActivityEntry[] }) {
  if (entries.length === 0) return null
  return (
    <div style={{ maxHeight: '160px', overflowY: 'auto', fontSize: 'var(--font-size-xs)', fontFamily: 'monospace' }}>
      {entries.slice().reverse().map(e => (
        <div key={e.id} style={{ padding: '0.15rem 0', color: 'var(--color-muted)' }}>
          <span style={{ opacity: 0.7 }}>{e.time}</span>{'  '}
          <span style={{ color: 'var(--color-text)' }}>{e.text}</span>
        </div>
      ))}
    </div>
  )
}
