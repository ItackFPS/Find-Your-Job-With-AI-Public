import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { countJobs, getSchedulerStatus, listJobs, type Dashboard } from '../api/client'
import { formatDateTime } from '../utils'
import { Card } from './Card'

const link = { color: 'var(--color-accent)' }
const line = { margin: 0 }

/** What a person opening the app wants: when it searched, what it found, whether anything broke. */
export function TodayCard({ dashboard }: { dashboard: Dashboard }) {
  const { t, i18n } = useTranslation()
  const run = dashboard.latest_run
  const matches = useQuery({
    queryKey: ['today-matches', run?.id ?? null],
    queryFn: () => listJobs({ min_tier: 'strong', limit: 5 }),
  })
  const scheduler = useQuery({ queryKey: ['scheduler-status'], queryFn: getSchedulerStatus, retry: false })
  // The headline counts what the Jobs page lists by default (relevant or better), P-017.
  const listed = useQuery({ queryKey: ['default-list-count', run?.id ?? null], queryFn: () => countJobs({ min_tier: 'relevant' }) })

  const nextRun = scheduler.data?.schedules.find(s => s.id === 'pipeline_daily')?.next_run_at ?? null
  // Sources by their display name (owner 2026-12-07: "Friendly names"), the id when there is none.
  const sourceName = (id: string) => t(`settings.sources.names.${id}`, { defaultValue: id })
  const sources = Object.values(run?.stats.by_source ?? {})
  const offline = sources.some(s => s.network_outage)
  // Phase B B7-A: what the run achieved, and the sources to name when some failed (OQ-3).
  const outcome = run?.stats.outcome ?? ''
  const failedNames = Object.entries(run?.stats.by_source ?? {})
    .filter(([, s]) => s.status === 'failed' || s.status === 'partial').map(([name]) => sourceName(name)).sort()
  // Issue #345 F1a: the count is the number of sources named (it counted only `failed` ones).
  const problems = failedNames.length
  const suspect = Object.entries(run?.stats.incomplete_sources ?? {})
    .filter(([, reason]) => reason === 'suspect_empty').map(([name]) => sourceName(name)).sort()
  // #321: a set-up source skipped after its login failed, with the failure class in the user's language.
  const loginFailed = Object.entries(run?.stats.incomplete_sources ?? {})
    .filter(([, reason]) => reason.startsWith('ft_')).sort(([a], [b]) => a.localeCompare(b))

  return (
    <Card title={t('dashboard.today.title')} style={{ marginBottom: 'var(--space-4)' }}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--space-2)', marginTop: 'var(--space-3)' }}>
        <p style={line}>
          {run?.completed_at
            ? (listed.data !== undefined
              ? t('dashboard.today.lastRun', { date: formatDateTime(run.completed_at), count: listed.data })
              : t('dashboard.today.lastRunDate', { date: formatDateTime(run.completed_at) }))
            : t('dashboard.today.noRun')}
        </p>
        {nextRun && <p style={{ ...line, color: 'var(--color-muted)' }}>{t('dashboard.today.nextRun', { date: formatDateTime(nextRun) })}</p>}
        {offline && <p style={{ ...line, color: 'var(--color-warning)' }}>{t('dashboard.today.offline')}</p>}
        {problems > 0 && !offline && (
          <p style={line}>
            {/* Recherches shows each source's status and reason for the run. */}
            <Link to="/pipeline" style={{ color: 'var(--color-warning)' }}>{t('dashboard.today.problems', { count: problems })}</Link>
            {failedNames.length > 0 && <span data-testid="failed-sources" style={{ color: 'var(--color-muted)' }}> ({failedNames.join(', ')})</span>}
          </p>
        )}
        {/* Issue #253: a source that came back empty after returning offers is named too. */}
        {suspect.length > 0 && (
          <p style={{ ...line, color: 'var(--color-warning)' }} data-testid="suspect-sources">
            {t('dashboard.today.suspect', { count: suspect.length, sources: suspect.join(', ') })}
          </p>
        )}
        {loginFailed.map(([name, reason]) => (
          <p key={name} style={{ ...line, color: 'var(--color-warning)' }} data-testid="login-failed-source">
            <Link to="/settings" style={{ color: 'var(--color-warning)' }}>{t('dashboard.today.loginFailed', { name: sourceName(name) })}</Link>{' '}
            <span style={{ color: 'var(--color-muted)' }}>
              {i18n.exists(`sourceStatus.reason.${reason}`) ? t(`sourceStatus.reason.${reason}`) : reason}
            </span>
          </p>
        ))}
        {outcome === 'no_successful_source' && <p style={line} data-testid="run-outcome">{t('dashboard.today.keptPrevious')}</p>}
        {outcome === 'no_new_offers' && <p style={{ ...line, color: 'var(--color-muted)' }} data-testid="run-outcome">{t('dashboard.today.nothingNew')}</p>}
        {outcome === 'first_run_empty' && <p style={line} data-testid="run-outcome">{t('dashboard.today.firstEmpty')}</p>}
        {matches.data && matches.data.length > 0 && (
          <>
            <h3 style={{ margin: 'var(--space-2) 0 0', fontSize: 'var(--font-size-base)' }}>{t('dashboard.today.top')}</h3>
            <ul style={{ margin: 0, paddingLeft: '1.25rem' }}>
              {matches.data.map(job => (
                <li key={job.id}>
                  <Link to={`/jobs/${job.id}`} style={link}>{job.title ?? t('dashboard.today.untitled')}</Link>
                  {job.company && <span style={{ color: 'var(--color-muted)' }}> · {job.company}</span>}
                </li>
              ))}
            </ul>
          </>
        )}
        {matches.data?.length === 0 && run && <p style={{ ...line, color: 'var(--color-muted)' }}>{t('dashboard.today.noMatch')}</p>}
      </div>
    </Card>
  )
}
