import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { countJobs, type Dashboard, type PipelineRun } from '../api/client'
import { TRIAGE_LEVELS, useTriageCounts, type TriageCounts, type TriageLevel } from '../hooks/useTriageCounts'
import { LoadingState } from './LoadingState'

const line = { margin: 0 }
const title = { margin: 0, fontSize: 'clamp(1.75rem, 4vw, 2.5rem)', lineHeight: 'var(--line-height-tight)' }

// How much accent each level holds: the better the level, the stronger the colour.
const ACCENT: Record<TriageLevel, number> = { exceptional: 100, excellent: 72, strong: 48, relevant: 28 }
const fill = (level: TriageLevel) => `color-mix(in srgb, var(--color-accent) ${ACCENT[level]}%, var(--color-surface))`

/** The offers not opened yet, by level, and the way to them. */
function ToReview({ counts }: { counts: TriageCounts }) {
  const { t, i18n } = useTranslation()
  const levels = TRIAGE_LEVELS.filter(level => counts.byLevel[level] > 0)
  return (
    <>
      <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'flex-end', justifyContent: 'space-between', gap: 'var(--space-5)' }}>
        <h2 style={{ margin: 0, display: 'flex', flexWrap: 'wrap', alignItems: 'baseline', columnGap: 'var(--space-4)' }}>
          <span style={{ fontSize: 'clamp(4rem, 12vw, 7rem)', lineHeight: 1, letterSpacing: '-0.04em' }}>{counts.total.toLocaleString(i18n.language)}</span>
          {' '}
          <span style={{ fontSize: 'var(--font-size-2xl)', lineHeight: 'var(--line-height-tight)' }}>{t('dashboard.triage.toReview', { count: counts.total })}</span>
        </h2>
        <Link to="/jobs?view=new" className="fyj-btn fyj-btn--primary">{t('dashboard.triage.start')}</Link>
      </div>
      <div>
        <div aria-hidden="true" style={{ display: 'flex', gap: '3px', height: '1.5rem', borderRadius: 'var(--radius-sm)', overflow: 'hidden' }}>
          {levels.map(level => <span key={level} style={{ flex: `${counts.byLevel[level]} 1 0`, minWidth: '4px', background: fill(level) }} />)}
        </div>
        <ul aria-label={t('dashboard.triage.byLevel')} style={{ display: 'flex', flexWrap: 'wrap', gap: 'var(--space-2) var(--space-6)', listStyle: 'none', margin: 'var(--space-3) 0 0', padding: 0 }}>
          {levels.map(level => (
            <li key={level} style={{ display: 'flex', alignItems: 'center', gap: 'var(--space-2)' }}>
              <span aria-hidden="true" style={{ width: '12px', height: '12px', borderRadius: '3px', background: fill(level) }} />
              <span>{t(`dashboard.triage.level.${level}`, { count: counts.byLevel[level] })}</span>
            </li>
          ))}
        </ul>
      </div>
    </>
  )
}

/** Nothing left to open: every listed offer was seen, or no offer is listed at all. */
function NothingToReview({ runId }: { runId: string }) {
  const { t } = useTranslation()
  // What the Jobs page lists by default (relevant or better), P-017.
  const listed = useQuery({ queryKey: ['jobs-count', { min_tier: 'relevant' }, runId], queryFn: () => countJobs({ min_tier: 'relevant' }) })
  if (listed.data === undefined) return listed.isError ? <CountFailed /> : <LoadingState compact />
  if (listed.data === 0) return <h2 style={title}>{t('dashboard.triage.noMatch')}</h2>
  return (
    <>
      <h2 style={title}>{t('dashboard.triage.allSeen')}</h2>
      <p style={{ ...line, color: 'var(--color-muted)' }}>{t('dashboard.triage.allSeenHint')}</p>
      <Link to="/jobs?view=all" className="fyj-btn fyj-btn--secondary" style={{ alignSelf: 'flex-start' }}>
        {t('dashboard.triage.reviewAgain', { count: listed.data })}
      </Link>
    </>
  )
}

function CountFailed() {
  const { t } = useTranslation()
  return <p role="alert" style={{ ...line, color: 'var(--color-warning)' }}>{t('dashboard.triage.countFailed')}</p>
}

/** What broke in the last search, and what it means for the list. Nothing when all went well. */
function RunProblems({ run }: { run: PipelineRun }) {
  const { t, i18n } = useTranslation()
  // Sources by their display name (owner 2026-12-07: "Friendly names"), the id when there is none.
  const sourceName = (id: string) => t(`settings.sources.names.${id}`, { defaultValue: id })
  const sources = Object.values(run.stats.by_source ?? {})
  const offline = sources.some(s => s.network_outage)
  // Phase B B7-A: what the run achieved, and the sources to name when some failed (OQ-3).
  const outcome = run.stats.outcome ?? ''
  const failedNames = Object.entries(run.stats.by_source ?? {})
    .filter(([, s]) => s.status === 'failed' || s.status === 'partial').map(([name]) => sourceName(name)).sort()
  // Issue #345 F1a: the count is the number of sources named (it counted only `failed` ones).
  const problems = failedNames.length
  const suspect = Object.entries(run.stats.incomplete_sources ?? {})
    .filter(([, reason]) => reason === 'suspect_empty').map(([name]) => sourceName(name)).sort()
  // #321: a set-up source skipped after its login failed, with the failure class in the user's language.
  const loginFailed = Object.entries(run.stats.incomplete_sources ?? {})
    .filter(([, reason]) => reason.startsWith('ft_')).sort(([a], [b]) => a.localeCompare(b))

  return (
    <>
      {offline && <p style={{ ...line, color: 'var(--color-warning)' }}>{t('dashboard.triage.offline')}</p>}
      {problems > 0 && !offline && (
        <p style={line}>
          {/* Recherches shows each source's status and reason for the run. */}
          <Link to="/pipeline" style={{ color: 'var(--color-warning)' }}>{t('dashboard.triage.problems', { count: problems })}</Link>
          {failedNames.length > 0 && <span data-testid="failed-sources" style={{ color: 'var(--color-muted)' }}> ({failedNames.join(', ')})</span>}
        </p>
      )}
      {/* Issue #253: a source that came back empty after returning offers is named too. */}
      {suspect.length > 0 && (
        <p style={{ ...line, color: 'var(--color-warning)' }} data-testid="suspect-sources">
          {t('dashboard.triage.suspect', { count: suspect.length, sources: suspect.join(', ') })}
        </p>
      )}
      {loginFailed.map(([name, reason]) => (
        <p key={name} style={{ ...line, color: 'var(--color-warning)' }} data-testid="login-failed-source">
          {t('dashboard.triage.loginFailed', { name: sourceName(name) })}{' '}
          <span style={{ color: 'var(--color-muted)' }}>
            {i18n.exists(`sourceStatus.reason.${reason}`) ? t(`sourceStatus.reason.${reason}`) : reason}
          </span>
        </p>
      ))}
      {outcome === 'no_successful_source' && <p style={line} data-testid="run-outcome">{t('dashboard.triage.keptPrevious')}</p>}
      {outcome === 'first_run_empty' && <p style={line} data-testid="run-outcome">{t('dashboard.triage.firstEmpty')}</p>}
    </>
  )
}

/** What a person opening the app wants: the offers left to review, and whether anything broke. */
export function TriageCard({ dashboard }: { dashboard: Dashboard }) {
  const { t } = useTranslation()
  const run = dashboard.latest_run
  const counts = useTriageCounts(run?.id ?? null)
  return (
    <section aria-label={t('dashboard.triage.label')} style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-5)', padding: 'var(--space-4) 0 var(--space-6)' }}>
      {!run ? <h2 style={title}>{t('dashboard.triage.noRun')}</h2>
        : !counts.data ? (counts.isError ? <CountFailed /> : <LoadingState compact />)
          : counts.data.total > 0 ? <ToReview counts={counts.data} />
            : <NothingToReview runId={run.id} />}
      {run && <RunProblems run={run} />}
    </section>
  )
}
